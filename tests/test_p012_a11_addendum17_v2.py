"""No API client, private files, model or live accounting required for CPU tests."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
from unittest import TestCase, mock

from operations.p012 import a11_addendum17_v2 as main
from operations.p012 import a11_addendum17_v2_analysis as analysis
from operations.p012 import a11_addendum17_v2_ledger as b
from operations.p012 import a11_addendum17_v2_plan as p
from operations.p012 import a11_addendum17_v2_runtime as runtime
from operations.p012 import a11_addendum17_v2_state as st
from operations.p012 import a11_addendum17_v2_transport as sdk

R, L = p.ORDER
now = dt.datetime(2026, 12, 29, 2, tzinfo=p.ledger.PST)
REV = "c" * 40
PROOF = dict(revision="a" * 40, audit_file="offline", sha256="a" * 64)


def reading(n=R, cash="4.45", attempt=0):
    return dict(
        run_id=n,
        balance_usd=cash,
        source="portal",
        as_of=now.isoformat(),
        attempt=attempt,
        release=REV,
    )


class Registration(TestCase):
    def test_only_registered_pair(self):
        self.assertEqual([p.g.name("gsm8k", arm) for arm in "RL"], list(p.ORDER))
        for n, k, rate, steps in [(R, "R", 4.905e-6, 1024), (L, "L", 1.635e-4, 128)]:
            z = p.request(n)
            self.assertEqual(
                (
                    z["model"],
                    z["task"],
                    z["seed"],
                    z["draw"],
                    z["cell"],
                    z["learning_rate"],
                ),
                ("Qwen/Qwen3.5-4B", "gsm8k", 17, 20261203, k, rate),
            )
            self.assertEqual(z["dose"]["expected_updates"], steps)
            self.assertEqual(set(z["evaluations"]), {"greedy"})
            self.assertEqual(z["evaluations"]["greedy"]["concurrency"], 8)
            original = p.g.template(n)
            original["evaluations"]["greedy"]["concurrency"] = 8
            self.assertEqual(
                {k for k in z if z[k] != original.get(k)},
                {
                    "protocol",
                    "owner_scope",
                    "recovery_interval",
                    "recoveries",
                    "reserve_usd",
                    "inflight_usd",
                    "original_registration",
                },
            )

    def test_block_other_jobs(self):
        for n in [
            p.MATH,
            p.g.ORDER[2],
            R.replace("4b", "9b"),
            R.replace("s17", "s29"),
            R + "_recovery",
            R.replace("_r_", "_p_"),
            None,
        ]:
            with self.assertRaises(p.Stop):
                p.request(n)

    def test_binding_rejects_other_recipe(self):
        for field, value in (
            ("seed", 29),
            ("model", p.a.M9),
            ("learning_rate", 1e-4),
            ("draw", 20261204),
            ("reserve_usd", "0"),
        ):
            with self.assertRaises(p.Stop):
                p.gate(dict(p.request(R), **{field: value}), REV, PROOF)

    def test_forecast(self):
        self.assertEqual(p.START, D("283.499624115"))
        self.assertEqual(p.forecast(), D("1.984217708"))
        self.assertEqual(p.START + p.forecast(), D("285.483841823"))
        self.assertEqual(p.CAP, D("288"))
        self.assertEqual(p.MAX_WAVE, D("0.0165624"))
        for n in p.ORDER:
            q = p.request(n)
            self.assertEqual(D(q["reserve_usd"]), D(q["forecast_usd"]) + p.MAX_WAVE)

    def test_real_layout(self):
        r, l = map(p.layout, p.ORDER)
        self.assertEqual(r.batches[:128], l.batches)
        self.assertEqual((len(r.batches), len(l.batches)), (1024, 128))
        self.assertEqual(max(x[1] for x in r.batches), 3258)
        self.assertEqual(sum(x[1] for x in r.batches), 2079808)
        self.assertEqual(len(r.prompts), 1319)
        self.assertEqual(
            (r.prompts, max(r.prompts), sum(r.prompts)), (l.prompts, 223, 126917)
        )
        for given in (dict(raw=b"{}"), dict(order_raw=b"[]")):
            with self.assertRaises(p.Stop):
                p.layout(R, **given)

    def test_review_exact_and_unconditional(self):
        v = dict(verdict="accepted", target_commit=REV)
        p.validate_verdict(v, REV)
        for k, x in [
            ("verdict", "conditional"),
            ("conditions", [1]),
            ("packet", p.g.PACKET.name),
            ("target_commit", p.BASE),
            ("requires_owner_approval", True),
            ("blocking", 1),
            ("hold", True),
            ("test_only", True),
            ("must_fix", True),
        ]:
            with self.assertRaises(p.Stop):
                p.validate_verdict(dict(v, **{k: x}), REV)

    def test_missing_review_stops(self):
        with mock.patch.object(p.c, "git", return_value=b""):
            with self.assertRaises(p.Stop):
                p.review(REV)

    def test_registry_not_modified(self):
        self.assertEqual(p.g.template(R)["evaluations"]["greedy"]["concurrency"], 32)
        self.assertEqual(p.g.ORDER[0], p.MATH)
        self.assertEqual(p.g.CAP, D(288))

    def test_prefix_is_descriptive(self):
        rows = p.a.t.jsonl(p.EVIDENCE[1])
        self.assertEqual(len(rows), 862)
        self.assertEqual(sum(z["input_tokens"] for z in rows), 2966764)
        self.assertTrue(
            all(
                set(z)
                == {"step", "target_tokens", "input_tokens", "learning_rate", "loss"}
                for z in rows
            )
        )
        self.assertEqual(p.a.sha256_file(p.EVIDENCE[1]), p.PREFIX_SHA)
        self.assertIsNone(p.math_record()["score"])
        self.assertIsNone(p.c.read(p.EVIDENCE[2])["pass_16"])


def event(label, ident, stamp=0, **k):
    return (
        stamp,
        stamp + 1,
        label,
        dict(request_id=ident, model_id="test:train:0", base_model=p.a.M4, **k),
    )


class Trace(TestCase):
    def setUp(self):
        self.ctx = p.layout(R)
        w = self.ctx.batches[0][1]
        self.fw = event("FwdBwdRequest", "b", 2, token_count=w)
        self.marker = event("FwdBwdRequest [IN-FLIGHT]", "b", 3, token_count=w)
        self.full = [
            event("CreateModelRequest", "a"),
            self.fw,
            self.marker,
            event("OptimStepRequest", "c", 4),
        ]
        self.info = dict(
            source=None,
            model="test:train:0",
            sent=[1],
            received=[1],
            saves=[],
            sampler=False,
        )

    def test_exact_marker_only(self):
        events, num = p.clean_trace(self.full)
        self.assertEqual((len(events), num), (3, 1))
        sdk.verify_training_events(events, self.info, self.ctx, None)

    def test_marker_cannot_replace_original(self):
        for ev in [[self.marker], [self.full[0], self.marker, self.full[-1]]]:
            with self.assertRaises(p.Stop):
                p.clean_trace(ev)

    def test_marker_different_fields(self):
        for k, v in [
            ("model_id", "b"),
            ("request_id", "c"),
            ("token_count", 42),
            ("other", "x"),
        ]:
            with self.assertRaises(p.Stop):
                p.clean_trace(
                    [self.fw, (*self.marker[:3], dict(self.marker[3], **{k: v}))]
                )

    def test_duplicate_ordinary_rejected(self):
        events, n = p.clean_trace(self.full[:2] + [self.fw, self.full[-1]])
        self.assertEqual(n, 0)
        with self.assertRaises(p.Stop):
            sdk.verify_training_events(events, self.info, self.ctx, None)
        with self.assertRaises(p.Stop):
            p.clean_trace(self.full + [self.fw])

    def test_other_trace_changes(self):
        good = p.clean_trace(self.full)[0]
        for bad in [
            good[1:],
            good[:2],
            good[::-1],
            good[:1] + [event("FwdBwdRequest", "b", 2, token_count=43)] + good[2:],
            good + [event("SaveWeightsRequest", "e", 6)],
        ]:
            with self.assertRaises(p.Stop):
                sdk.verify_training_events(bad, self.info, self.ctx, None)

    def test_optimizer_must_survive(self):
        info = dict(
            is_lora=True,
            lora_rank=32,
            model_data=dict(model_name=p.a.M4),
            optimizer_config=dict(type="adamw"),
        )
        sdk.info_ok(info)
        for changed in (None, {}, {"type": "unsupported"}):
            with self.assertRaises(p.Stop):
                sdk.info_ok(dict(info, optimizer_config=changed))
        data = Obj(
            base_model=p.a.M4,
            is_lora=True,
            lora_rank=32,
            train_attn=True,
            train_unembed=True,
            train_mlp=True,
            optimizer_config=None,
        )
        with self.assertRaises(p.Stop):
            sdk.weights_ok(data, True)

    def test_sanitized_error(self):
        err = type("RequestFailedError", (Exception,), {})(
            "Session has expired. private-data"
        )
        err.category = "server"
        item = st.safe_error(err)
        self.assertEqual(
            (item["error"], item["reason"], item["category"]),
            ("RequestFailedError", "session expired", "server"),
        )
        self.assertNotIn("private", str(item))


class Local:
    def __init__(self, n=R):
        self.state = st.State(p.layout(n))
        self.valid = True
        self.sealed = False
        self.ceiling = D(4)
        self.events = []

    def record(self, e):
        self.state.apply(e)
        self.events.append(e)

    def append(self, kind, **kw):
        self.record(dict(kind=kind, **kw))

    def replay(self):
        s = st.State(self.state.layout)
        for e in self.events:
            s.apply(e)
        return s


class Fake:
    def __init__(self, stop=None, bad=False, missing=(), loss=0.25, offline=False):
        self.stop = stop
        self.missing = missing
        self.bad = bad
        self.loss = loss
        self.offline = offline
        self.submitted = []
        self.updates = []

    def interrupted(self, j):
        return dict(trace_sha256="e" * 64, markers=0, attempt=len(j.state.tries) - 1)

    def connect(self, s):
        if self.offline:
            raise ConnectionError("cannot reconnect")
        sid = "cpu" + str(len(s.tries))
        self.model = None if s.sampler else sid + ":train:0"
        self.total = s.layout.total
        return sid, self.model, bool(s.last[1] and not s.sampler and not self.bad)

    def update(self, i):
        self.updates.append(i)
        if i == self.stop:
            raise TimeoutError("update")
        return self.loss

    def save(self, step, training):
        if self.stop == "save":
            raise TimeoutError("save")
        if self.stop == "sampler" and not training:
            raise TimeoutError("sampler")
        return (
            st.train_path(self.model, step, self.total)
            if training
            else st.sampler_path(self.model)
        )

    def prune(self, uri, s):
        assert s.kept[0][1] == uri and len(s.kept) == 3

    def start_sampling(self, path):
        if self.stop == "evaluation":
            raise TimeoutError("evaluation")

    def sample(self, i):
        self.submitted.append(i)
        if i in self.missing:
            raise TimeoutError("missing answer")
        return dict(index=i, seed=i + 17, reason="stop", tokens=[1, p.STOP])

    def close(self, ok):
        pass


class Recovery(TestCase):
    def interruption(self, step):
        j = Local()
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(stop=step))
        self.assertEqual(j.state.step, step - 1)
        expected = (step - 1) // 64 * 64
        self.assertEqual(j.state.last[0], expected)
        fresh = Fake()
        runtime.execute(j, fresh)
        s = j.replay()
        self.assertEqual(s.report(), j.state.report())
        self.assertTrue(s.complete)
        self.assertEqual([x["step"] for x in s.train], list(range(1, 1025)))
        self.assertEqual(fresh.updates, list(range(expected + 1, 1025)))
        self.assertEqual(sum(g["count"] for g in s.overlap(True)), step - 1 - expected)
        self.assertTrue(all(z["mae"] == 0 for z in s.overlap(True)))
        self.assertEqual([k for k, _ in s.kept], [960, 1024])
        self.assertTrue(
            all(
                x["learning_rate"] == p.a.old.cosine_lr(4.905e-6, i, 1024)
                for i, x in enumerate(s.train)
            )
        )
        self.assertEqual(
            s.spent["train"],
            2079808 + sum(x[1] for x in s.layout.batches[expected:step]),
        )
        self.assertEqual(s.spent["sample"], 2638)

    def test_step_1(self):
        self.interruption(1)

    def test_step_63(self):
        self.interruption(63)

    def test_step_64(self):
        self.interruption(64)

    def test_step_65(self):
        self.interruption(65)

    def test_step_862(self):
        self.interruption(862)

    def test_step_1023(self):
        self.interruption(1023)

    def test_step_1024(self):
        self.interruption(1024)

    def test_save_receipt_missing_without_remote_state(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake("save"))
        self.assertEqual(j.state.step, 64)
        runtime.execute(j, Fake())
        self.assertEqual(j.state.overlap()[0]["count"], 64)

    def test_sampler_receipt_missing(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake("sampler"))
        second = Fake()
        runtime.execute(j, second)
        self.assertEqual(second.updates, [])
        self.assertEqual(j.state.spent["train"], 259976)

    def test_only_resend_missing(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(missing=[8, 11]))
        self.assertEqual(len(j.state.answers), 14)
        other = Fake()
        runtime.execute(j, other)
        self.assertEqual(sorted(other.submitted), [8, 11, *range(16, p.N)])
        self.assertEqual(other.updates, [])
        self.assertEqual(j.state.spent["sample"], 2638 + 8192)
        self.assertEqual(
            j.state.spent["prefill"],
            126917 + sum(j.state.layout.prompts[x] for x in [8, 11]),
        )
        self.assertEqual(j.state.report()["attempts"][0]["missing_seeds"], [25, 28])

    def test_disconnected_twice_then_sampling(self):
        j = Local(L)
        for service in [Fake(30), Fake(75), Fake(missing=[1])]:
            with self.assertRaises(TimeoutError):
                runtime.execute(j, service)
        runtime.execute(j, Fake())
        self.assertEqual(j.state.report()["attempts"][-1]["attempt"], 3)
        self.assertEqual(j.state.report()["tokens"], j.replay().spent)

    def test_resume_unreachable_before_send(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(65))
        n = len(j.events)
        with self.assertRaises(ConnectionError):
            runtime.execute(j, Fake(offline=True))
        self.assertEqual(len(j.events), n)

    def test_missing_optimizer(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(65))
        with self.assertRaises(p.Stop):
            runtime.execute(j, Fake(bad=True))
        self.assertEqual(len(j.state.tries), 1)

    def test_limit_four(self):
        j = Local(L)
        for _ in range(5):
            with self.assertRaises(TimeoutError):
                runtime.execute(j, Fake(1))
        with self.assertRaises(p.Stop):
            runtime.execute(j, Fake())
        self.assertEqual(len(j.state.tries), 5)

    def test_exact_mae_boundary(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(69))
        runtime.execute(j, Fake(loss=0.27))
        self.assertTrue(j.state.complete)
        self.assertEqual(j.state.overlap()[0]["mae"], 0.02)

    def test_excess_mae_stops_before_new_step(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(69))
        fresh = Fake(loss=0.2701)
        with self.assertRaises(p.Stop):
            runtime.execute(j, fresh)
        self.assertEqual(fresh.updates, [65, 66, 67, 68])
        self.assertTrue(j.replay().blocked)
        self.assertFalse(j.state.answers)

    def test_bad_seed_or_double_reply(self):
        j = Local(L)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(missing=[0]))
        for i, seed in ((0, 22), (1, 18)):
            with self.assertRaises(p.Stop):
                j.append("answer", index=i, seed=seed, tokens=[1], reason="stop")

    def test_no_continuation_after_done(self):
        j = Local(L)
        runtime.execute(j, Fake())
        with self.assertRaises(p.Stop):
            runtime.execute(j, Fake())


class Budget(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name)
        f = folder / "tinker-prices-20261229.html"
        f.write_bytes(b"local tariff fixture")
        self.quote = dict(
            day="20261229",
            url=p.ledger.URL,
            sha256=p.a.sha256_file(f),
            rates={p.a.M4: p.PRICES},
        )
        for attr, value in (("ROOT", folder), ("t0", lambda: (p.g.OPENING, D(0)))):
            patch = mock.patch.object(p.ledger, attr, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.db = db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute(
            "CREATE TABLE jobs(id TEXT PRIMARY KEY,opened TEXT,forecast TEXT,held TEXT,prior_paid TEXT,prior_reserved TEXT,price_record TEXT,closed TEXT,paid TEXT)"
        )
        db.execute("CREATE TABLE t8_attempts(name TEXT,attempt INTEGER,record TEXT)")
        math = p.g.template(p.MATH)
        self.prev = dict(
            attempt=0,
            committed=now.isoformat(),
            quote_sha256=self.quote["sha256"],
            ledger=dict(
                settled_after_usd=str(p.g.OPENING),
                held_after_usd=math["reserve_usd"],
                discard=None,
                discarded_usd="0",
            ),
        )
        db.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?,?,NULL,NULL)",
            (
                p.MATH,
                now.isoformat(),
                math["forecast_usd"],
                math["reserve_usd"],
                str(p.g.OPENING),
                "0",
                json.dumps(self.quote),
            ),
        )
        db.execute(
            "INSERT INTO t8_attempts VALUES(?,?,?)", (p.MATH, 0, json.dumps(self.prev))
        )
        db.commit()
        b.schema(db, folder / "private.sqlite")
        self.layout = p.layout(R)
        self.gate = p.gate(self.layout.req, REV, PROOF)

    def open(self, cash="4.45", q=None):
        b.new_header(
            self.db,
            self.gate,
            self.layout.req,
            self.prev,
            reading(cash=cash),
            q or self.quote,
            now,
            None,
        )
        return b.Journal(self.db, self.layout, self.gate)

    def test_pair_floor_and_rollback(self):
        original = p.t6.account.totals(self.db)
        for x in ("0", "2.034217707", "2.034217708", "1.99"):
            with self.assertRaises(p.Stop):
                self.open(x)
            self.assertEqual(original, p.t6.account.totals(self.db))
            self.assertIsNone(p.t8.funds.job(self.db, p.MATH)[8])
        j = self.open("2.034217709")
        j.enable(reading(cash="2.034217709"), now)
        self.assertEqual(p.t6.account.totals(self.db), (p.START, D("1.682104596")))

    def test_changed_quote(self):
        with self.assertRaises(p.Stop):
            self.open(q=dict(self.quote, rates={p.a.M4: dict(p.PRICES, sample="0.6")}))

    def test_exact_cap(self):
        hold = D(p.request(L)["reserve_usd"])
        self.assertEqual(b.headroom(L, D("1"), p.CAP - hold), hold)
        with self.assertRaises(p.Stop):
            b.headroom(L, D("1"), p.CAP - hold + D("0.000000001"))

    def test_prior_attempt_tampered(self):
        self.prev["committed"] = "2026-12-29T00:15:00-08:00"
        with self.assertRaises(p.Stop):
            self.open()

    def test_math_not_recharged(self):
        self.open()
        with self.assertRaises(p.Stop):
            self.open()
        self.assertEqual(p.t6.account.totals(self.db), (p.START, D("1.682104596")))

    def test_missing_R(self):
        req = p.request(L)
        gate = p.gate(req, REV, PROOF)
        with self.assertRaises(p.Stop):
            b.new_header(self.db, gate, req, None, reading(L), self.quote, now, None)
        self.open()
        with self.assertRaises(p.Stop):
            b.new_header(self.db, gate, req, None, reading(L), self.quote, now, None)

    def test_reading_freshness(self):
        for delta in (-1, 901, 86400):
            with self.assertRaises(p.Stop):
                b.check_credit(reading(), R, REV, now + dt.timedelta(seconds=delta), 0)
        self.assertEqual(
            b.check_credit(reading(), R, REV, now + dt.timedelta(seconds=900), 0),
            D("4.45"),
        )
        for field, new in (
            ("run_id", L),
            ("release", p.BASE),
            ("attempt", 1),
            ("source", "estimate"),
            ("balance_usd", "NaN"),
        ):
            with self.assertRaises(p.Stop):
                b.check_credit(dict(reading(), **{field: new}), R, REV, now, 0)

    def test_time_limit(self):
        with self.assertRaises(p.Stop):
            b.new_header(
                self.db,
                self.gate,
                self.layout.req,
                self.prev,
                reading(),
                self.quote,
                p.a.DEADLINE,
                None,
            )

    def test_no_credential_no_execution(self):
        j = self.open()
        with self.assertRaises(p.Stop):
            runtime.execute(j, Fake())
        self.assertEqual(j.count, 0)

    def test_second_writer(self):
        j = self.open()
        duplicate = b.Journal(self.db, self.layout, self.gate)
        j.enable(reading(), now)
        duplicate.enable(reading(), now)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(1))
        with self.assertRaises(p.Stop):
            runtime.execute(duplicate, Fake())
        self.assertEqual(b.Journal(self.db, self.layout, self.gate).count, j.count)

    def test_tamper_evident(self):
        j = self.open()
        j.enable(reading(), now)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(3))
        self.db.execute(
            "UPDATE local.log SET data=REPLACE(data,'0.25','0.35') WHERE name=?", (R,)
        )
        with self.assertRaises(p.Stop):
            b.Journal(self.db, self.layout, self.gate)

    def test_interrupted_diagnostic(self):
        j = self.open()
        j.enable(reading(), now)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(69))
        second = b.Journal(self.db, self.layout, self.gate)
        second.enable(reading(attempt=1), now)
        with self.assertRaises(p.Stop):
            runtime.execute(second, Fake(loss=0.31))
        before = p.t6.account.totals(self.db)
        with mock.patch.object(p, "OUT", Path(self.temp.name).resolve() / "public"):
            report = main.diagnostic(self.db, R, REV, PROOF)
            self.assertTrue(report["blocked"])
            data = p.c.read(p.OUT / "interruptions" / R / report["receipt"])
            self.assertTrue(data["comparisons"][0]["stop"])
            self.assertEqual(data["comparisons"][0]["count"], 4)
            self.assertIsNone(data["scientific_outcome"])
            self.assertFalse((p.OUT / R).exists())
        self.assertEqual(p.t6.account.totals(self.db), before)

    def test_resume_credit(self):
        j = self.open()
        j.enable(reading(), now)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(65))
        fresh = b.Journal(self.db, self.layout, self.gate)
        with self.assertRaises(p.Stop):
            fresh.enable(reading(attempt=1, cash=".01"), now)
        self.assertIsNone(fresh.ceiling)
        with self.assertRaises(p.Stop):
            fresh.enable(reading(), now)
        self.assertEqual(fresh.state.last[0], 64)

    def test_credit_prevents_next_wave(self):
        j = self.open()
        j.enable(reading(), now)
        api = Fake()
        j.ceiling = D("0.001")
        with self.assertRaises(p.Stop):
            runtime.execute(j, api)
        self.assertFalse(api.updates)
        fresh = b.Journal(self.db, self.layout, self.gate)
        self.assertEqual(fresh.state.cost(), D(0))
        self.assertFalse(j.valid)

    def test_expands_and_rolls_back_hold(self):
        j = self.open()
        j.enable(reading(), now)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(1024))
        j = b.Journal(self.db, self.layout, self.gate)
        j.enable(reading(attempt=1), now)

        class Big(Fake):
            def sample(self, i):
                x = super().sample(i)
                x["tokens"] = [42] * 512
                return x

        runtime.execute(j, Big())
        self.assertTrue(j.extensions)
        self.assertEqual(p.t6.account.totals(self.db), (p.START, j.cover))
        self.assertGreaterEqual(j.cover, j.state.cost())
        check_again = b.Journal(self.db, self.layout, self.gate)
        self.assertEqual(j.extensions, check_again.extensions)
        self.assertEqual(j.state.report(), check_again.state.report())

        class Scorer:
            def score(self, i, ids):
                return {"correct": False, "answer": None}

        files, res = runtime.release(j, Scorer(), now.isoformat())
        self.assertFalse(any(p.rel.PRIVATE.search(x) for x in files.values()))
        j.seal(res)
        j.seal(res)
        self.assertEqual(p.t6.account.totals(self.db), (p.START + j.state.cost(), D(0)))
        with self.assertRaises(p.Stop):
            j.seal(dict(res, usage={"train": 1}))
        req = p.request(L)
        gate = p.gate(req, REV, PROOF)
        with self.assertRaises(p.Stop):
            b.new_header(
                self.db,
                gate,
                req,
                None,
                reading(L),
                self.quote,
                now,
                dict(res, usage={}),
            )
        b.new_header(self.db, gate, req, None, reading(L), self.quote, now, res)
        self.assertEqual(
            p.t6.account.totals(self.db),
            (p.START + j.state.cost(), D(req["reserve_usd"])),
        )


class Inference(TestCase):
    def test_decisions(self):
        def panel(low, high, net=1, cut=False):
            return dict(
                lower95_pp=low,
                upper95_pp=high,
                weighted_net_numerator=net,
                abs_delta_at_least_3pp=cut,
            )

        for lo, hi, y in [
            (-2.99, 2.99, "equivalent"),
            (-3, 1, "indeterminate"),
            (0, 3, "indeterminate"),
        ]:
            self.assertEqual(analysis.prior.decision(panel(lo, hi), 1, 1), y)
        self.assertEqual(analysis.prior.decision(panel(1, 5, 1, True), 1, 1), "clear")
        self.assertEqual(
            analysis.prior.decision(panel(1, 5, 1, True), -1, 1), "indeterminate"
        )
        ok = analysis.decisions(
            {"second": dict(panel(-1, 1), classification="equivalent")},
            {"still_memorizing": False},
        )
        self.assertEqual(ok, {"D-a": True, "D-b": True, "F-e": True})
        self.assertEqual(
            set(analysis.predictions()["unassessed"]),
            {"D-c", "D-d", "D-e", "F-a", "F-b", "F-c", "F-d"},
        )

    def test_weights(self):
        z = analysis.prior.panel([1] * 30, [0] * 30, [-1] * 30)
        self.assertEqual(
            [z[k]["delta_pp"] for k in ("first", "second", "combined")], [50, -100, -25]
        )

    def test_loss_cut(self):
        self.assertFalse(p.g.prior.memorizing(D(".125"), D(".25")))
        self.assertTrue(p.g.prior.memorizing(D(".12499"), D(".25")))

    def test_incomplete_panel(self):
        with self.assertRaises(p.Stop):
            analysis.compare(Path("unused"), {})
        with self.assertRaises(p.Stop):
            analysis.prior.panel([1], [0], [])


if __name__ == "__main__":
    import unittest

    unittest.main()
