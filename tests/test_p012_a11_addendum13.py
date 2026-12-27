"""CPU checks only. No live journal, admission or model invocation."""

import sqlite3
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from operations.p012 import a11_addendum13 as a
from operations.p012 import a11_addendum13_analysis as analysis
from operations.p012 import a11_addendum13_common as c
from operations.p012.a11_addendum11_pilot_data import Stop, fingerprint


class TestT6P(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.roster, cls.cards = a.rt.public.manifests()
        cls.old = a.PLAN.old.inventory(cls.raw)
        cls.jobs = {
            n: a.lower(cls.old[n.replace("t6_", "t3_")], s) for n, s in zip(a.NAMES, c.SEEDS, strict=True)
        }

    def test_only_two(self):
        self.assertEqual(a.NAMES, ("t6_concise_p_s17", "t6_concise_p_s29"))
        for k in ("t7_thinking_r_s17", "t6_concise_r_s17", "t3_concise_p_s17", "t6_concise_p_s42"):
            with self.assertRaises(Stop):
                a.key(k)

    def test_same_inputs(self):
        for q in self.jobs.values():
            parent = self.old[q["matches"]]
            self.assertEqual(q["source_request_sha256"], fingerprint(parent))
            self.assertEqual(parent, a.rt.public.read(a.rt.destination(q["matches"]) / "REQUEST.json"))
            self.assertEqual(q["sampling"], parent["sampling"])
            self.assertEqual(q["evaluation_sha256"], parent["evaluation_sha256"])
            t = deepcopy(q["training"])
            self.assertEqual(t["optimizer"]["lr"], 1.575e-4)
            t["optimizer"]["lr"] = 4.725e-4
            self.assertEqual(t, parent["training"])
            self.assertEqual(q["training"]["order_sha256"], fingerprint(a.rt.runner.fit.order(q["spec"])))
            self.assertEqual(q["training"]["sequence_tokens"], 3416686)
            self.assertEqual(q["questions"], 1000)

    def test_shape_and_source_guards(self):
        with self.assertRaises(Stop):
            a.lower(self.old["t3_concise_p_s17"], 29)
        with self.assertRaises(Stop):
            a.lower(self.old["t3_concise_l_s17"], 17)
        r = deepcopy(self.jobs[a.NAMES[0]])
        r["training"]["optimizer"]["lr"] = 4.725e-4
        with self.assertRaises(Stop):
            a.bounds(r)
        with self.assertRaises(Stop):
            with a.registered(r, self.jobs):
                self.fail()

    def test_review_target(self):
        c.check_verdict(dict(target_commit=a.PARENT, verdict="accepted", conditions=[]), a.PARENT)
        for bad in (dict(target_commit="f" * 40), dict(verdict="pending"), dict(conditions=["open"])):
            with self.assertRaises(Stop):
                c.check_verdict(dict(dict(target_commit=a.PARENT, verdict="accepted"), **bad), a.PARENT)

    def test_registry_restore(self):
        with self.assertRaisesRegex(RuntimeError, "probe"):
            with a.registered(self.jobs[a.NAMES[0]], self.jobs):
                self.assertEqual(a.rt.prior_runtime.plan.T6_FIXED, a.NAMES)
                self.assertEqual(a.account.plan.TAIL, a.NAMES)
                raise RuntimeError("probe")
        self.assertIs(a.account.plan, a.PLAN)
        self.assertIs(a.rt.prior_runtime.plan, a.PLAN.old)

    def test_verified_low_rate_trace(self):
        for q in self.jobs.values():
            path = a.rt.destination(q["matches"])
            trace = deepcopy(a.rt.public.rows(path / "TRAINING.jsonl"))
            data = self.roster["concise_4096"]
            with self.assertRaises(Stop):
                a.rt.checked_training(q, trace, data)
            for i, row in enumerate(trace):
                row["lr"] = a.rt.d.old.cosine_lr(a.RATE, i, 1024)
            self.assertEqual(a.rt.checked_training(q, trace, data), D("2.5625145"))
            trace[-1]["training_input_tokens"] += 1
            with self.assertRaises(Stop):
                a.rt.checked_training(q, trace, data)

    def test_measurement_and_final_exclusion(self):
        q = self.jobs[a.NAMES[0]]
        key, fc, h = a.bounds(q)
        self.assertEqual((fc, h), (D("10.7720372"), D("5.5625145")))
        check = a.reviewed.decision
        self.assertEqual(check(a.CAP - h, 0, h, a.CAP), "admit")
        self.assertEqual(check(a.CAP - h, D(".1"), h, a.CAP), "wait")
        self.assertEqual(check(a.CAP - h + D(".01"), 0, h, a.CAP), "excluded")
        item = dict(
            id=q["id"],
            request_sha256=fingerprint(q),
            settled_usd="275",
            outstanding_usd="0",
            reserve_usd=str(h),
            limit_usd="280",
            reason="not executed (budget)",
        )
        a.decline(q["id"], q, item)
        with self.assertRaises(Stop):
            a.decline(q["id"], q, dict(item, settled_usd="274", outstanding_usd="1"))

    def test_wave_top_up_and_cap(self):
        q = self.jobs[a.NAMES[0]]
        key, fc, h = a.bounds(q)
        with TemporaryDirectory() as folder, a.registered(q, self.jobs):
            p = Path(folder) / "money.sqlite"

            def connect():
                return sqlite3.connect(p)

            with connect() as db:
                db.execute("create table jobs(id text primary key,held text,paid text)")
                db.execute("insert into jobs values(?,?,NULL)", (key, str(h)))
                a.account.schema(db)
                db.execute("insert into note2_admissions values(?,?,?)", (key, "280", fingerprint(q)))
            with (
                patch.object(a.account.ledger, "connect", connect),
                patch.object(a.account.ledger, "totals", return_value=(D(273), h)),
            ):
                a.account.additional_cover(q, a.CAP, D("5"), D(".4"), "a" * 64)
                a.account.additional_cover(q, a.CAP, D("5"), D("1"), "b" * 64)
                with self.assertRaises(Stop):
                    a.account.additional_cover(q, a.CAP, D("6"), D("1.01"), "c" * 64)
            with connect() as db:
                self.assertEqual(a.account.extras(db), {key: D("6") - h})
                self.assertEqual(db.execute("select count(*) from note2_waves").fetchone()[0], 1)
                db.execute("update jobs set paid='5.6'")
                self.assertEqual(a.account.extras(db), {})

    def test_pair_and_threshold(self):
        def hits(i):
            return {str(j): int(j < i) for j in range(1000)}

        first = {17: hits(530), 29: hits(530)}
        base = {17: hits(500), 29: hits(500)}
        z = c.paired(first, base)
        self.assertEqual(z["delta_pp"], 3)
        self.assertTrue(analysis.decision(z))
        self.assertEqual(z["classification"], "clear")
        self.assertFalse(analysis.decision(dict(z, net_correct=59)))
        one = c.paired({17: first[17]}, {17: base[17]})
        self.assertIsNone(analysis.decision(one))
        self.assertIsNone(one["classification"])
        with self.assertRaises(Stop):
            c.paired(first, {17: {}, 29: base[29]})
        with self.assertRaises(Stop):
            c.paired(first, {29: base[29]})

    def test_historical_labels(self):
        rows = {}
        for n in a.OLD:
            x = a.rt.public.rows(a.rt.destination(n) / "OBSERVATIONS.jsonl")
            rows[n] = analysis.project(x, self.cards)
        z = analysis.compare(rows, "t3")["contrasts"]["P_minus_R"]["correct"]
        self.assertAlmostEqual(z["delta_pp"], 4.2)
        self.assertAlmostEqual(z["lower95_pp"], 2.0)
        self.assertAlmostEqual(z["upper95_pp"], 6.35)
        with self.assertRaises(Stop):
            analysis.project(x[::-1], self.cards)

    def test_no_silent_submission(self):
        req = self.jobs[a.NAMES[0]]
        with (
            patch.object(a, "gate", side_effect=Stop("no verdict")),
            patch.object(a.rt.backend, "journal") as opened,
        ):
            with self.assertRaises(Stop):
                a.execute_fit({}, req, self.jobs, "f" * 40, live=True, g={})
            opened.assert_not_called()
