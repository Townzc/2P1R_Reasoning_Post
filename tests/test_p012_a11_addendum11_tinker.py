"""Synthetic SDK and ledger. Exercise the reviewed loop without external calls."""
from collections import Counter
from contextlib import ExitStack, redirect_stdout
import datetime as dt
from decimal import Decimal
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import operations.p012
from operations.p012 import a11_addendum11_tinker as a, a11_addendum11_t4_prior as prior
from operations.p012 import a11_addendum11_release as release
from operations.p012 import a11_addendum11_t1p as p


RATES = dict(train="0.737",prefill="0.10",sample="0.50")


def future(value):
    return NS(result=lambda:value)


def saved(value):
    return NS(model_dump=lambda **kwargs:value)


class Registration(unittest.TestCase):
    def test_complete_plan_and_p_deferral(self):
        plan = a.plan()
        self.assertEqual(len({r["run_id"] for r in plan}),26)
        self.assertEqual(Counter(r["block"] for r in plan),{"T1":8,"T5":6,"T4":12})
        self.assertEqual([(j["block"],j["model"],j["cell"],j["task"],j["learning_rate"],j["seed"]) for j in plan],
            [("T1",a.M4,c,"math",a.ORIGINAL[a.M4],s) for _ in range(2) for s in (17,29) for c in "LR"] +
            [("T5",m,c,"gsm8k",a.ORIGINAL[m],29) for m in (a.M4,a.M9) for c in "LPR"] +
            [("T4",a.M4,c,t,lr,17) for t in ("math","gsm8k") for lr in (1.635e-4,4.905e-5) for c in "LPR"])
        for job in plan[:8]:
            self.assertEqual(job["run_id"],a.t.request("T1",job["kind"],job["cell"],job["seed"])["run_id"])
        with self.assertRaises(a.Stop):
            a.schedule("a11_9_t1_long_p_s17")
        with self.assertRaises(a.Stop):
            a.binding(dict(plan[0],seed=29))
        with self.assertRaises(a.Stop):
            a.schedule("a11_9_t2_long_l_s17")

    def test_cost_decimal_and_nonfinite(self):
        tokens = dict(train=858902,prefill=525003,sample=5000000)
        self.assertEqual(a.cost(tokens,RATES),(Decimal("0.737")*858902 + Decimal(".10")*525003 + 2500000)/1000000)
        for value in (-1,0,"NaN","Infinity"):
            with self.assertRaises(a.Stop):
                a.cost(tokens,dict(RATES,train=value))

    def test_old_sampler_must_be_live_and_exact(self):
        self.assertEqual(len({r["run_id"] for r in prior.plan()}),6)
        self.assertTrue(all(r["validation_only"] and r["seed"]==17 for r in prior.plan()))
        key = NS(checkpoint_type="sampler",training_run_id="test")
        sdk = NS(ParsedCheckpointTinkerPath=NS(from_tinker_path=lambda path:key),NotFoundError=FileNotFoundError)
        item = NS(tinker_path="example",checkpoint_type="sampler",base_model=a.M4,expires_at=None)
        client = NS(list_checkpoints=lambda _:future(NS(checkpoints=[item])))
        self.assertTrue(prior.present(sdk,client,"example"))
        self.assertFalse(prior.present(sdk,client,"other"))
        item.expires_at = dt.datetime(2020,1,1,tzinfo=dt.timezone.utc)
        self.assertFalse(prior.present(sdk,client,"example"))
        client.list_checkpoints = Mock(side_effect=FileNotFoundError)
        self.assertFalse(prior.present(sdk,client,"example"))
        client.list_checkpoints = Mock(side_effect=PermissionError)
        with self.assertRaises(PermissionError):
            prior.present(sdk,client,"example")

    def test_t1p_closed_without_review_and_bound_to_reviewed_commit(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            root=Path(tmp)
            with patch.object(p,"DATA",root),patch.object(p,"GATE",root/"pointer.json"):
                self.assertEqual(p.plan(),[])
                with self.assertRaises(a.Stop):
                    p.binding(p.candidates()[0]["run_id"])
                audit="e"*40
                target="a"*40
                pointer=dict(commit=audit,path="audit/claude/20261231a/VERDICT_ADDENDUM9_T0.json")
                p.GATE.write_text(json.dumps(pointer))
                for kind in ("long","concise"):
                    (root/(kind+".jsonl")).write_text(kind)
                digests={k:a.sha256_file(root/(k+".jsonl")) for k in ("long","concise")}
                report=dict(files_sha256=digests,rows=4096,complete_concise=dict(fallback_rows=0))
                (root/"REPORT.json").write_text(json.dumps(report))
                old={f"{target}:{file}":file.read_bytes() for file in root.iterdir()}
                verdict=dict(target_commit=target,verdict="changes_required",files_sha256=digests)
                def show(*args):
                    if args[0]=="merge-base":
                        return b""
                    return json.dumps(verdict).encode() if args[1].startswith(audit+":") else old[args[1]]
                with patch.object(p,"git",side_effect=show):
                    with self.assertRaises(a.Stop):
                        p.plan()
                    verdict["verdict"]="accepted"
                    self.assertEqual({(j["kind"],j["cell"],j["seed"]) for j in p.plan()},
                                      {(k,"P",s) for k in ("long","concise") for s in (17,29)})
                    verdict["long_sha256"]="f"*64
                    with self.assertRaises(a.Stop):
                        p.plan()
                    verdict.pop("long_sha256")
                    (root/"concise.jsonl").write_bytes(b"tampered")
                    with self.assertRaises(a.Stop):
                        p.plan()


class DryRun(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        temp=Path(self.stack.enter_context(tempfile.TemporaryDirectory(dir=".")))
        self.tmp=Path(temp.name)
        self.stdout=self.stack.enter_context(redirect_stdout(StringIO()))
        self.stack.enter_context(patch.object(a,"RUNS",self.tmp/"runs"))
        self.stack.enter_context(patch.object(a,"DEADLINE",dt.datetime(2099,1,1,tzinfo=dt.timezone.utc)))
        self.stack.enter_context(patch.object(a,"verify_sources"))
        self.stack.enter_context(patch.object(a.old.importlib.metadata,"version",
            side_effect={**a.t.VERSIONS,"math-verify":"0.8.0"}.__getitem__))
        previous=os.environ.get("P012_CODE_COMMIT")
        if previous is None:
            self.addCleanup(os.environ.pop,"P012_CODE_COMMIT",None)
        else:
            self.addCleanup(os.environ.__setitem__,"P012_CODE_COMMIT",previous)
        self.ledger=Mock()
        self.ledger.prices.return_value=RATES
        self.ledger.reserve.return_value=True
        self.stack.enter_context(patch.object(operations.p012,"a11_addendum11_ledger",self.ledger,create=True))
        self.service=Mock()
        self.service.close.return_value=future(None)
        self.factory=Mock(return_value=self.service)
        self.sdk=NS(ServiceClient=self.factory,SamplingParams=dict,AdamParams=dict,RestClient=Mock())
        self.stack.enter_context(patch.dict(sys.modules,{"tinker":self.sdk,
            "tinker_cookbook.supervised.common":NS(compute_mean_nll=lambda *args:.25)}))
        trainer=Mock()
        trainer.get_info.return_value=saved({"synthetic":True})
        trainer.forward_backward.return_value=future(NS(loss_fn_outputs=[{"logprobs":None}]*8,metrics={}))
        trainer.optim_step.return_value=future(NS(metrics={}))
        trainer.save_state.return_value=future(saved({"path":"memory-state"}))
        trainer.save_weights_for_sampler.return_value=future(saved({"path":"memory-sampler"}))
        self.service.create_lora_training_client.return_value=future(trainer)
        seq=NS(tokens=[4,5],stop_reason="stop",sequence_id="synthetic")
        self.sampler=Mock(model_path="synthetic")
        self.sampler.sample.return_value=future(NS(sequences=[seq],prompt_cache_hit_tokens=0))
        self.service.create_sampling_client.return_value=future(self.sampler)
        self.trainer=trainer
        prompt=NS(length=3,to_ints=lambda:[1,2,3])
        tokenizer=NS(apply_chat_template=lambda *args,**kwargs:prompt.to_ints(),
                     decode=lambda *args,**kwargs:"\\boxed{2}")
        renderer=NS(build_generation_prompt=lambda _:prompt,get_stop_sequences=lambda:[248046])
        self.loader=self.stack.enter_context(patch.object(a.old,"load_renderer",return_value=(tokenizer,renderer)))
        datum=NS(model_input=NS(length=3),loss_fn_inputs={"weights":None})
        self.stack.enter_context(patch.multiple(a.old, rendered_datum=lambda *args,**kwargs:(datum,{}),
            normalize_batch=lambda batch:(batch,6571.0),epoch_order=lambda n,seed,epoch:list(range(n))))
        self.job=next(j for j in a.plan() if j["block"]=="T4" and j["task"]=="gsm8k" and j["cell"]=="L")
        self.bound=dict(job=self.job,asset={},reference_sha256="c"*64,accepted_review_commit="a"*40,
            dataset=self.fixture("train",512),forecast_tokens={"train":3072,"prefill":9,"sample":6},
            evaluations={"greedy":self.fixture("greedy",2),"holdout500":self.fixture("holdout500",1)})
        self.stack.enter_context(patch.object(a,"binding",return_value=self.bound))

    def fixture(self,name,n):
        path=self.tmp/(name+".jsonl")
        path.write_text("".join(json.dumps(dict(id=i,problem="sum",gold="2"))+"\n" for i in range(n)))
        return dict(path=str(path),task="gsm8k",sha256=a.sha256_file(path))

    def test_original_training_loop_uses_lower_rate_then_two_scored_splits(self):
        report=a.run(self.job["run_id"])
        self.assertEqual(report["tokens"],self.bound["forecast_tokens"])
        self.assertEqual(report["evaluations"]["greedy"]["accuracy"],1)
        self.assertEqual(report["evaluations"]["holdout500"]["accuracy"],1)
        self.assertEqual(self.trainer.optim_step.call_count,128)
        self.assertEqual(self.trainer.optim_step.call_args_list[0].args[0]["learning_rate"],self.job["learning_rate"])
        self.assertTrue(all(c.args[0]["learning_rate"]==a.ORIGINAL[a.M4] for c in self.loader.call_args_list))
        self.assertEqual(self.sampler.sample.call_count,3)
        self.assertEqual([c.kwargs["sampling_params"]["seed"] for c in self.sampler.sample.call_args_list],[17,18,17])
        self.assertEqual(self.trainer.save_state.call_args.kwargs["ttl_seconds"],60*86400)
        self.assertTrue((a.RUNS/self.job["run_id"]/"COMPLETE.json").is_file())
        self.assertNotIn("memory-sampler",self.stdout.getvalue())
        self.assertIn('"step": 1,',self.stdout.getvalue())
        self.ledger.reserve.assert_called_once_with(self.job["run_id"],a.cost(report["tokens"],RATES))
        self.ledger.settle.assert_called_once_with(self.job["run_id"],Decimal(report["upper_usd"]))
        with self.assertRaises(a.Stop):
            a.run(self.job["run_id"])
        self.ledger.reserve.assert_called_once()

    def test_rejection_has_no_service_or_output(self):
        self.ledger.reserve.return_value=False
        self.assertFalse(a.run(self.job["run_id"])["admitted"])
        self.factory.assert_not_called()
        self.ledger.settle.assert_not_called()
        self.assertFalse(a.RUNS.exists())

    def test_ambiguous_failure_remains_reserved_and_cannot_repeat(self):
        self.trainer.forward_backward.side_effect=RuntimeError("simulated")
        with self.assertRaises(RuntimeError):
            a.run(self.job["run_id"])
        self.ledger.settle.assert_not_called()
        self.assertIs(a.old.load_renderer,self.loader)
        with self.assertRaises(a.Stop):
            a.run(self.job["run_id"])
        self.ledger.reserve.assert_called_once()
        self.assertTrue((a.RUNS/self.job["run_id"]/"training/PARTIAL_USAGE.json").is_file())

    def test_historical_t4_never_trains(self):
        job=prior.prior(self.job)
        bound=dict(self.bound,job=job,evaluations={"holdout500":self.fixture("previous",500)},
                   forecast_tokens={"train":0,"prefill":1500,"sample":1000})
        with patch.object(prior,"source",return_value=(bound,"synthetic")),patch.object(prior,"present",return_value=True):
            report=prior.run(job["run_id"])
        self.assertEqual(report["tokens"]["train"],0)
        self.assertEqual(report["evaluations"]["holdout500"]["questions"],500)
        self.service.create_lora_training_client.assert_not_called()
        self.ledger.settle.assert_called_once()

    def test_historical_missing_adapter_costs_nothing(self):
        job=prior.prior(self.job)
        with patch.object(prior,"source",return_value=(self.bound,"synthetic")),patch.object(prior,"present",return_value=False):
            report=prior.run(job["run_id"])
        self.assertFalse(report["available"])
        self.service.create_lora_training_client.assert_not_called()
        self.ledger.reserve.assert_not_called()

    def test_private_reconstruction_and_numeric_only_staging(self):
        self.bound["asset"] = {"revision":"b"*40}
        report = a.run(self.job["run_id"])
        paid = report["upper_usd"]
        stamp = "2026-12-25T12:00:00-08:00"
        price = self.tmp/"tinker-prices-20261225.html"
        price.write_text("synthetic price source")
        record = dict(day="20261225",url=release.ledger.URL,sha256=a.sha256_file(price),rates={a.M4:RATES})
        db = sqlite3.connect(self.tmp/"admissions.sqlite")
        self.addCleanup(db.close)
        with db:
            db.execute("CREATE TABLE jobs(id,opened,forecast,held,prior_paid,prior_reserved,price_record,closed,paid)")
            db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)", (self.job["run_id"],stamp,paid,
                str(Decimal(paid)*Decimal("1.5")),"1","10",json.dumps(record),stamp,paid))
        with patch.object(release.ledger,"ROOT",self.tmp),patch.object(release,"BASE",self.tmp/"public"), \
                patch.object(a.t,"prompt_ids",return_value=[1,2,3]):
            paths = release.prepare(self.job["run_id"])
            self.assertEqual(paths,release.prepare(self.job["run_id"]))
            self.assertEqual(set(p.name for p in paths),
                             {"TRAIN.jsonl","REQUEST.json","RESULT.json","greedy.jsonl","holdout500.jsonl"})
            first = json.loads(next(p for p in paths if p.name=="TRAIN.jsonl").read_bytes().splitlines()[0])
            self.assertEqual(first["target_tokens"],6571.0)
            self.assertIs(type(first["target_tokens"]),float)
            for p in paths:
                text = p.read_text()
                self.assertNotIn("memory-sampler",text)
                self.assertNotIn("memory-state",text)
                self.assertNotIn(str(self.tmp),text)
                self.assertNotIn("boxed{2}",text)
            with db:
                db.execute("UPDATE jobs SET paid='0'")
            with self.assertRaisesRegex(ValueError,"ledger"):
                release.prepare(self.job["run_id"])

    def test_staging_refuses_service_identifiers(self):
        for bad in (b'{"sequence_id":"opaque"}',b'{"path":".local/example"}',b'tinker://private',
                    b'{"token_ids":[0]}',b'{"id":"not public"}'):
            with patch.object(release,"packet",return_value={"RESULT.json":bad}), \
                    patch.object(release,"BASE",self.tmp/"public"):
                with self.assertRaisesRegex(ValueError,"Unsafe"):
                    release.prepare(self.job["run_id"])
            self.assertFalse((self.tmp/"public").exists())
