"""CPU tests for the second draw. No paid client, live ledger, or test text required."""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal as D
from unittest import TestCase, mock

from operations.p012 import a11_addendum17 as p
from operations.p012.a11_addendum15 import Stop
from operations.p012.a11_addendum17 import a, c, g, ledger, r, t8
from operations.p012.a11_addendum17 import analysis as h


class Registration(TestCase):
    def test_frozen_order(self):
        self.assertEqual(
            g.ORDER, tuple(g.name(t, k) for k in ("R", "L") for t in ("math", "gsm8k"))
        )
        self.assertEqual(g.N, {"math": 2500, "gsm8k": 1319})
        self.assertEqual(g.RATE, {"R": 4.905e-6, "L": 1.635e-4})
        self.assertEqual(len(g.plan()), 4)
        for n in g.ORDER:
            req = g.template(n)
            k = req["cell"]
            self.assertEqual(
                (req["seed"], req["draw"], req["model"]), (17, 20261203, a.M4)
            )
            self.assertEqual(
                req["dataset_sha256"], g.data()[req["task"]]["train_sha256"]
            )
            self.assertEqual(req["dose"]["expected_updates"], 1024 if k == "R" else 128)
            self.assertEqual(req["allowed_rates"], [g.RATE[k]])
            self.assertEqual(set(req["evaluations"]), {"greedy"})
            self.assertEqual(req["evaluations"]["greedy"]["seed"], 17)
        for n in (g.LONG, g.name("math", "P"), r.name(3, "math", "R")):
            with self.assertRaises(Stop):
                g.job(n)

    def test_draw_hash_rate_and_dose_cannot_change(self):
        for field, other in [
            ("draw", 20261204),
            ("dataset_sha256", "0" * 64),
            ("learning_rate", 1.635e-5),
            ("dose", a.grid_dose("L")),
            ("seed", 29),
            ("allowed_rates", [1.635e-5, 4.905e-6]),
            ("reserve_usd", "0.01"),
            ("stage", 3),
        ]:
            req = g.template(g.ORDER[0])
            req[field] = other
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(Stop, "request changed"),
            ):
                g.binding(req)
        with (
            mock.patch.object(g, "DRAW", 20261204),
            self.assertRaises((Stop, KeyError)),
        ):
            g.data()
        with mock.patch.dict(g.TRAIN, math="0" * 64), self.assertRaises(Stop):
            g.data()

    def test_even_positions_full_file_and_validation_blocked(self):
        rows = [(str(i) + ("\r\n" if i % 3 else "\n")).encode() for i in range(1, 5001)]
        all_bytes, odd, even = map(b"".join, (rows, rows[::2], rows[1::2]))
        with (
            mock.patch.object(g, "FULL_MATH", c.digest(all_bytes)),
            mock.patch.dict(g.TEST, math=c.digest(odd)),
        ):
            self.assertEqual(g.math_odd(all_bytes), odd)
            for bad in [
                all_bytes + b"\n",
                even,
                odd,
                all_bytes.replace(b"\r\n", b"\n"),
            ]:
                with self.assertRaises(Stop):
                    g.math_odd(bad)
            with mock.patch.dict(g.TEST, math=c.digest(even)), self.assertRaises(Stop):
                g.math_odd(all_bytes)
        for other in (g.FULL_MATH, c.digest(even), g.TEST["gsm8k"]):
            req = g.template(g.ORDER[0])
            req["evaluations"]["greedy"]["input_sha256"] = other
            with self.assertRaises(Stop):
                g.binding(req)
        req = g.template(g.ORDER[0])
        req["evaluations"]["holdout500"] = {}
        with self.assertRaises(Stop):
            g.binding(req)

    def test_forecast_from_selected_s29_and_measured_training(self):
        self.assertEqual(g.INPUTS, {"math": 220382, "gsm8k": 129988})
        for n in g.ORDER:
            x = g.template(n)
            t, k = x["task"], x["cell"]
            tokens = x["forecast_tokens"]
            prior = c.read(g.reference(t, k, 29) / "RESULT.json")["evaluations"][
                "greedy"
            ]
            self.assertEqual(tokens["train"], g.INPUTS[t] * x["dose"]["epochs"])
            for key in ("prefill", "sample"):
                self.assertEqual(
                    tokens[key], (prior[key] + 1) // 2 if t == "math" else prior[key]
                )
            self.assertEqual(D(x["reserve_usd"]), D("1.5") * a.cost(tokens, r.PRICES))
        z = g.forecast()
        self.assertEqual(D(z["increment_usd"]), D("6.373808720"))
        self.assertEqual(D(z["cumulative_usd"]), D("287.686927767"))
        self.assertEqual(D(z["peak_usd"]), D("287.898384639"))
        self.assertTrue(all(D(x["headroom_usd"]) > 0 for x in z["cells"]))

    def test_review_required(self):
        with (
            mock.patch.object(c, "git", return_value=b""),
            self.assertRaisesRegex(Stop, "Awaiting"),
        ):
            g.review(g.T8)
        path = "audit/claude/20261229a/" + g.VERDICT
        record = {"revision": "e" * 40, "audit_file": path, "sha256": "1" * 64}
        verdict = {
            "target_commit": g.T8,
            "verdict": "accepted",
            "packet": g.PACKET.name,
        }
        proof = {
            "revision": record["revision"],
            "path": path,
            "sha256": record["sha256"],
        }
        for changed in (
            {},
            {"conditions": ["pending"]},
            {"blocking": True},
            {"verdict": "deferred"},
            {"target_commit": g.BASE},
            {"packet": "prior"},
        ):
            with (
                mock.patch.object(c, "source", return_value=proof.copy()),
                mock.patch.object(
                    c, "git", return_value=json.dumps(verdict | changed).encode()
                ),
            ):
                if changed:
                    with self.subTest(changed=changed), self.assertRaises(Stop):
                        g.review(g.T8, record)
                else:
                    self.assertEqual(g.review(g.T8, record), record)
        with self.assertRaises(Stop):
            g.review(
                g.T8,
                dict(
                    record, audit_file="audit/claude/20261227d/VERDICT_ADDENDUM15.json"
                ),
            )

    def test_registration_unwinds(self):
        previous = (
            t8.grid,
            r.N,
            r.OUT,
            t8.rec.review,
            r.job,
            t8.funds.grid,
            t8.sequence,
        )
        with self.assertRaises(TimeoutError), p.registered():
            self.assertIs(t8.grid, g)
            self.assertIs(t8.funds.grid, g)
            self.assertIs(r.job, g.job)
            self.assertIs(t8.sequence, p.serial)
            self.assertEqual(r.N["math"], 2500)
            raise TimeoutError
        self.assertEqual(
            previous,
            (t8.grid, r.N, r.OUT, t8.rec.review, r.job, t8.funds.grid, t8.sequence),
        )


class Admission(TestCase):
    def setUp(self):
        self.enterContext(p.registered())
        self.enterContext(mock.patch.object(ledger, "t0", return_value=(D(0), D(0))))
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute(
            "CREATE TABLE jobs(id TEXT PRIMARY KEY,opened,forecast,held,prior_paid,prior_reserved,price_record,closed,paid)"
        )
        self.db.execute(
            "INSERT INTO jobs(id,paid,held,closed) VALUES('history',?,'0','yes')",
            (str(g.OPENING),),
        )
        self.db.commit()
        self.n = g.ORDER[0]
        self.req = g.template(self.n)
        self.hold = D(self.req["reserve_usd"])

    def transaction(self, i=0, action="new", waste=D(0)):
        return t8.funds.transition(
            self.db,
            self.req,
            i,
            self.n if i else None,
            action,
            waste,
            "{}",
            "clock",
            g.CAP,
            ledger.totals,
        )

    def test_no_hold_above_cap(self):
        for n in g.ORDER:
            req = g.template(n)
            paid = g.CAP - D(req["reserve_usd"])
            self.assertEqual(t8.funds.context(req, paid, 0)["decision"], "admit")
            self.assertEqual(
                t8.funds.context(req, paid + D("0.000000001"), 0)["decision"], "wait"
            )
            self.assertEqual(
                t8.funds.context(req, paid, D("0.000000001"))["decision"], "wait"
            )
        self.db.execute(
            "UPDATE jobs SET paid=?", (str(g.CAP - self.hold + D("0.000000001")),)
        )
        with self.assertRaisesRegex(Stop, "capacity"):
            self.transaction()
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 1)

    def test_over_budget_retrain_preserves_original_hold(self):
        self.transaction()
        self.db.commit()
        waste = g.CAP - g.OPENING - self.hold + D("0.000000001")
        with self.assertRaisesRegex(Stop, "capacity"), self.db:
            self.transaction(1, "retrain", waste)
        self.assertEqual(ledger.totals(self.db), (g.OPENING, self.hold))
        self.assertIsNone(t8.funds.job(self.db, self.n)[8])

    def test_interrupted_panel_keeps_one_fit(self):
        self.transaction()
        self.db.commit()
        result = self.transaction(1, "resample", D("0.02"))
        self.assertEqual(result["job"], self.n)
        self.assertEqual(
            p.outstanding(self.db, self.n), (g.OPENING + D("0.02"), self.hold)
        )
        self.assertEqual(t8.funds.job(self.db, self.n + "_interruption_1")[8], "0.02")
        with self.assertRaises(Stop):
            self.transaction(2, "resample", D("1.69"))

    def test_single_matching_active_hold_only(self):
        self.assertEqual(p.outstanding(self.db, self.n), (g.OPENING, 0))
        self.transaction()
        self.assertEqual(p.outstanding(self.db, self.n), (g.OPENING, self.hold))
        with self.assertRaises(Stop):
            p.outstanding(self.db, g.ORDER[1])
        self.db.execute("UPDATE jobs SET held='0.1' WHERE id=?", (self.n,))
        with self.assertRaises(Stop):
            p.outstanding(self.db, self.n)
        self.db.execute("UPDATE jobs SET id=? WHERE id=?", (g.ORDER[1], self.n))
        with self.assertRaises(Stop):
            p.outstanding(self.db, self.n)

    def test_predecessors_must_be_public_in_order(self):
        for i in (1, 2, 3):
            req = g.template(g.ORDER[i])
            for missing in g.ORDER[:i]:

                def prior(k, *_, missing=missing):
                    return (
                        None
                        if k == missing
                        else {"accounting": {"ledger_key": k, "upper_usd": "1"}}
                    )

                with (
                    mock.patch.object(t8, "public", side_effect=prior),
                    mock.patch.object(
                        c,
                        "read",
                        side_effect=lambda path, read=c.read: (
                            {"attempts": []}
                            if path.name == "RECOVERY.json"
                            else read(path)
                        ),
                    ),
                    self.assertRaisesRegex(Stop, "Incomplete prior"),
                ):
                    p.predecessors(req, g.BASE, {})
            with (
                mock.patch.object(c, "read", side_effect=Stop("Missing R")),
                self.assertRaisesRegex(Stop, "Missing R"),
            ):
                p.serial(self.db, g.ORDER[i], g.T8, {}, {})

    def test_unsettled_r_and_bad_receipt_rejected(self):
        self.transaction()
        with self.assertRaisesRegex(Stop, "Missing settled"):
            t8.v1.ledger_check(self.db, {self.n: D(1)})
        self.db.execute("UPDATE jobs SET paid='1',closed='yes' WHERE id=?", (self.n,))
        with self.assertRaisesRegex(Stop, "Missing settled"):
            t8.v1.ledger_check(self.db, {self.n: D(2)})

    def test_cutoff_and_recovery_limits(self):
        self.assertEqual(a.DEADLINE.isoformat(), "2027-01-04T00:00:00-08:00")
        with (
            mock.patch.object(ledger, "price_record", return_value={}),
            mock.patch.object(ledger, "now", return_value=a.DEADLINE),
            self.assertRaisesRegex(Stop, "deadline"),
        ):
            t8.funds.bind(self.db, self.req, 0, None, "new", D(0), {})
        t8.rec.quiet(0, 1200 * 10**9)
        t8.rec.validate_number(2)
        with self.assertRaises(Stop):
            t8.rec.quiet(1, 1200 * 10**9)
        with self.assertRaises(Stop):
            t8.rec.validate_number(3)


class Analysis(TestCase):
    def test_synthetic_equivalence_clear_and_indeterminate(self):
        a0 = [0] * 100
        pos = [1] * 100
        neg = [-1] * 100
        for old, new, expected in (
            (a0, a0, "equivalent"),
            (pos, pos, "clear"),
            (neg, neg, "clear"),
            (neg, pos, "indeterminate"),
            (a0, pos, "indeterminate"),
            (pos, [1, -1] * 50, "indeterminate"),
        ):
            self.assertEqual(
                h.panel(old, old, new)["second"]["classification"], expected
            )
        self.assertEqual(
            h.panel(neg, neg, pos)["combined"]["classification"], "equivalent"
        )
        with self.assertRaises(Stop):
            h.panel(pos, neg[1:], neg)

    def test_equal_draw_weight_not_equal_seed_weight(self):
        q = h.panel([1] * 20, [0] * 20, [-1] * 20)
        self.assertEqual(
            [q[k]["delta_pp"] for k in ("first", "second", "combined")], [50, -100, -25]
        )
        self.assertEqual(q["combined"]["classification"], "indeterminate")

    def test_pcg64_same_exact_draws_as_t8(self):
        left = {
            17: {i: int(i % 5 == 0) for i in range(31)},
            29: {i: int(i % 3 == 0) for i in range(31)},
        }
        right = {s: {i: i % 2 for i in range(31)} for s in left}
        for seeds, label in [([17], "second"), ([17, 29], "first")]:
            prior = c.paired({s: left[s] for s in seeds}, {s: right[s] for s in seeds})
            v, w = ([left[s][i] - right[s][i] for i in range(31)] for s in left)
            result = h.panel(v, w, v)[label]
            for key in ("delta_pp", "lower95_pp", "upper95_pp", "draws_sha256"):
                self.assertEqual(result[key], prior[key])

    def test_exact_boundary_and_direction(self):
        for sign in (-1, 1):
            z = h.interval([sign] * 3 + [0] * 97, 1)
            self.assertTrue(z["abs_delta_at_least_3pp"])
            self.assertNotEqual(h.decision(z, 1, 1), "equivalent")
            self.assertIn("exception" if sign == 1 else "gain", h.interpretation(z))
        for lo, hi in ((-3, 1), (-1, 3), (0, 6), (-6, 0)):
            self.assertEqual(
                h.decision(
                    {
                        "lower95_pp": lo,
                        "upper95_pp": hi,
                        "abs_delta_at_least_3pp": lo == 0 or hi == 0,
                    },
                    2,
                    3,
                ),
                "indeterminate",
            )
        self.assertEqual(
            h.decision(
                {"lower95_pp": 1, "upper95_pp": 5, "abs_delta_at_least_3pp": True}, 2, 3
            ),
            "clear",
        )

    def test_loss_weighted_by_tokens_and_exact_half(self):
        rows = [{"step": i + 1, "target_tokens": 1, "loss": 1} for i in range(1024)]
        for v in rows[960:]:
            v["loss"] = 0.5
        self.assertEqual(h.loss_trace(rows)["ratio_exact"], "1/2")
        self.assertFalse(h.loss_trace(rows)["still_memorizing"])
        rows[960].update(target_tokens=64, loss=0)
        rows[961]["loss"] = 1
        self.assertTrue(h.loss_trace(rows)["still_memorizing"])
        with self.assertRaises(Stop):
            h.loss_trace(rows[:-1])

    def test_frozen_flags(self):
        q = h.panel([0] * 100, [0] * 100, [0] * 100)
        m = h.panel([1] * 100, [1] * 100, [1] * 3 + [0] * 97)
        q["loss"] = {"still_memorizing": False}
        m["loss"] = {"still_memorizing": True}
        self.assertEqual(
            [x["confidence_pct"] for x in h.predictions().values()],
            [95, 94, 94, 65, 88],
        )
        self.assertTrue(all(h.flags({"math": q, "gsm8k": q}).values()))
        result = h.flags({"math": m, "gsm8k": q})
        self.assertEqual(
            result,
            {"D-a": False, "D-b": True, "D-c": False, "D-d": False, "D-e": False},
        )
        with self.assertRaises(Stop):
            h.calculate(g.T8, {})
