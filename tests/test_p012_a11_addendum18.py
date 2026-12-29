"""No API client, private files, model or live accounting required for CPU tests."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from operations.p012 import a11_addendum17_v2_runtime as runtime
from operations.p012 import a11_addendum17_v2_state as st
from operations.p012 import a11_addendum18 as main
from operations.p012 import a11_addendum18_analysis as analysis
from operations.p012 import a11_addendum18_ledger as b
from operations.p012 import a11_addendum18_plan as p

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
        self.assertEqual(
            [f"a11_18_t8_4b_gsm8k_{arm}_d20261204_s17" for arm in "rl"], list(p.ORDER)
        )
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
                ("Qwen/Qwen3.5-4B", "gsm8k", 17, 20261204, k, rate),
            )
            self.assertEqual(z["dose"]["expected_updates"], steps)
            self.assertEqual(set(z["evaluations"]), {"greedy"})
            self.assertEqual(z["evaluations"]["greedy"]["concurrency"], 8)
            original = p.old.request(p.old.ORDER[p.ORDER.index(n)])
            self.assertEqual(set(z), set(original))
            self.assertEqual(
                {k for k in z if z[k] != original[k]},
                {
                    "run_id",
                    "protocol",
                    "owner_scope",
                    "original_registration",
                    "dataset_sha256",
                    "draw",
                    "forecast_tokens",
                    "forecast_usd",
                    "reserve_usd",
                },
            )
            self.assertEqual(
                {
                    k
                    for k in z["forecast_tokens"]
                    if z["forecast_tokens"][k] != original["forecast_tokens"][k]
                },
                {"train"},
            )

    def test_block_other_jobs(self):
        for n in [
            *p.old.ORDER,
            p.old.MATH,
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
            ("draw", 20261203),
            ("reserve_usd", "0"),
        ):
            with self.assertRaises(p.Stop):
                p.gate(dict(p.request(R), **{field: value}), REV, PROOF)

    def test_forecast(self):
        self.assertEqual(p.START, D("285.482324823"))
        self.assertEqual(p.forecast(), D("1.957897964"))
        self.assertEqual(p.START + p.forecast(), D("287.440222787"))
        self.assertEqual(p.CAP, D("288"))
        self.assertEqual(p.MAX_WAVE, D("0.0165624"))
        for n in p.ORDER:
            q = p.request(n)
            self.assertEqual(D(q["reserve_usd"]), D(q["forecast_usd"]) + p.MAX_WAVE)

    def test_real_layout(self):
        r, l = map(p.layout, p.ORDER)
        self.assertEqual(r.batches[:128], l.batches)
        self.assertEqual((len(r.batches), len(l.batches)), (1024, 128))
        self.assertEqual(max(x[1] for x in r.batches), 2653)
        self.assertEqual(sum(x[1] for x in r.batches), 2048064)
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

    def test_immutable_prior_draw(self):
        self.assertEqual(p.old.request(p.old.ORDER[0])["draw"], 20261203)
        self.assertEqual(p.old.layout(p.old.ORDER[1]).prompts, p.layout(L).prompts)
        self.assertEqual(p.old.ORDER_SHA, p.ORDER_SHA)
        self.assertNotEqual(p.old.WIDTH_SHA, p.WIDTH_SHA)
        self.assertEqual(
            p.data()["train_sha256"],
            "baf09b74d05cd0db68c2eca5691ae47e9ac4d19b16ca460f5bd91907bfe57e9e",
        )
        with self.assertRaises(p.Stop):
            p.layout(R, raw=(p.old.PACKET / "WIDTHS.json").read_bytes())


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
        self.prev = p.opening()
        db.execute("CREATE TABLE a17v2(name TEXT PRIMARY KEY, result TEXT)")
        db.executemany(
            "INSERT INTO a17v2 VALUES(?,?)", self.prev["prior_results"].items()
        )
        for key, cost in {
            p.old.MATH: str(p.old.INTERRUPTED),
            **self.prev["charges_usd"],
        }.items():
            db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    key,
                    now.isoformat(),
                    cost,
                    cost,
                    str(p.g.OPENING),
                    "0",
                    json.dumps(self.quote),
                    now.isoformat(),
                    cost,
                ),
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
        for x in ("0", "2.007897963", "2.007897964", "1.99"):
            with self.assertRaises(p.Stop):
                self.open(x)
            self.assertEqual(original, p.t6.account.totals(self.db))
            self.assertEqual(
                p.t8.funds.job(self.db, p.old.MATH)[8], str(p.old.INTERRUPTED)
            )
        j = self.open("2.007897965")
        j.enable(reading(cash="2.007897965"), now)
        self.assertEqual(p.t6.account.totals(self.db), (p.START, D("1.658709268")))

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
        self.assertEqual(p.t6.account.totals(self.db), (p.START, D("1.658709268")))

    def test_missing_R(self):
        req = p.request(L)
        gate = p.gate(req, REV, PROOF)
        with self.assertRaises(p.Stop):
            b.new_header(
                self.db, gate, req, self.prev, reading(L), self.quote, now, None
            )
        self.open()
        with self.assertRaises(p.Stop):
            b.new_header(
                self.db, gate, req, self.prev, reading(L), self.quote, now, None
            )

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
                self.prev,
                reading(L),
                self.quote,
                now,
                dict(res, usage={}),
            )
        b.new_header(self.db, gate, req, self.prev, reading(L), self.quote, now, res)
        self.assertEqual(
            p.t6.account.totals(self.db),
            (p.START + j.state.cost(), D(req["reserve_usd"])),
        )

    def test_third_draw_start_limit(self):
        for delta in (1, 0):
            when = p.R_START_LIMIT + dt.timedelta(microseconds=delta)
            credit = dict(reading(), as_of=when.isoformat())
            quote = dict(self.quote, day="20270103")
            args = (
                self.db,
                self.gate,
                self.layout.req,
                self.prev,
                credit,
                quote,
                when,
                None,
            )
            if delta:
                with self.assertRaises(p.Stop):
                    b.new_header(*args)
            else:
                b.new_header(*args)
                self.assertEqual(p.t6.account.totals(self.db)[1], D("1.658709268"))

    def test_old_digest_and_offsetting_charges(self):
        db = self.db
        db.execute("UPDATE a17v2 SET result='wrong'")
        with self.assertRaises(p.Stop):
            b.base_totals(db)
        db.rollback()
        for n, charge in zip(p.old.ORDER, ("1.661142195", "0.321558513"), strict=True):
            db.execute("UPDATE jobs SET paid=? WHERE id=?", (charge, n))
        self.assertEqual(p.t6.account.totals(db)[0], p.START)
        with self.assertRaises(p.Stop):
            b.base_totals(db)

    def test_exact_unrecorded_remainder_after_late_failure(self):
        j = self.open("2.30")
        j.enable(reading(cash="2.30"), now)
        with self.assertRaises(TimeoutError):
            runtime.execute(j, Fake(1023))
        fresh = b.Journal(self.db, self.layout, self.gate)
        reserve = D(p.request(L)["reserve_usd"])
        floor = fresh.cover - fresh.state.cost() + reserve
        self.assertLess(floor, fresh.cover)
        with self.assertRaises(p.Stop):
            fresh.enable(reading(cash=str(floor - D("0.000000001")), attempt=1), now)
        self.assertIsNone(fresh.ceiling)
        fresh.enable(reading(cash=str(floor), attempt=1), now)
        self.assertEqual(fresh.ceiling, fresh.cover)
        self.assertEqual(p.t6.account.totals(self.db), (p.START, fresh.cover))

    def test_credit_waves_and_original_ceiling(self):
        reserve = D(p.request(L)["reserve_usd"])
        for n in (R, L):
            keep = reserve if n == R else D(0)
            self.assertEqual(
                b.ceiling_for(n, D("2.3"), D("2.3"), p.START, D("1.6")), D("2.3") - keep
            )
            self.assertEqual(
                b.ceiling_for(n, D("9"), D("9"), p.START, D("1.6")),
                p.CAP - p.START - keep,
            )
            self.assertEqual(
                b.ceiling_for(n, D("2.3"), D(".41"), p.START, D("1.4")),
                D("1.81") - keep,
            )
            self.assertEqual(
                b.ceiling_for(n, D("2.3"), D("1.9"), p.START, D(0)), D("1.9") - keep
            )
        with self.assertRaises(p.Stop):
            b.ceiling_for(L, D("2.3"), D("0.35"), p.START, D("-.1"))

    def test_two_falling_balances_including_missing_samples(self):
        j = self.open("2.30")
        for i, api in enumerate([Fake(862), Fake(missing=[10, 13]), Fake()]):
            j = b.Journal(self.db, self.layout, self.gate)
            credit = D("2.30") - j.state.cost()
            j.enable(reading(cash=str(credit), attempt=i), now)
            if i < 2:
                with self.assertRaises(TimeoutError):
                    runtime.execute(j, api)
            else:
                self.assertLess(credit, j.cover)
                self.assertEqual(j.state.waiting, {10, 13})
                runtime.execute(j, api)
                self.assertEqual(sorted(api.submitted), [10, 13, *range(16, p.N)])
                self.assertTrue(j.state.complete)


class Inference(TestCase):
    def test_three_equal_draws(self):
        q = [1] * 20
        z = [0] * 20
        neg = [-1] * 20
        stats = analysis.panel(q, neg, z, q)
        self.assertEqual(stats["combined"]["delta_pp"], 100 / 3)
        self.assertEqual(stats["combined"]["weight_denominator"], 6)
        self.assertEqual(stats["combined"]["classification"], "indeterminate")
        self.assertEqual(stats["third"]["classification"], "indeterminate")
        self.assertEqual(
            analysis.panel(q, q, q, q)["combined"]["classification"], "clear"
        )
        self.assertEqual(
            analysis.panel(neg, neg, neg, neg)["third"]["classification"], "clear"
        )
        self.assertEqual(
            analysis.panel(q, neg, z, z)["combined"]["classification"], "equivalent"
        )
        self.assertEqual(
            analysis.panel(q, q, neg, neg)["third"]["classification"], "indeterminate"
        )

    def test_sixths_match_paired_resampling(self):
        import numpy as np

        rows = [[1, -1, 0, 0, 1], [-1, 0, 1, 1, 0], [0, -1, 1, 0, 1], [1, 0, 1, -1, 1]]
        stats = analysis.panel(*rows)
        totals = np.array([1, 1, 2, 2]) @ np.array(rows)
        rng = np.random.Generator(np.random.PCG64(20261217))
        samples = totals[rng.integers(0, 5, (10000, 5))].sum(1) * 100 / (6 * 5)
        lo, hi = np.quantile(samples, [0.025, 0.975], method="linear")
        self.assertEqual(
            stats["combined"]["draws_sha256"],
            p.c.digest(samples.astype("<f8").tobytes()),
        )
        self.assertEqual(
            [stats["combined"][k] for k in ("lower95_pp", "upper95_pp")], [lo, hi]
        )
        for label in ("first", "second"):
            self.assertEqual(stats[label], analysis.prior.panel(*rows[:3])[label])

    def test_prediction_boundaries(self):
        self.assertEqual(
            [x["confidence_pct"] for x in analysis.predictions().values()],
            [96, 93, 58, 98, 55],
        )

        def flag(lo, hi, cut):
            entry = dict(lower95_pp=lo, upper95_pp=hi, abs_delta_at_least_3pp=cut)
            entry["classification"] = analysis.prior.decision(entry, 1, 1)
            return analysis.decisions(
                dict(third=entry, combined=entry), dict(still_memorizing=False)
            )

        self.assertEqual(
            list(flag(0, 3, True).values()), [True, False, False, False, False]
        )
        self.assertEqual(list(flag(0.01, 2.99, False).values()), [True] * 5)
        self.assertFalse(flag(-3, 2, False)["G-d"])
        self.assertFalse(p.g.prior.memorizing(D(".125"), D(".25")))
        self.assertTrue(p.g.prior.memorizing(D(".12499"), D(".25")))
        self.assertTrue(
            analysis.interval([1] * 3 + [0] * 97, 1)["abs_delta_at_least_3pp"]
        )

    def test_invalid_panel(self):
        for row in ([], [0, 0, 1], [True], [2]):
            with self.assertRaises(p.Stop):
                analysis.panel([0], [0], [0], row)
        with self.assertRaises(p.Stop):
            analysis.compare(Path("."), {R: {}})
