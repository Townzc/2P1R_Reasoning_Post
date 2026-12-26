"""CPU integration tests with synthetic data, a local SDK double and read-only replay."""
from __future__ import annotations

from contextlib import ExitStack, closing
from decimal import Decimal as D
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum11_t3 as app
from operations.p012 import a11_addendum11_t3_runner as r
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_t3_data as data
from operations.p012 import a11_addendum11_t3_fit as fit
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012 import a11_addendum11_pilot_data as d


def ready(**fields):
    return NS(result=lambda:NS(**fields))


class FakeClient:
    def __init__(self,tok):
        self.tok = tok
        self.calls = []
        self.rates = []

    def create_lora_training_client(self,**kwargs):
        assert kwargs==dict(base_model=d.STUDENT,seed=17,rank=32,train_mlp=True,train_attn=True,train_unembed=True)
        return NS(result=lambda:self)

    def create_sampling_client(self,**kwargs):
        self.origin = kwargs
        return NS(result=lambda:self)

    def forward_backward(self,batch,loss_fn):
        assert loss_fn=="cross_entropy" and len(batch)==8
        return ready(loss_fn_outputs=[dict(logprobs=NS(data=[-0.25]*x.model_input.length)) for x in batch])

    def optim_step(self,params):
        assert params.beta1==.9 and params.beta2==.999 and params.eps==1e-8
        assert params.grad_clip_norm==1. and params.weight_decay==0
        self.rates.append(params.learning_rate)
        return ready()

    def save_weights_for_sampler(self,name,ttl_seconds):
        assert ttl_seconds is None and name.endswith("_final")
        return ready(path="tinker://synthetic/weights")

    def sample(self,prompt,num_samples,sampling_params):
        assert num_samples==1 and prompt.to_ints()==[11,12]
        p = sampling_params
        assert (p.temperature,p.top_p,p.max_tokens,p.stop)==(.7,1.,16384,[200006])
        self.calls.append(p.seed)
        if p.seed in (1,2):
            tokens = [200001,200008 if p.seed==1 else 200004,*self.tok.encode_ordinary(r"\boxed{2}")]
        else:
            tokens = [200001,200004]
        tokens.extend([200010,200006] if p.seed!=1 else [])
        return ready(sequences=[NS(tokens=tokens,stop_reason="stop",sequence_id=str(p.seed))])


def synthetic(tokenizer,trained):
    tests = [dict(seed=i,uid=str(i),gold="2",prompt=[11,12]) for i in range(1000)]
    cards = [dict(uid=x["uid"],seed=x["seed"],prefill=2,prefix_sha256=d.fingerprint(x["prompt"])) for x in tests]
    spec = dict(id="t3_concise_l_s17",n=8,epochs=2,expected_steps=2,seed=17,data_key="demo") if trained else None
    examples = [dict(prefix=2,ids=[i+10,12,200001,200004,42,200010,200006]) for i in range(8)]
    train = (dict(dataset_sha256=d.fingerprint(examples),order_sha256=d.fingerprint(fit.order(spec)),
             train_upper_usd=str(d.cost("student",train=112)),input_tokens=96,target_tokens=80) if trained else None)
    request = dict(id=spec["id"] if trained else "t3_untuned",spec=spec,training=train,questions=1000,
                   prefill_upper=2000,sampling_upper_usd=str(d.cost("student",2000,1000*d.LIMIT)))
    request["forecast_usd"] = str(D(request["sampling_upper_usd"])+D(train["train_upper_usd"] if train else 0))
    request["reservation_usd"] = str(D(request["forecast_usd"])*D("1.5"))
    return request,dict(data={"demo":examples},tests=tests,evaluation=dict(questions=cards),
                        fmt=NS(student=NS(tokenizer=tokenizer)))


class Formal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tml_renderers import renderers
        cls.tok = renderers.Inkling2().tokenizer

    def test_registration_and_gate(self):
        _,grid = r.registration()
        self.assertEqual(len(grid),14)
        jobs = {name:dict(active_order=i) for i,name in enumerate(r.FIRST,1)}
        for i,name in enumerate(r.FIRST):
            r.authorize(name,jobs,r.FIRST[:i])
        self.assertEqual(r.FIRST,("t3_untuned","t3_concise_l_s17","t3_long_l_s17","t3_thinking_l_s17",
                                  "t3_concise_r_s17","t3_long_r_s17"))
        for name in ("t3_thinking_r_s17","t3_thinking_r_s29","t3_thinking_p_s17","t3_thinking_p_s29",
                     "t3_concise_p_s17","t3_concise_l_s29"):
            with self.assertRaises(d.Stop):
                app.execute("run",name,"a"*40)
        with self.assertRaises(d.Stop):
            r.authorize(r.FIRST[1],jobs,[])
        with self.assertRaises(d.Stop):
            r.authorize(r.FIRST[2],jobs,r.FIRST[1::-1])

    def test_order_and_ledger(self):
        _,grid = r.registration()
        for spec in grid.values():
            indices = fit.order(spec)
            n = spec["n"]
            self.assertEqual(len(indices),1024 if spec["arm"]=="L" else 8192)
            self.assertEqual(indices[:n],d.old.epoch_order(n,spec["seed"],0))
            self.assertEqual(indices[-n:],d.old.epoch_order(n,spec["seed"],spec["epochs"]-1))
        receipt = dict(forecast_usd="4",reserved_usd="6",uncached_upper_usd="2",prior_paid_usd="270",
                       prior_reserved_usd="4")
        public.budget(receipt,D(4),D(2))
        with self.assertRaises(d.Stop):
            public.budget(dict(receipt,prior_reserved_usd="4.001"),D(4),D(2))

    def test_three_identical_manifests_and_remainder(self):
        rows = [dict(uid=str(i),t0_rank=i+1,tokens=100,supervised_tokens=75,prefix_tokens=25,
                     prefix_sha256=str(i),source_index=i+17) for i in range(4096)]
        ids = [x["uid"] for x in rows]
        common = ids[1:1025:2]
        extended = data.ordered(rows,common)
        self.assertEqual(extended[512],rows[0])
        cards = {k:list(extended[:512]) for k in data.KEYS}
        cards["concise_4096"] = extended
        data.check_order(cards,ids,common)
        for key,at,mut in (("long_512",17,dict(tokens=8193,supervised_tokens=8168)),
                           ("thinking_512",4,dict(prefix_sha256="bad")),
                           ("concise_4096",512,dict(uid=common[0])),
                           ("concise_512",0,dict(t0_rank=1))):
            changed = {k:list(v) for k,v in cards.items()}
            changed[key][at] = dict(changed[key][at],**mut)
            with self.assertRaises(d.Stop):
                data.check_order(changed,ids,common)
        with self.assertRaises(d.Stop):
            data.ordered(rows,common[::-1])

    def test_raw_training_and_replay(self):
        self.exercise(True)

    def test_untuned_and_replay(self):
        self.exercise(False)

    def exercise(self,trained):
        request,bundle = synthetic(self.tok,trained)
        client = FakeClient(self.tok)
        with TemporaryDirectory() as tmp,patch.object(io,"WORK",Path(tmp)), \
                patch.object(io,"rate_check"),patch.object(io.pilot,"connect",return_value=client) as call:
            with io.journal(request["id"],request,True) as j:
                live = r.compute(j,request,bundle)
            self.assertEqual(client.calls,list(range(1000)))
            if trained:
                self.assertEqual(client.origin,{"model_path":"tinker://synthetic/weights"})
                self.assertEqual(client.rates,[d.LR,d.LR/2])
                self.assertAlmostEqual(live[1][0]["loss"],.25,places=6)
            else:
                self.assertEqual(client.origin,{"base_model":d.STUDENT})
                self.assertEqual(client.rates,[])
            self.assertEqual(call.call_count,1)
            call.reset_mock()
            with io.journal(request["id"],request) as j:
                replay = r.compute(j,request,bundle)
            self.assertEqual(live,replay)
            call.assert_not_called()
            result,trace,obs = replay
            self.assertEqual((result["summary"]["correct"],result["summary"]["body_correct"],
                              result["summary"]["finished"]),(2,1,999))
            self.assertEqual(public.training(request,trace,[dict(tokens=7,supervised_tokens=5)]*8),
                             D(result["train_uncached_upper_usd"]))
            self.assertNotIn(b"tinker://",d.encode(result))
            self.assertNotIn(b"sequence_id",d.encode(obs))
            with self.assertRaises(d.Stop):
                r.verify_eval(request,obs[::-1],bundle["evaluation"]["questions"])
            path = Path(tmp)/(request["id"]+".sqlite")
            with closing(sqlite3.connect(path)) as db:
                if trained:
                    db.execute("UPDATE steps SET values_blob=zeroblob(length(values_blob)) WHERE step=1")
                else:
                    db.execute("UPDATE jobs SET response_sha='bad' WHERE id='eval_0001'")
                db.commit()
            with self.assertRaises(d.Stop),io.journal(request["id"],request) as j:
                r.compute(j,request,bundle)
            call.assert_not_called()

    def test_missing_client_rejects_offline_submission(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with ExitStack() as stack:
            io.Journal(db,stack,{},True)
            replay = io.Journal(db,stack,{},False)
            with self.assertRaises(d.Stop):
                replay.service()
            with self.assertRaises(d.Stop):
                replay.sample([("absent",[1],1)])

    def test_nonfinite_and_wrong_spans(self):
        request,bundle = synthetic(self.tok,True)
        row,batch = next(fit.batches(request["spec"],bundle["data"]["demo"]))
        n = row["target_tokens"]
        with self.assertRaises(d.Stop):
            fit.loss(batch,fit.pack([float("nan")]*n))
        with self.assertRaises(ValueError):
            fit.loss(batch,fit.pack([1.]*(n-1)))
        with self.assertRaises(d.Stop):
            data.record({},{"ids":[1]*8193,"prefix":3},1)

    def test_full_formal_ledger_and_public_private_roundtrip(self):
        request,bundle = synthetic(self.tok,True)
        name = request["id"]
        release = "a"*40
        request["active_order"] = 2
        client = FakeClient(self.tok)
        rates = {m:dict(zip(("prefill","sample","train"),values)) for m,values in io.ledger.RATES.items()}
        prices = dict(rates=rates,day=io.ledger.now().strftime("%Y%m%d"),sha256="b"*64)
        with TemporaryDirectory() as tmp,ExitStack() as stack:
            root = Path(tmp)
            stack.enter_context(patch.object(io,"WORK",root/"local"))
            stack.enter_context(patch.object(io,"BASE",root))
            stack.enter_context(patch.object(io.ledger,"ROOT",root))
            stack.enter_context(patch.object(io.ledger,"t0",return_value=(D("7.5"),D("2.25"))))
            stack.enter_context(patch.object(io.ledger,"price_record",return_value=prices))
            stack.enter_context(patch.object(r,"plans",return_value={name:request}))
            connect = stack.enter_context(patch.object(io.pilot,"connect",return_value=client))
            # Only private temporary databases are writable. The actual ledger is never opened.
            with self.assertRaises(d.Stop):
                r.run(bundle,request,release,live=True)
            connect.assert_not_called()
            self.assertFalse((root/"admissions.sqlite").exists())
            files = r.run(bundle,request,release,live=True,completed=("t3_untuned",))
            self.assertEqual(connect.call_count,1)
            connect.reset_mock()
            self.assertEqual(r.run(bundle,request,release),files)
            connect.assert_not_called()
            result = json.loads(files["RESULT.json"])
            self.assertEqual(result["admission"]["prior_paid_usd"],"7.5")
            self.assertEqual(result["admission"]["prior_reserved_usd"],"2.25")
            self.assertEqual(io.ledger.snapshot()["reserved_usd"],"2.25")
            self.assertEqual(len(io.ledger.snapshot()["jobs"]),1)
            app.publishable(root/"out",files)
            cards = [dict(tokens=7,supervised_tokens=5)]*8
            self.assertEqual(public.cell(name,{name:request},{"demo":cards},bundle["evaluation"]["questions"],
                                         root/"out"),result["summary"])
            with self.assertRaises(d.Stop):
                r.run(bundle,request,release,live=True,completed=("t3_untuned",))
            with self.assertRaises(d.Stop):
                r.run(bundle,request,"c"*40)
            self.assertEqual(len(io.ledger.snapshot()["jobs"]),1)
            self.assertEqual(client.calls,list(range(1000)))
            connect.assert_not_called()

    def test_pilot_and_t0_request_bindings(self):
        requests,grid=r.registration()
        evaluation = public.read(data.teacher.REVIEW/"EVALUATION.json")
        roster = {key:dict(sequence_tokens=700*int(key.split("_")[1]),supervised_tokens=600*int(key.split("_")[1]),
                         rows=int(key.split("_")[1]),max_sequence_tokens=1200,dataset_sha256="a"*64,manifest_sha256="b"*64)
                  for key in data.KEYS}
        bundle = dict(report=dict(datasets=roster),evaluation=evaluation)
        jobs = r.plans(bundle)
        self.assertEqual(len(jobs),15)
        self.assertEqual({k for k,v in jobs.items() if v["active_order"]},set(r.FIRST))
        for name,row in jobs.items():
            self.assertEqual(row["evaluation_sha256"],requests["evaluation_sha256"])
            self.assertEqual(D(row["reservation_usd"]),D("1.5")*D(row["forecast_usd"]))
            self.assertEqual(row["sampling"]["max_tokens"],16384)
            self.assertEqual(row["sampling"]["stop"],[200006])
            if row["training"]:
                self.assertEqual(row["training"]["input_tokens"],699*8*grid[name]["expected_steps"])
        evaluation["questions"][0]["seed"]+=1
        with self.assertRaises(d.Stop):
            r.plans(bundle)

    def test_only_pending_after_failures_and_exact_stopping(self):
        t0 = [dict(parent_id=str(i),provenance=dict(question_number=i+2)) for i in range(1,514)]
        common = [str(i) for i in range(1,514) if i!=70]
        pilot = dict(generation=dict(attempts=[dict(index=i+2,attempt=1,state="accepted") for i in range(1,65)]))
        calls = []
        for i in range(65,514):
            for attempt in range(1,5 if i==70 else 2):
                calls.append(dict(uid=str(i),index=i+2,rank=i,prefill=100,tokens=100,
                                  seed=30000+4*(i+2)+attempt,attempt=attempt,stop_reason="stop",
                                  state="answer" if i==70 else "accepted",reservation=str(i)))
        receipts = []
        for i in range(65,514):
            n = 4 if i==70 else 1
            bound = d.cost("teacher",n*100,n*10240)
            receipts.append(dict(id=str(i),forecast_usd=str(bound),reserved_usd=str(D("1.5")*bound),
                                 uncached_upper_usd=str(d.cost("teacher",n*100,n*100)),
                                 prior_paid_usd="0",prior_reserved_usd="0"))
        amount = sum(D(row["uncached_upper_usd"]) for row in receipts)
        report = dict(through_t0_rank=513,new_attempts=452,new_uncached_upper_usd=str(amount),
                      dispositions=dict(answer=4,accepted=448))
        public.teacher_calls(report,t0,common,calls,receipts,pilot)
        calls[5]["state"]="accepted"
        with self.assertRaises(d.Stop):
            public.teacher_calls(report,t0,common,calls,receipts,pilot)
        calls[5]["state"]="answer"
        calls[-1]["seed"]+=1
        with self.assertRaises(d.Stop):
            public.teacher_calls(report,t0,common,calls,receipts,pilot)
