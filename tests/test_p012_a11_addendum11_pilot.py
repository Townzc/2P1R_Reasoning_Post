"""T3 CPU verification. The synthetic provider below never constructs an SDK client."""
from concurrent.futures import Future
from contextlib import ExitStack, closing
from decimal import Decimal
import importlib.metadata as metadata
import json
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum11_pilot as p
from operations.p012 import a11_addendum11_pilot_review as review

d = p.d


def ready(value):
    f = Future()
    f.set_result(value)
    return f


def admission():
    return dict(date_pst=p.now().date().isoformat(), charged_usd=170, reserved_usd=105,
                pilot_reserved_usd=5, prices_per_million=d.PRICES)


class Fake:
    def __init__(self, fmt):
        self.train_count = self.eval_count = self.teacher_count = 0
        tok = fmt.teacher.tokenizer
        self.answer = tok.encode_ordinary(" test"*2250)+[248069]+tok.encode_ordinary(r"\boxed{4}")+[d.TSTOP]
        self.missing = False

    def create_sampling_client(self, **kw):
        self.teacher = "base_model" in kw
        return ready(self)

    def sample(self, prompt, num_samples, sampling_params):
        assert sampling_params.max_tokens == 16384 and sampling_params.temperature == .7 and num_samples == 1
        if self.teacher:
            self.teacher_count += 1
            if self.missing and self.teacher_count == 1:
                raise RuntimeError("synthetic unknown call")
            tokens = self.answer if sampling_params.seed != 30005 else [248046]
        else:
            self.eval_count += 1
            tokens = [200001,200004,14,200010,d.SSTOP]
        return ready(SimpleNamespace(sequences=[SimpleNamespace(tokens=tokens,stop_reason="stop",sequence_id="fake")]))

    def create_lora_training_client(self, **kw):
        assert kw["base_model"] == d.STUDENT and kw["rank"] == 32 and kw["seed"] == 17
        return ready(self)

    def forward_backward(self, data, loss_fn):
        self.train_count += 1
        assert len(data) == 8 and loss_fn == "cross_entropy"
        return ready(SimpleNamespace(loss_fn_outputs=[
            dict(logprobs=SimpleNamespace(data=[-1.]*v.model_input.length)) for v in data]))

    def optim_step(self, params):
        assert params.learning_rate == d.old.cosine_lr(d.LR,(self.train_count-1)%8,8)
        return ready(None)

    def save_weights_for_sampler(self, name, ttl_seconds):
        assert ttl_seconds is None
        return ready(SimpleNamespace(path="tinker://synthetic/"+name))


class Budget(unittest.TestCase):
    def test_review_caps_use_actual_phases_before_optional_cuts(self):
        jobs = [(1,"a",Decimal("5")),(2,"b",Decimal("5")),
                (3,"c",Decimal("20")),(4,"d",Decimal("10"))]
        for amount,keep in [(240,[1,2,3,4]),(241,[1,2,3]),(251,[1,2]),(271,[])]:
            decision = review.project(jobs,amount)
            self.assertEqual(decision["retained_phases"],keep)
            self.assertFalse(decision["live_admission_granted"])
        decision = review.project(jobs,240)
        self.assertEqual(Decimal(decision["all_phases_usd"]),280)
        self.assertFalse(decision["ordered_forecast"][-1]["next_job_projected_to_fit"])

    def test_no_phase_on_failed_pilot_or_incomplete_budget(self):
        ledger = dict(date_pst="2026-12-25",spent_other_usd=18,
                      remaining_other_usd=dict(T0=9,T1=22,T4=27,T5=11))
        result = dict(usage=dict(uncached_upper_usd="1.2",unresolved=0),gates=dict(qualified=False))
        budget = review.budget(ledger,result,{},[],Decimal("1.2"))
        self.assertFalse(budget["training_admitted"])
        self.assertEqual(budget["retained_phases"],[])
        del ledger["remaining_other_usd"]["T1"]
        with self.assertRaises(d.Stop):
            review.budget(ledger,result,{},[],Decimal("1.2"))

    def test_exact_allocation_and_prices(self):
        doc = admission()
        self.assertEqual(p.admission(doc,p.now()), Decimal(275))
        for key,value in [("reserved_usd",105.01),("pilot_reserved_usd",4.99),("charged_usd",-1),
                          ("prices_per_million",{}),("date_pst","2000-01-01")]:
            with self.assertRaises(d.Stop):
                p.admission(dict(doc,**{key:value}),p.now())

    def test_bound_before_any_request(self):
        with closing(sqlite3.connect(":memory:")) as db, ExitStack() as stack:
            j = p.Journal(db,admission(),stack,{})
            j.reserve([("a","teacher",{},Decimal("4.9999"))])
            with self.assertRaises(d.Stop):
                j.reserve([("b","teacher",{},Decimal("0.0002"))])
            self.assertEqual(p.usage(db)["unresolved"],1)
            with self.assertRaises(d.Stop):
                p.Journal(db,admission(),stack,{})


def available():
    try:
        return all(metadata.version(k) == v for k,v in d.VERSIONS.items())
    except metadata.PackageNotFoundError:
        return False


@unittest.skipUnless(available(), "use the isolated T3 environment")
class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.fmt, cls.rows, cls.tests = d.prepare()

    def test_native_inputs_and_sequences(self):
        self.assertEqual(len(self.plan["pilot_parents"]),64)
        self.assertEqual(len(self.plan["eval_ids"]),1000)
        self.assertEqual(self.plan["pilot_parents"][0]["seeds"],[30005,30006,30007,30008])
        self.assertLess(Decimal(self.plan["max_usd"]),Decimal("5"))
        self.assertEqual(len(p.training_order(45)),64)
        self.assertEqual(set(p.training_order(45)),set(range(45)))
        with self.assertRaises(d.Stop):
            p.training_order(44)

    def test_exact_thinking_parsing_and_length(self):
        fmt = self.fmt
        r = dict(problem="test",gold="4")
        body = fmt.teacher.tokenizer.encode_ordinary(r"\boxed{4}")
        def judge(tokens):
            return fmt.judge(r,dict(tokens=tokens+[d.TSTOP],stop_reason="stop"))[0]
        self.assertEqual(judge([42,248069]+body),"accepted")
        self.assertEqual(judge([42,248069,248069]+body),"markers")
        self.assertEqual(judge([248068,42,248069]+body),"markers")
        self.assertEqual(judge(body),"markers")
        self.assertEqual(judge([42,248069,42]),"answer")
        self.assertEqual(judge(fmt.teacher.tokenizer.encode_ordinary(" hello"*8300)+[248069]+body),"too_long")

    def test_full_private_execution_and_offline_replay(self):
        fake = Fake(self.fmt)
        # Synthetic rows exercise every branch except real service construction.
        rows = [dict(r,gold="4") for r in self.rows]
        with TemporaryDirectory() as tmp, patch.object(p,"WORK",p.Path(tmp)), \
             patch.object(d,"prepare",return_value=(dict(self.plan),self.fmt,rows,self.tests)), \
             patch.object(p,"connect",return_value=fake) as connector, patch("builtins.print"):
            plan = dict(self.plan,runner_sha256=d.sha256_file(p.Path(p.__file__)))
            p.freeze(p.WORK/"PLAN.json",plan)
            p.execute(admission())
            p.execute()
            p.execute(admission())
            connector.assert_called_once()
            self.assertEqual((fake.teacher_count,fake.train_count,fake.eval_count),(65,16,40))
            summary = json.loads((p.WORK/"RESULT.json").read_bytes())
            self.assertTrue(all(summary["gates"].values()))
            self.assertFalse(summary["training_admitted"])
            self.assertEqual(summary["generation"]["qualified"],64)
            self.assertEqual(p.status()["unresolved"],0)
            self.assertLess(Decimal(p.status()["total_at_risk_usd"]),5)
            self.assertNotIn("tinker://",json.dumps(summary))
            ledger = dict(date_pst=p.now().date().isoformat(),spent_other_usd=1,
                          remaining_other_usd=dict(T0=9,T1=22,T4=27,T5=11))
            files,budget = review.packet(ledger)
            connector.assert_called_once()
            self.assertEqual(len(files),9)
            self.assertEqual(len(json.loads(files["EVALUATION.json"])["questions"]),1000)
            self.assertEqual(len(json.loads(files["PREDICTIONS.json"])["frozen"]),12)
            self.assertEqual(len(json.loads(files["REQUESTS.json"])["grid"]),16)
            self.assertEqual(json.loads(files["RENDERING.json"])["pilot_samples"]["thinking"]["parsed_text_and_end"],20)
            self.assertEqual(Decimal(budget["spent_and_forecast_other_usd"]),70)
            self.assertTrue(all(b"tinker://" not in raw and b"\\boxed{" not in raw for raw in files.values()))

    def test_unknown_outcome_is_never_reissued(self):
        fake = Fake(self.fmt)
        fake.missing = True
        with closing(sqlite3.connect(":memory:")) as db, ExitStack() as stack, patch.object(p,"connect",return_value=fake):
            j = p.Journal(db,admission(),stack,self.plan)
            with self.assertRaises(d.Stop):
                j.sample("teacher",[("a",[1],30005),("b",[2],30006)])
            self.assertEqual(p.usage(db)["unresolved"],1)
            self.assertEqual(p.usage(db)["completed"],{"teacher":1})
            with self.assertRaises(d.Stop):
                p.Journal(db,admission(),stack,self.plan)
            self.assertEqual(fake.teacher_count,2)


if __name__ == "__main__":
    unittest.main()
