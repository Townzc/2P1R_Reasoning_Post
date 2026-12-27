"""CPU-only tests. No model connections and no persistent ledger writes."""

from __future__ import annotations

from decimal import Decimal as D
from unittest import TestCase, mock

from operations.p012.a11_addendum16_registry import r

from operations.p012 import a11_addendum16_analysis as h
from operations.p012 import a11_addendum16_registry as x
from operations.p012.a11_addendum15 import Stop


def row(lr, n):
    return dict(rate=lr, correct=n)


class Registration(TestCase):
    def test_order_and_immutable_cells(self):
        plan = x.plan()
        self.assertEqual(len(plan), 15)
        self.assertEqual(list(plan)[:4], list(x.FIRST))
        self.assertEqual(list(plan)[-7:], list(x.CONFIRM) + ([x.LONG]))
        self.assertEqual(
            set(plan) - set(r.plan()), {x.extra(t, v) for t in r.TASKS for v in x.EXTRA}
        )
        for n, j in r.plan().items():
            self.assertEqual(plan[n], j)
            if j["stage"] != 3 or j["cell"] != "R":
                self.assertEqual(x.template(n), r.template(j))
        self.assertEqual(sum(len(x.template(n)["allowed_rates"]) for n in plan), 35)

    def test_training_and_evaluations(self):
        for t in r.TASKS:
            parent = r.template(r.job(r.name(1, t, "R")))
            for rate in x.EXTRA:
                actual = x.template(x.extra(t, rate))
                self.assertEqual(
                    actual,
                    dict(
                        parent,
                        run_id=x.extra(t, rate),
                        stage=4,
                        learning_rate=rate,
                        allowed_rates=[rate],
                        protocol=x.PROPOSAL,
                    ),
                )
                self.assertEqual(actual["dose"]["expected_updates"], 1024)
                self.assertEqual(
                    list(sorted(actual["evaluations"])), ["greedy", "holdout500"]
                )
                self.assertEqual(actual["seed"], 17)
        for n in x.CONFIRM:
            q = x.template(n)
            self.assertEqual(q["seed"], 29)
            self.assertEqual(list(q["evaluations"]), ["greedy"])
            self.assertEqual(q["evaluations"]["greedy"]["seed"], 29)
            self.assertEqual(
                len(q["allowed_rates"]), {"L": 3, "P": 4, "R": 6}[q["cell"]]
            )

    def test_no_side_entry(self):
        for bad in ("../bad", "a11_16_t8_4b_math_p_lr4905em9_s17", "T7"):
            with self.assertRaises(Stop):
                x.job(bad)
        n = x.extra("math", x.MID)
        for field, val in [
            ("seed", 29),
            ("cell", "P"),
            ("learning_rate", x.FLOOR),
            ("rank", 16),
            ("allowed_rates", list(x.EXTRA)),
            ("forecast_usd", "0.0001"),
        ]:
            with self.assertRaises(Stop):
                x.binding(dict(x.template(n), **{field: val}))

    def test_strict_threshold(self):
        for task in r.TASKS:
            self.assertEqual(
                x.expand(task, r.LOW, D(".19999999999999"), D(".4")), x.MID
            )
            self.assertEqual(x.expand(task, x.MID, D(".1999"), D(".4")), x.FLOOR)
            self.assertIsNone(x.expand(task, x.MID, D(".2"), D(".4")))
            self.assertIsNone(x.expand(task, x.FLOOR, D(0), D(".4")))
        self.assertIsNone(x.expand("math", r.LOW, D(".2"), D(".4")))
        self.assertIsNone(x.expand("math", r.LOW, D(".3"), D(".4")))
        self.assertEqual(x.expand("gsm8k", r.LOW, D(".2"), D(".4")), x.MID)

    def test_no_inexact_losses(self):
        for bad in (0.0, False, D("-0.01"), D("NaN"), D("Infinity")):
            with self.assertRaises(Stop):
                x.expand("math", x.MID, bad, D(".2"))
            with self.assertRaises(Stop):
                x.expand("math", x.MID, D(".2"), bad)

    def test_relative_criterion_disagrees_with_constant_cut(self):
        self.assertTrue(x.memorizing(D(".19"), D(".41")))
        self.assertFalse(x.memorizing(D(".08"), D(".14")))
        self.assertFalse(x.memorizing(D(0), D(0)))
        self.assertFalse(x.memorizing(D(".25"), D(".5")))
        self.assertTrue(
            x.memorizing(D(".2499999999999999999999999999999999999"), D(".5"))
        )
        self.assertEqual(h.predictions()["X-a"]["confidence_pct"], 50)

    def test_token_weighted_passes_and_order(self):
        rows = [dict(step=i + 1, target_tokens=1, loss=100) for i in range(1024)]
        for v in rows[64:128] + rows[960:1024]:
            v["loss"] = 0
        rows[64].update(target_tokens=63, loss=0.4)
        rows[-1].update(target_tokens=189, loss=0)
        rows[-2].update(target_tokens=251, loss=0.2)
        (second, n2), (last, n16) = x.pass_losses(rows)
        self.assertEqual((n2, n16), (126, 502))
        self.assertEqual(second, D(".2"))
        self.assertEqual(last, D(".1"))
        self.assertEqual(h.base.loss(rows), last)
        self.assertIsNone(x.expand("math", r.LOW, last, second))
        rows[-2]["target_tokens"] = 250
        (second, _), (last, _) = x.pass_losses(rows)
        self.assertEqual(x.expand("math", r.LOW, last, second), x.MID)
        rows[23]["step"] = 0
        with self.assertRaises(Stop):
            x.pass_losses(rows)

    def test_sdk_integer_count_encoded_as_float(self):
        rows = [dict(step=i + 1, target_tokens=882.0, loss=0.125) for i in range(1024)]
        (second, n2), (last, n16) = x.pass_losses(rows)
        self.assertEqual(second, last)
        self.assertEqual((n2, n16), (64 * 882, 64 * 882))
        self.assertFalse(x.memorizing(last, second))

    def test_corrupt_trace(self):
        rows = [dict(step=i + 1, target_tokens=1, loss=0.27) for i in range(1024)]
        with self.assertRaises(Stop):
            x.pass_losses(rows[:-1])
        for idx in (64, 127, 960, 1023):
            for field, bad in [
                ("target_tokens", 0),
                ("target_tokens", True),
                ("target_tokens", 2.25),
                ("target_tokens", float("inf")),
                ("loss", float("nan")),
                ("loss", -1),
            ]:
                broken = rows.copy()
                broken[idx] = dict(rows[idx], **{field: bad})
                with self.assertRaises(Stop):
                    x.pass_losses(broken)

    def test_every_path(self):
        for task in r.TASKS:
            for first, second in [(D(".1"), D(0)), (D(0), D(".1")), (D(0), D(0))]:
                losses = {r.LOW: first, x.MID: second, x.FLOOR: D(0)}

                def stub(t, rate, rev):
                    self.assertEqual((t, rev), (task, "cpu"))
                    return dict(
                        rate=rate, next_rate=x.expand(t, rate, losses[rate], D(".2"))
                    )

                with mock.patch.object(x, "training", stub):
                    expected = [r.LOW]
                    if task == "gsm8k" or first < D(".1"):
                        expected.append(x.MID)
                        if second < D(".1"):
                            expected.append(x.FLOOR)
                    self.assertEqual(
                        [z["rate"] for z in x.chain(task, "cpu")], expected
                    )
                    for rate in x.EXTRA:
                        if rate not in expected:
                            with self.assertRaises(Stop):
                                x.chain(task, "cpu", rate)
                        else:
                            self.assertEqual(
                                x.chain(task, "cpu", rate)[-1]["next_rate"], rate
                            )

    def test_holdout_exact_ties(self):
        for k in r.ARMS:
            rows = [row(lr, 300) for lr in r.candidates(k)]
            self.assertEqual(x.choose(k, rows, []), min(r.candidates(k)))
            if k == "R":
                extended = rows + [row(x.MID, 300), row(x.FLOOR, 300)]
                self.assertEqual(x.choose(k, extended, x.EXTRA), x.FLOOR)
                extended[0]["correct"] = 301
                self.assertEqual(x.choose(k, extended, x.EXTRA), extended[0]["rate"])
            else:
                with self.assertRaises(Stop):
                    x.choose(k, rows + [row(x.MID, 500)], [x.MID])
        for extra in ([x.FLOOR], [r.LOW], [x.FLOOR, x.MID]):
            with self.assertRaises(Stop):
                x.choose("R", [], extra)

    def test_missing_duplicate_and_boolean(self):
        rows = [row(lr, 133) for lr in r.candidates("R")]
        for broken in (
            rows[:-1],
            rows + [rows[0]],
            rows + [row(x.MID, 500)],
            rows[1:] + [row(rows[0]["rate"], True)],
        ):
            with self.assertRaises(Stop):
                x.choose("R", broken, [])


def measure(n):
    return dict(net_correct=n, observations=1000)


def good():
    return {
        task: dict(
            first_still_memorizing=False,
            gain=measure(40),
            winner_in_extension=True,
            lowest_R_minus_L=measure(-19),
            P_minus_R=measure(-31),
            L_minus_R=measure(19),
        )
        for task in r.TASKS
    }


class Decisions(TestCase):
    def test_all_seven(self):
        self.assertEqual(h.flags(good()), dict.fromkeys(h.predictions(), True))
        self.assertEqual(len(h.predictions()), 7)

    def test_boundaries_are_not_rounded(self):
        for label, t, key, bad in [
            ("a", "math", "first_still_memorizing", True),
            ("b", "gsm8k", "gain", measure(39)),
            ("c", "math", "gain", measure(-41)),
            ("d", "math", "lowest_R_minus_L", measure(-20)),
            ("e", "gsm8k", "winner_in_extension", False),
            ("f", "math", "P_minus_R", measure(30)),
            ("g", "gsm8k", "L_minus_R", measure(20)),
        ]:
            v = good()
            v[t][key] = bad
            self.assertFalse(h.flags(v)["X-" + label])
            self.assertEqual(sum(h.flags(v).values()), 6)

    def test_no_math_extension(self):
        v = good()
        v["math"]["gain"] = None
        result = h.flags(v)
        self.assertIsNone(result.pop("X-c"))
        self.assertTrue(all(result.values()))

    def test_missing_seed(self):
        v = good()
        v["gsm8k"]["P_minus_R"] = None
        self.assertIsNone(h.flags(v)["X-f"])
        self.assertIsNone(h.scope(v, h.flags(v))["include_4b_in_main_short_claim"])

    def test_scope(self):
        t = good()
        t["math"]["P_minus_R"] = measure(31)
        self.assertEqual(h.scope(t, h.flags(t))["exception_tasks"], ["math"])
        t["gsm8k"]["P_minus_R"] = measure(30)
        self.assertIn("remaining advantage", h.scope(t, h.flags(t))["criterion"])
        for k in t:
            t[k]["gain"] = measure(39)
        self.assertTrue(h.scope(t, h.flags(t))["both_rebound_thresholds_missed"])


class Funding(TestCase):
    def setUp(self):
        import sqlite3

        from operations.p012 import a11_addendum16 as runner

        self.app = runner
        self.cost = runner.funds
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute(
            "CREATE TABLE jobs(id TEXT PRIMARY KEY,opened TEXT,forecast TEXT,held TEXT,"
            "prior_paid TEXT,prior_reserved TEXT,price_record TEXT,closed TEXT,paid TEXT)"
        )
        self.already = D("273")
        self.one = x.template(x.extra("math", x.MID))
        self.two = x.template(x.extra("gsm8k", x.MID))
        self.short = x.template(x.CONFIRM[1])

    def totals(self, db):
        paid = self.already
        held = D(0)
        for amount, hold in db.execute("SELECT paid,held FROM jobs"):
            if amount is None:
                held += D(hold)
            else:
                paid += D(amount)
        return paid, held

    def apply(self, req, attempt=0, old=None, action="new", waste="0"):
        return self.cost.transition(
            self.db,
            req,
            attempt,
            old,
            action,
            D(waste),
            "{}",
            "start",
            x.CAP,
            self.totals,
        )

    def test_two_holds_do_not_overlap(self):
        a = self.apply(self.one)
        b = self.apply(self.two)
        self.assertEqual(a["covered_usd"], self.one["reserve_usd"])
        self.assertEqual(b["covered_usd"], self.two["reserve_usd"])
        self.assertEqual(
            sum(self.totals(self.db)),
            self.already + D(a["covered_usd"]) + D(b["covered_usd"]),
        )
        self.assertGreater(sum(self.totals(self.db)), 280)
        self.assertEqual(
            self.apply(self.short)["covered_usd"], self.short["reserve_usd"]
        )

    def test_cap_and_wait(self):
        reserve = D(self.short["reserve_usd"])

        def verdict(paid, held):
            return self.cost.context(self.short, paid, held)["decision"]

        self.assertEqual(verdict(x.CAP - reserve, D(0)), "admit")
        self.assertEqual(verdict(x.CAP - reserve, D("1e-10")), "wait")
        self.assertEqual(verdict(x.CAP - reserve + D("1e-10"), D(0)), "exclude")
        self.assertEqual(
            self.cost.context(self.two, x.CAP - D(1), D(0))["decision"], "wait"
        )

    def test_overflow_leaves_old_hold(self):
        self.already = x.CAP - D(self.two["reserve_usd"])
        prior = self.apply(self.two)
        self.db.commit()
        with self.assertRaises(Stop), self.db:
            self.apply(self.two, 1, prior["job"], "retrain", "0.01")
        self.assertEqual(
            self.totals(self.db), (self.already, D(self.two["reserve_usd"]))
        )
        self.assertIsNone(self.cost.job(self.db, prior["job"])[8])

    def test_interrupted_sampling_is_paid_once(self):
        original = self.apply(self.one)
        y = self.apply(self.two)
        retried = self.apply(self.two, 1, y["job"], "resample", "0.02449")
        self.assertEqual(y["job"], retried["job"])
        self.assertEqual(
            self.totals(self.db),
            (
                self.already + D("0.02449"),
                D(y["covered_usd"]) + D(original["covered_usd"]),
            ),
        )
        self.assertEqual(retried["covered_usd"], self.two["reserve_usd"])

    def test_invalid_receipts_and_disabled_long(self):
        for req in (
            x.template(x.LONG),
            x.template(x.FIRST[0]),
            dict(self.one, stage=3),
        ):
            with self.assertRaises(Stop):
                self.cost.context(req, D(100), D(0))
            with self.assertRaises(Stop):
                self.apply(req)
        with self.assertRaises(Stop):
            self.apply(self.one, 3, self.one["run_id"], "restore")

    def test_guards_restored(self):
        old_job = r.job
        old_funds = self.app.attempt.funds
        original = self.app.old.base_request
        with self.assertRaises(RuntimeError), self.app.adapters():
            self.assertIs(self.app.attempt.funds, self.cost)
            self.assertEqual(r.job(self.two["run_id"])["stage"], 4)
            raise RuntimeError("synthetic disconnection")
        self.assertIs(self.app.attempt.funds, old_funds)
        self.assertIs(self.app.old.base_request, original)
        self.assertIs(r.job, old_job)
        self.assertEqual(old_funds.LIVE_CAP, D(280))
        self.assertEqual(self.app.ledger.CAP, D(280))

    def test_both_reviews_remain_distinct(self):
        self.assertNotEqual(self.app.DRAFT, self.app.windows.PATCH1)
        self.assertEqual(self.app.windows.APPROVAL1["revision"], self.app.v2.NOTE)
        self.assertEqual(
            self.app.rec.review(self.app.windows.PATCH1, self.app.windows.APPROVAL1),
            self.app.windows.APPROVAL1,
        )
        with self.assertRaises(Stop):
            self.app.rec.review(self.app.DRAFT, self.app.windows.APPROVAL1)


class AdaptiveAnalysis(TestCase):
    """Exercise the two grids on synthetic matched labels, without model or service access."""

    def case(self, math_extra, gsm_winner, math_winner):
        from contextlib import ExitStack

        traces = {}
        inputs = set(x.FIRST + x.CONFIRM)
        for task in r.TASKS:
            added = x.EXTRA if task == "gsm8k" else math_extra
            trace = []
            for i, rate in enumerate((r.LOW, *added)):
                key = x.source(task, rate)
                inputs.add(key)
                trace.append(
                    dict(
                        rate=rate,
                        run_id=key,
                        weighted_loss=[".04", ".22", ".25"][i],
                        second_pass_loss=".45",
                        still_memorizing=(i < 2 and not (task == "math" and not added)),
                        next_rate=added[i] if i < len(added) else None,
                    )
                )
            traces[task] = trace

        def select(n, rev, original=False):
            j = x.job(n)
            rate = r.LOW if j["cell"] != "L" else min(r.candidates("L"))
            if j["cell"] == "R" and not original:
                rate = {"gsm8k": gsm_winner, "math": math_winner}[j["task"]]
            req = dict(x.template(n), learning_rate=rate)
            return req, dict(selected=rate)

        real_read = x.c.read

        def load(p):
            name = p.parent.name
            if name not in inputs:
                return real_read(p)
            return select(name, "mock")[0] if name in x.CONFIRM else x.template(name)

        def endpoints(p):
            n = p.parent.name
            task = x.job(n)["task"]
            return [dict(correct=i % 2 == 0) for i in range(r.N[task])]

        def prior(t, arm, lr):
            return [int(i % 2 == 0) for i in range(r.N[t])]

        records = {n: dict(run_id=n, accounting=dict(upper_usd="1.00")) for n in inputs}
        with ExitStack() as stack:
            for mod, k, v in [
                (x, "chain", lambda t, rev: traces[t]),
                (x, "select", select),
                (x.c, "read", load),
                (x.a.t, "jsonl", endpoints),
                (x.a, "sha256_file", lambda p: "a" * 64),
                (h.base, "comparator", prior),
            ]:
                stack.enter_context(mock.patch.object(mod, k, v))
            return h.calculate("mock", records)

    def test_replaced_winner_never_borrows_a_seed(self):
        z = self.case((x.MID,), x.FLOOR, r.LOW)
        self.assertFalse(z["decisions"]["X-a"])
        self.assertIsNone(z["decisions"]["T8-e"])
        self.assertIsNone(z["decisions"]["T8-f"])
        self.assertIsNone(z["original_short"]["gsm8k"]["P_minus_R"])
        self.assertEqual(
            z["original_short"]["gsm8k"]["seed17_P_minus_R"]["seeds"], [17]
        )
        self.assertEqual(z["adaptive_short"]["gsm8k"]["P_minus_R"]["seeds"], [17, 29])
        self.assertEqual(z["original_short"]["math"]["P_minus_R"]["seeds"], [17, 29])
        self.assertFalse(z["decisions"]["X-e"])

    def test_unchanged_winner_keeps_original_contrasts(self):
        z = self.case((), r.LOW, r.LOW)
        self.assertTrue(z["decisions"]["T8-e"])
        self.assertTrue(z["decisions"]["T8-f"])
        self.assertTrue(z["decisions"]["X-f"])
        self.assertIsNone(z["decisions"]["X-c"])
        self.assertIsNone(z["decisions"]["T8-g"])
        self.assertIsNone(z["decisions"]["T8-h"])
        self.assertEqual(len(z["not_triggered"]), 2)
        self.assertTrue(z["adaptive_short"]["math"]["winner_in_extension"])
        self.assertEqual(
            z["original_short"]["math"]["P_minus_R"],
            z["adaptive_short"]["math"]["P_minus_R"],
        )

    def test_winner_is_not_the_lowest_rate_comparison(self):
        z = self.case(x.EXTRA, x.MID, x.FLOOR)
        self.assertTrue(z["decisions"]["X-e"])
        self.assertEqual(z["selected"]["gsm8k"]["R"]["selected"], x.MID)
        self.assertEqual(z["adaptive_short"]["gsm8k"]["lowest_rate"], x.FLOOR)
        self.assertEqual(z["not_triggered"], [])
        self.assertEqual(z["adaptive_short"]["math"]["gain_reference"], 4.905e-5)
        self.assertEqual(z["adaptive_short"]["gsm8k"]["gain_reference"], 1.635e-5)
