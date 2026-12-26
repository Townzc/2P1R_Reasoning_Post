"""CPU-only interruption probes for the isolated Inkling environment."""
from contextlib import ExitStack, closing, redirect_stdout
from copy import deepcopy
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
import json
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_t3_resume as r
from operations.p012 import a11_addendum11_t3_resume_fit as rf
from operations.p012 import a11_addendum11_t3_resume_check as trial
from operations.p012 import a11_addendum11_t3_fit as base_fit

NEW="a"*40


def resolved(x):
    return NS(result=lambda:x)


class Double:
    """Only optimizer-state restore retains n, which drives the synthetic losses."""
    def __init__(self,step=None,samples=(),fail_save=None):
        self.fail_step=step
        self.fail_samples=set(samples)
        self.fail_save=fail_save
        self.n=0
        self.updates=[]
        self.saves=[]
        self.restores=[]
        self.created=0
        self.finals=0
        self.emitted=[]
        self.calls=[]

    def create_lora_training_client(self,**kwargs):
        self.created+=1
        self.n=0
        return resolved(self)

    def create_training_client_from_state_with_optimizer(self,path):
        self.n=int(path.rsplit("step",1)[1])
        self.restores.append(self.n)
        return resolved(self)

    def forward_backward(self,batch,loss_fn):
        self.n+=1
        self.updates.append(self.n)
        if self.n==self.fail_step:
            raise ConnectionError("test disconnect")
        return resolved(NS(loss_fn_outputs=[dict(logprobs=NS(data=[-self.n/1000]*x.model_input.length)) for x in batch]))

    def optim_step(self,params):
        return resolved(None)

    def save_state(self,name,ttl_seconds):
        if self.n==self.fail_save:
            raise ConnectionError("state not returned")
        self.saves.append(self.n)
        return resolved(NS(path="tinker://fake/weights/"+name))

    def save_weights_for_sampler(self,name,ttl_seconds):
        self.finals+=1
        return resolved(NS(path="tinker://fake/sampler_weights/"+name))

    def create_sampling_client(self,**keys):
        self.emitted.append(keys)
        return resolved(self)

    def sample(self,prompt,num_samples,sampling_params):
        self.calls.append((prompt.to_ints(),sampling_params.model_dump()))
        if len(self.calls) in self.fail_samples:
            raise ConnectionError("lost reply")
        return resolved(NS(sequences=[NS(tokens=[200001,200004,42,200010,200006],
                                         sequence_id=str(sampling_params.seed),stop_reason="stop")]))


def example(arm="L",trained=True):
    name="t3_concise_"+arm.lower()+"_s17" if trained else "t3_untuned"
    epochs=16 if arm=="R" else 2
    examples=[dict(prefix=2,ids=[i+10,12,200001,200004,42,200010,200006]) for i in range(512)]
    spec=dict(id=name,n=512,epochs=epochs,arm=arm,expected_steps=64*epochs,
              seed=17,data_key="concise_512")
    tests=[dict(seed=20261225+i,uid=str(i),gold="2",prompt=[11,i+12]) for i in range(1000)]
    cards=[dict(uid=x["uid"],seed=x["seed"],prefill=2,prefix_sha256=d.fingerprint(x["prompt"])) for x in tests]
    train=dict(dataset_sha256=d.fingerprint(examples),order_sha256=d.fingerprint(base_fit.order(spec)),
               train_upper_usd=str(d.cost("student",train=7*512*epochs)),input_tokens=6*512*epochs,
               target_tokens=5*512*epochs)
    params=d.parameters(0)
    params.pop("seed")
    request=dict(id=name,student=d.STUDENT,sampling=params,spec=spec if trained else None,
                 training=train if trained else None,questions=1000,prefill_upper=2000,
                 sampling_upper_usd=str(d.cost("student",2000,1000*d.LIMIT)))
    tok=NS(decode=lambda ids:r"\boxed{2}" if 42 in ids else "",is_special_token=lambda token:token>=200000)
    bundle=dict(data={"concise_512":examples},tests=tests,evaluation=dict(questions=cards),
                fmt=NS(student=NS(tokenizer=tok)))
    return request,bundle


def fake_charge(key,forecast,actual,live):
    if forecast!=actual:
        raise AssertionError("mismatched debit")
    return dict(id=key,forecast_usd=str(forecast),reserved_usd=str(forecast*D("1.5")),
                prior_paid_usd="93",prior_reserved_usd="42",uncached_upper_usd=str(actual))


class Recovery(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.object(io,"WORK",self.root))
        stack.enter_context(patch.object(io,"rate_check"))
        self.admit=stack.enter_context(patch.object(io,"admit"))
        stack.enter_context(patch.object(io.ledger,"snapshot",return_value={"jobs":[]}))
        self.pay=stack.enter_context(patch.object(io,"charge",side_effect=fake_charge))
        self.service=stack.enter_context(patch.object(io.pilot,"connect",side_effect=AssertionError("unexpected service")))
        stack.enter_context(redirect_stdout(StringIO()))

    def attempt(self,pair,fake=None,*,old=False,recover=False,origin=NEW):
        req,bundle=pair
        plan=dict(request=req,execution_commit=origin)
        with patch.object(io.pilot,"connect",return_value=fake) if fake else ExitStack():
            if old:
                with io.journal(req["id"],plan,True) as j:
                    return r.runner.compute(j,req,bundle)
            with r.journal.journal(req["id"],plan,bundle,live=bool(fake),recover=recover) as j:
                return r.compute(j,req,bundle,origin,NEW)

    def source(self,pair):
        return self.root/(pair[0]["id"]+".sqlite")

    def test_lost_at_100_with_no_optimizer_state(self):
        pair=example()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=100))
        with closing(r.journal.readonly(self.source(pair))) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM steps").fetchone()[0],99)
        with self.assertRaises(d.Stop):
            self.attempt(pair,Double())
        fake=Double()
        result=self.attempt(pair,fake,recover=True)
        ev=result[3]["interruption"]["details"]
        self.assertEqual((ev["resume_step"],len(ev["discarded_steps"]),ev["uncertain_step"]["step"]),(0,99,100))
        self.assertEqual(ev["extra_train_tokens"],100*8*7)
        self.assertEqual(fake.updates,list(range(1,129)))
        self.assertEqual(result,self.attempt(pair,recover=True))
        self.admit.assert_called_once()
        with self.assertRaises(d.Stop):
            self.attempt(pair,Double(),recover=True)

    def test_optimizer_at_256_and_lost_at_300(self):
        pair=example("R")
        first,second=Double(step=300),Double()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,first)
        done=self.attempt(pair,second,recover=True)
        self.assertEqual(second.restores,[256])
        self.assertEqual(second.created,0)
        self.assertEqual(first.saves+second.saves,[256,512,768,1024])
        self.assertEqual(second.updates,list(range(257,1025)))
        self.assertEqual(second.finals,1)
        self.assertEqual(done[3]["interruption"]["details"]["extra_train_tokens"],44*56)
        self.assertEqual(done,self.attempt(pair,recover=True))
        self.assertTrue(all(abs(x["loss"]-x["step"]/1000)<1e-6 for x in done[1]))

    def test_lost_response_500(self):
        pair=example()
        first,second=Double(samples={500}),Double()
        with self.assertRaises(d.Stop):
            self.attempt(pair,first)
        with closing(r.journal.readonly(self.source(pair))) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM jobs WHERE response IS NOT NULL AND id!='fit'").fetchone()[0],511)
        done=self.attempt(pair,second,recover=True)
        self.assertEqual(len(second.calls),489)
        self.assertEqual(first.calls[499],second.calls[0])
        self.assertEqual(first.emitted,second.emitted)
        self.assertEqual(second.updates,[])
        self.assertEqual(len({p["seed"] for _,p in first.calls+second.calls}),1000)
        self.assertEqual(D(done[0]["interruption_uncached_upper_usd"]),d.cost("student",2,16384))
        self.assertEqual(done,self.attempt(pair,recover=True))
        with closing(r.journal.readonly(self.source(pair))) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM jobs WHERE response IS NULL").fetchone()[0],1)

    def test_all_lost_in_final_wave(self):
        pair=example(trained=False)
        first=Double(samples=range(961,1001))
        with self.assertRaises(d.Stop):
            self.attempt(pair,first)
        second=Double()
        done=self.attempt(pair,second,recover=True)
        self.assertEqual(second.calls,first.calls[960:])
        self.assertEqual(done,self.attempt(pair,recover=True))
        self.assertEqual(D(done[0]["interruption_uncached_upper_usd"]),d.cost("student",80,40*16384))

    def test_completed_legacy_fit_and_two_missing_replies(self):
        pair=example("R")
        first,second=Double(samples=(499,500)),Double()
        with self.assertRaises(d.Stop):
            self.attempt(pair,first,old=True,origin=r.ORIGINAL)
        done=self.attempt(pair,second,origin=r.ORIGINAL,recover=True)
        self.assertEqual(second.calls[:2],first.calls[498:500])
        self.assertTrue(done[3]["legacy_completed_fit"])
        self.assertEqual(done[3]["states"],[])
        self.assertEqual(done,self.attempt(pair,origin=r.ORIGINAL,recover=True))

    def test_interrupted_legacy_fit_retains_original(self):
        pair=example()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=100),old=True,origin=r.ORIGINAL)
        done=self.attempt(pair,Double(),origin=r.ORIGINAL,recover=True)
        self.assertTrue(done[3]["interruption"]["details"]["legacy"])
        self.assertEqual(done[3]["interruption"]["details"]["uncertain_step"]["step"],100)
        with closing(r.journal.readonly(self.source(pair))) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM steps").fetchone()[0],99)
        self.assertEqual(done,self.attempt(pair,origin=r.ORIGINAL,recover=True))

    def test_pending_request_tamper(self):
        pair=example(trained=False)
        with self.assertRaises(d.Stop):
            self.attempt(pair,Double(samples=[50]))
        with closing(sqlite3.connect(self.source(pair))) as db,db:
            db.execute("UPDATE jobs SET request_sha='wrong' WHERE response IS NULL")
        fake=Double()
        with self.assertRaises(d.Stop):
            self.attempt(pair,fake,recover=True)
        self.admit.assert_not_called()
        self.assertEqual(fake.calls,[])

    def test_changed_optimizer_receipt(self):
        pair=example("R")
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=257))
        with closing(sqlite3.connect(self.source(pair))) as db,db:
            db.execute("UPDATE optimizer_states SET adapter='tinker://other/weights/something'")
        fake=Double()
        with self.assertRaises(d.Stop):
            self.attempt(pair,fake,recover=True)
        self.admit.assert_not_called()
        self.assertEqual(fake.updates,[])

    def test_charge_gate_and_saved_record(self):
        pair=example()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=10))
        fake=Double()
        self.admit.side_effect=d.Stop("budget")
        with self.assertRaisesRegex(d.Stop,"budget"):
            self.attempt(pair,fake,recover=True)
        self.assertEqual(fake.updates,[])
        self.assertFalse(list(self.root.glob("*.resumed.sqlite")))
        self.admit.side_effect=None
        with closing(sqlite3.connect(self.source(pair))) as db,db:
            db.execute("UPDATE steps SET values_blob=X'00' WHERE step=2")
        with self.assertRaises(d.Stop):
            self.attempt(pair,fake,recover=True)
        self.assertEqual(fake.updates,[])

    def test_untuned_success_and_public_charge_tamper(self):
        pair=example(trained=False)
        out=self.attempt(pair,Double())
        self.assertEqual(out,self.attempt(pair))
        result,trace,obs,info=deepcopy(out)
        result["total_including_interruptions_uncached_upper_usd"]="0"
        with self.assertRaises(d.Stop):
            r.verify_extra(pair[0],trace,obs,info,result)

    def test_state_save_failure_restores_last_durable_checkpoint(self):
        pair=example("R")
        first=Double(fail_save=512)
        with self.assertRaises(ConnectionError):
            self.attempt(pair,first)
        second=Double()
        result=self.attempt(pair,second,recover=True)
        event=result[3]["interruption"]["details"]
        self.assertEqual(first.saves,[256])
        self.assertEqual(second.restores,[256])
        self.assertEqual((len(event["discarded_steps"]),event["uncertain_step"]),(256,None))
        self.assertEqual(event["extra_train_tokens"],256*56)
        self.assertEqual(result,self.attempt(pair,recover=True))

    def test_archive_loss_and_invalid_origin_block_replay(self):
        pair=example(trained=False)
        with self.assertRaises(d.Stop):
            self.attempt(pair,Double(samples={3}))
        with self.assertRaises(d.Stop):
            self.attempt(pair,Double(),origin="f"*40,recover=True)
        self.admit.assert_not_called()
        self.attempt(pair,Double(),recover=True)
        self.source(pair).rename(self.root/"saved.sqlite")
        with self.assertRaises(d.Stop):
            self.attempt(pair,recover=True)

    def test_corrupted_retained_response_blocks_replay(self):
        pair=example(trained=False)
        with self.assertRaises(d.Stop):
            self.attempt(pair,Double(samples={3}))
        self.attempt(pair,Double(),recover=True)
        with closing(sqlite3.connect(self.root/"t3_untuned.resumed.sqlite")) as db,db:
            db.execute("UPDATE jobs SET response_sha='corrupted' WHERE id='eval_0001'")
        with self.assertRaisesRegex(d.Stop,"Previously received"):
            self.attempt(pair,recover=True)

    def test_service_trial_one_pass_and_private_replay(self):
        req,bundle=example()
        # Synthetic token lengths match the frozen training-only quote.
        count=166285
        for i,item in enumerate(bundle["data"]["concise_512"]):
            n=count//512+int(i<count%512)
            item["ids"]=[12,13,200001,200004]+[42]*(n-6)+[200010,200006]
        req["training"].update(dataset_sha256=d.fingerprint(bundle["data"]["concise_512"]),
                               train_upper_usd="0.2494275",input_tokens=2*(count-512),
                               target_tokens=2*(count-1024))
        fake=Double()
        with patch.object(io.pilot,"connect",return_value=fake),r.journal.journal(
                "t3_synthetic_control",dict(request=req),bundle,live=True) as j:
            ex=bundle["data"]["concise_512"]
            base_fit.train(j,req["spec"],ex,req["training"])
            _,control,_=base_fit.fit(j,req["spec"],ex,req["training"])
        match=Double()
        args=(bundle,req,control,"b"*40,NEW)
        with patch.object(io.pilot,"connect",return_value=match):
            out=trial.one_pass(*args,live=True)
        self.assertEqual(trial.one_pass(*args),out)
        compare=json.loads(out["RESULT.json"])
        self.assertTrue(compare["comparison"]["all_losses_identical"])
        self.assertEqual(match.restores,[64])
        self.assertEqual(len(match.calls),0)
        self.assertEqual(len(match.updates),128)
        self.assertEqual(len(out["DIFFERENCES.jsonl"].splitlines()),128)
        with self.assertRaises(d.Stop):
            trial.one_pass(*args,live=True)
        self.admit.assert_called_once_with(trial.KEY,D("0.2494275"))

    def test_no_early_thinking_r_or_arbitrary_previous_release(self):
        self.assertTrue(r.previous_allowed("t3_untuned",r.ORIGINAL,NEW))
        self.assertFalse(r.previous_allowed("t3_untuned","0"*40,NEW))
        self.assertFalse(r.previous_allowed("t3_thinking_r_s17",r.ORIGINAL,NEW))
        with self.assertRaises(d.Stop):
            r.prior("t3_thinking_r_s17",None,NEW)
        with patch.object(r,"released_cell") as verify,patch.object(r.runner,"authorize") as auth:
            self.assertEqual(r.prior(r.runner.FIRST[-1],({},[],[]),NEW),r.runner.FIRST[:-1])
            self.assertEqual(verify.call_count,5)
            auth.assert_called_once()

    def test_restore_trial_compares_all_steps(self):
        req,bundle=example()
        fake=Double()
        with patch.object(io.pilot,"connect",return_value=fake),r.journal.journal(
                rf.TRIAL,dict(request=req),bundle,live=True) as j:
            rf.train(j,req,bundle["data"]["concise_512"],trial=True)
            j.saved("fit",req["training"])
            trace,following=rf.verified_prefix(j.db,req["spec"],bundle["data"]["concise_512"],req["training"])
        self.assertIsNone(following)
        self.assertEqual((fake.saves,fake.restores,fake.finals,len(fake.calls)),([64],[64],0,0))
        self.assertTrue(trial.compare(trace,trace)[0]["all_losses_identical"])
        other=deepcopy(trace)
        other[64]["loss"]+=.01
        diff=trial.compare(trace,other)[0]
        self.assertEqual(diff["after_restore"]["first_difference"],65)
        self.assertEqual(diff["before_restore"]["equal_losses"],64)
        with self.assertRaises(d.Stop):
            trial.compare(trace,other[:-1])


if __name__=="__main__":
    unittest.main()
