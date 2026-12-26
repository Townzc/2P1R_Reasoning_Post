"""No network or model credentials. Public frozen inputs plus temporary synthetic ledgers."""

import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from operations.p012 import a11_addendum12_note2 as api
from operations.p012.a11_addendum11_pilot_data import PRICES, Stop, fingerprint

ac, bill, plan, io = api.account, api.bill, api.plan, api.io
ledger = ac.ledger
V3 = "b" * 40
CAP = D(288)
T = bill.START


def metered(kind="training", price="1.70", offset=0, session=None, **kw):
    start = T + timedelta(hours=offset)
    return dict(
        event_info=dict(type=kind, **kw),
        bucket_start=start.isoformat(),
        bucket_end=(start + timedelta(hours=1)).isoformat(),
        session_id=session,
        estimated_cost_usd=price,
    )


def reconcile(rows, **kw):
    opts = dict(
        stop=T + timedelta(hours=2),
        settled=D(3),
        latest_closed=T + timedelta(minutes=57),
        opened={},
        sessions={},
    )
    opts.update(kw)
    return bill.statement(
        {"data": rows, "cost_data_through": T.isoformat()},
        {"data": [{"estimated_monthly_cost_usd": "7.20"}]},
        **opts,
    )


class StatementTests(unittest.TestCase):
    def test_cutoff(self):
        self.assertEqual(bill.START.isoformat(), "2026-12-25T13:00:00+00:00")
        self.assertEqual(bill.END.isoformat(), "2027-01-04T08:00:00+00:00")

    def test_threshold_inclusive(self):
        for a, b, cap in [
            ("103", "102", 288),
            ("103.000000001", "102", 287),
            ("106.9", "102", 284),
            ("106", "102", 285),
            ("1", "3", 288),
        ]:
            self.assertEqual(bill.limit(bill.exact(a, b)), cap)

    def test_bad_totals(self):
        record = bill.exact("10.4", "9.1")
        for broken in [
            dict(record, difference_usd="0"),
            dict(record, session="private"),
            dict(record, bill_usd="NaN"),
            dict(record, ledger_usd="-3"),
        ]:
            with self.assertRaises((Stop, ArithmeticError)):
                bill.limit(broken)

    def test_open_and_storage(self):
        rows = [
            metered(price="3"),
            metered("sampling_prefill", "0.5", 1),
            metered("storage", "0.2", session="live"),
            metered("training", "4", 1, session="live"),
            metered("storage", None, free=True),
            metered("checkpoint", None),
        ]
        out = reconcile(rows, opened={"x": T}, sessions={"x": ["live"]})
        hours = D((bill.END - T).total_seconds()) / 3600 - 1
        self.assertEqual(out, bill.exact(D("3.7") + hours / 100, 3))
        self.assertEqual(set(out), set(bill.FIELDS))
        self.assertNotIn("live", json.dumps(out))

    def test_open_after_cut(self):
        rows = [metered(price="4"), metered("storage", "0.05")]
        self.assertEqual(reconcile(rows, opened={"x": T + timedelta(hours=1)}), reconcile(rows))

    def test_open_before_cut_without_session(self):
        with self.assertRaises(Stop):
            reconcile([metered(), metered("storage", "0.2")], opened={"x": T})

    def test_overlapping_sessions(self):
        with self.assertRaises(Stop):
            reconcile(
                [metered(), metered("storage", "0.1")],
                opened={"x": T, "y": T},
                sessions={"x": ["one"], "y": ["one"]},
            )

    def test_stale_or_incomplete(self):
        rows = [metered(), metered("storage", "0.2")]
        with self.assertRaises(Stop):
            reconcile(rows, latest_closed=T + timedelta(hours=1, seconds=1))
        for bad in [
            [],
            [metered()],
            rows + [metered("training", None)],
            rows + [metered("storage", None)],
            rows + [metered("unknown", "0")],
            rows + [metered("storage", "-0.1")],
            rows + [metered("sampling_prefill", "0.2", -1)],
        ]:
            with self.assertRaises(Stop):
                reconcile(bad)

    def test_storage_bucket_does_not_extend_token_coverage(self):
        with self.assertRaisesRegex(Stop, "Model billing"):
            reconcile([metered(), metered("storage", "0.25", 1)], latest_closed=T + timedelta(minutes=65))

    def test_private_session_mapping(self):
        with TemporaryDirectory() as temp, patch.object(ledger, "ROOT", Path(temp)):
            journal = ledger.ROOT / "t3" / "t3_long_r_s17.sqlite"
            journal.parent.mkdir()
            row = {"adapter": "tinker://session-name:train:0/sampler_weights/fixture"}
            with closing(sqlite3.connect(journal)) as db:
                db.execute("CREATE TABLE jobs (id TEXT, response BLOB, response_sha TEXT)")
                db.execute("INSERT INTO jobs VALUES ('fit',?,?)", (json.dumps(row), fingerprint(row)))
                db.commit()
            key = "a11_11_t3_long_r_s17"
            self.assertEqual(
                bill.active_sessions({key: T}, T + timedelta(hours=1)), {key: ["session-name"]}
            )
            journal.with_suffix(".resumed.sqlite").touch()
            with self.assertRaises(Stop):
                bill.active_sessions({key: T}, T + timedelta(hours=1))

    def test_pre_review_or_absent_statement_is_insufficient(self):
        with TemporaryDirectory() as temp, patch.object(plan, "APPROVAL", Path(temp) / "none"):
            with self.assertRaises(Stop):
                api.reconcile(V3)
            with self.assertRaises(Stop):
                bill.checked(Path(temp) / "absent")

    def test_changed_ledger_rejected(self):
        state = dict(paid=D(11), last=T, opened={}, holds=D(0), jobs=[])
        with (
            patch.object(bill, "snapshot", side_effect=[state, dict(state, paid=D(12))]),
            patch.object(
                bill,
                "cli",
                side_effect=[
                    {"data": [metered(), metered("storage")]},
                    {"data": [{"estimated_monthly_cost_usd": "4"}]},
                ],
            ),
        ):
            with self.assertRaisesRegex(Stop, "changed"):
                bill.collect(T + timedelta(hours=2))

    def test_freeze_once(self):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            for key, value in [
                ("PUBLIC", Path(tmp) / "public/TOTALS.json"),
                ("PRIVATE", Path(tmp) / "private/one.json"),
            ]:
                stack.enter_context(patch.object(bill, key, value))
            stack.enter_context(patch.object(plan, "review", return_value={}))
            stack.enter_context(patch.object(api.v2, "PRIVATE", Path(tmp)))
            totals = bill.exact("144.001", "141.1")
            with patch.object(
                bill, "collect", return_value=(totals, dict(totals_sha256=fingerprint(totals)))
            ) as get:
                self.assertEqual(api.reconcile(V3), totals)
                self.assertEqual(api.reconcile(V3), totals)
                self.assertEqual(get.call_count, 1)
                self.assertEqual(bill.checked(), totals)
                with self.assertRaises(Stop):
                    api.reconcile("d" * 40)


class OrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads((plan.old.PACKET / "REQUESTS.json").read_bytes())
        cls.jobs = plan.inventory(json.loads((api.rt.runner.data.BASE / "REQUESTS.json").read_bytes()))

    def test_only_last_four(self):
        self.assertEqual(
            plan.TAIL, ("t3_concise_p_s17", "t3_concise_p_s29", "t3_long_l_s29", "t3_long_r_s29")
        )
        self.assertEqual([k for k in plan.ORDER if self.jobs[k] != self.original[k]], list(plan.TAIL))
        self.assertEqual(plan.before(self.jobs), self.original)
        for k in plan.TAIL:
            actual = self.jobs[k]
            self.assertEqual(D(actual["reservation_usd"]), D(actual["training"]["train_upper_usd"]) + 3)
            self.assertEqual(actual, dict(self.original[k], reservation_usd=actual["reservation_usd"]))

    def test_all_origins(self):
        for pos, k in enumerate(plan.ORDER, 1):
            self.assertTrue(plan.previous_allowed(k, plan.V2, V3))
            self.assertTrue(plan.previous_allowed(k, V3, V3))
            self.assertFalse(plan.previous_allowed(k, "e" * 40, V3))
            for rev in plan.old.ACCEPTED_OLD:
                self.assertEqual(plan.previous_allowed(k, rev, V3), pos <= 6)

    def test_published_schedule(self):
        doc = plan.schedule(self.jobs)
        self.assertEqual([r["id"] for r in doc["admission_order"]], list(plan.ORDER))
        for row in doc["admission_order"]:
            self.assertEqual(row["v2_request_sha256"], fingerprint(self.original[row["id"]]))
        self.assertEqual(doc["prior_accepted"][-1], plan.V2)
        self.assertEqual(doc["cap"], 288)
        self.assertEqual(
            plan.old.predictions(), json.loads((plan.old.PACKET / "PREDICTIONS.json").read_bytes())
        )

    def test_no_change_to_trigger(self):
        for delta in [-51, -50, -49, 49, 50, 51]:
            rows = {
                f"t3_{k}_{arm}_s17": dict(correct=500, questions=1000)
                for k in ("thinking", "concise")
                for arm in "lr"
            }
            rows["t3_thinking_r_s17"]["correct"] += delta
            self.assertEqual(plan.old.available_condition(rows)["triggered"], abs(delta) >= 50)

    def test_prior_settled_or_approved(self):
        accounts = {"a11_11_" + k: (self.jobs[k]["reservation_usd"], "1") for k in plan.ORDER[:6]}
        api.authorized_order(plan.ORDER[6], None, accounts, self.jobs, {}, CAP)
        with self.assertRaises(Stop):
            api.authorized_order(plan.ORDER[7], None, accounts, self.jobs, {}, CAP)
        accounts["a11_11_" + plan.ORDER[5]] = (self.jobs[plan.ORDER[5]]["reservation_usd"], None)
        with self.assertRaises(Stop):
            api.authorized_order(plan.ORDER[6], None, accounts, self.jobs, {}, CAP)

    def test_conditional_pair(self):
        first, second = plan.T6_IF
        accounts = {"a11_11_" + k: (self.jobs[k]["reservation_usd"], "1") for k in plan.ORDER[:15]}
        req = self.jobs[first]
        item = dict(
            id=first,
            request_sha256=fingerprint(req),
            reserve_usd=req["reservation_usd"],
            limit_usd="285",
            settled_usd="254",
            outstanding_usd="0",
            reason="insufficient remaining budget",
        )
        for k in (first, second):
            with self.assertRaises(Stop):
                api.authorized_order(k, {"triggered": False}, accounts, self.jobs, {}, D(285))
        with self.assertRaises(Stop):
            api.authorized_order(second, {"triggered": True}, accounts, self.jobs, {first: item}, D(285))
        api.authorized_order(plan.TAIL[0], {"triggered": True}, accounts, self.jobs, {first: item}, D(285))
        api.authorized_order(plan.TAIL[0], {"triggered": False}, accounts, self.jobs, {}, D(285))
        for bad in [dict(item, limit_usd="288"), dict(item, settled_usd="240", outstanding_usd="14")]:
            with self.assertRaises(Stop):
                plan.validate_decline(first, bad, self.jobs, D(285))

    def test_three_hundred_schedules(self):
        import random

        rng = random.Random(20261225)
        waits = exclusions = accepted = 0
        for case in range(300):
            cap = D(rng.randint(269, 288))
            trigger = bool(case % 3)
            queue = [n for n in plan.ORDER[6:] if trigger or n not in plan.T6_IF]
            paid = D(rng.randint(138, 207))
            recorded = {"a11_11_" + n: (self.jobs[n]["reservation_usd"], "0") for n in plan.ORDER[:6]}
            active, declined, completed = {}, {}, set()
            while queue or active:
                held = sum(active.values(), D(0))
                self.assertLessEqual(paid + held, cap)
                position = plan.ORDER.index(queue[0]) if queue else 22
                due = position >= 15 and plan.ORDER[6] not in completed
                if queue and not due and (not active or rng.random() < 0.77):
                    k = queue[0]
                    condition = {"triggered": trigger} if position >= 15 else None
                    api.authorized_order(k, condition, recorded, self.jobs, declined, cap)
                    key, _, hold = plan.bounds(self.jobs[k])
                    d = api.decision(paid, held, hold, cap)
                    if d == "admit":
                        queue.pop(0)
                        recorded[key] = (str(hold), None)
                        active[k] = hold
                        accepted += 1
                        continue
                    if d == "excluded":
                        self.assertGreater(paid + hold, cap)
                        queue.pop(0)
                        item = dict(
                            id=k,
                            settled_usd=str(paid),
                            outstanding_usd=str(held),
                            reserve_usd=str(hold),
                            limit_usd=str(cap),
                            reason="insufficient remaining budget",
                            request_sha256=fingerprint(self.jobs[k]),
                        )
                        declined[k] = plan.validate_decline(k, item, self.jobs, cap)
                        if k == plan.T6_IF[0]:
                            self.assertEqual(queue.pop(0), plan.T6_IF[1])
                        exclusions += 1
                        continue
                    self.assertLessEqual(paid + hold, cap)
                    self.assertGreater(paid + held + hold, cap)
                    waits += 1
                self.assertTrue(active)
                k = rng.choice(sorted(active))
                hold = active.pop(k)
                train = plan.ceiling(self.jobs[k])[0]
                fee = train + (hold - train) * D(rng.randint(5, 100)) / 100
                recorded["a11_11_" + k] = (str(hold), str(fee))
                completed.add(k)
                paid += fee
            self.assertLessEqual(paid, cap)
            self.assertFalse(completed.intersection(declined))
            if plan.T6_IF[0] in declined:
                self.assertNotIn(plan.T6_IF[1], completed)
        self.assertTrue(waits and exclusions and accepted)

    def test_permanent_and_temporary_are_different(self):
        for cap in [D(288), D(283), D(279)]:
            self.assertEqual(api.decision(cap - 6, 1, 5, cap), "admit")
            self.assertEqual(api.decision(cap - 6, D("1.0000001"), 5, cap), "wait")
            self.assertEqual(api.decision(cap - 5, 0, 5, cap), "admit")
            self.assertEqual(api.decision(cap - D("4.999999"), 0, 5, cap), "excluded")


class LedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = plan.inventory(json.loads((api.rt.runner.data.BASE / "REQUESTS.json").read_bytes()))

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(TemporaryDirectory()))
        self.stack.enter_context(patch.object(ledger, "ROOT", self.root))
        rates = {io.TEACHER: PRICES["teacher"], io.STUDENT: PRICES["student"]}
        self.stamp = datetime(2026, 12, 26, 1, tzinfo=ledger.PST)
        self.stack.enter_context(patch.object(ledger, "now", return_value=self.stamp))
        quote = dict(
            day="20261226",
            sha256="f" * 64,
            rates={m: {k: str(a) for k, a in v.items()} for m, v in rates.items()},
        )
        self.stack.enter_context(patch.object(ledger, "price_record", return_value=quote))
        self.t0 = self.stack.enter_context(patch.object(ledger, "t0", return_value=(D(280), D(0))))
        self.req = self.jobs[plan.TAIL[2]]
        self.key, self.maximum, self.initial = plan.bounds(self.req)
        self.hash = fingerprint(self.req)

    def reserve(self):
        ac.reserve(self.key, self.maximum, self.initial, CAP, self.hash)

    def test_new_charge_and_replay(self):
        self.reserve()
        total = self.initial + D(".19")
        ac.additional_cover(self.req, CAP, self.initial - D(".20"), D(".40"), "a" * 64)
        snap = ac.snapshot(CAP)
        self.assertEqual(D(snap["reserved_usd"]), self.initial + D(".20"))
        self.assertEqual(D(snap["jobs"][0][1]), self.initial)
        proof = ac.settle(self.req, total, True, CAP)
        self.assertEqual(ac.settle(self.req, total, False, CAP), proof)
        self.assertEqual(len(proof["extensions"]), 1)
        after = ac.snapshot(CAP)
        self.assertEqual(D(after["reserved_usd"]), 0)
        self.assertEqual(D(after["uncached_completed_and_t0_usd"]), 280 + total)
        with self.assertRaises(Stop):
            ac.settle(self.req, total + D(".0001"), True, CAP)
        with self.assertRaises(Stop):
            ac.settle(self.req, total, False, D(287))
        bad = deepcopy(proof)
        bad["extensions"][0]["prior_paid_usd"] = "288"
        with self.assertRaises(Stop):
            ac.verify(self.req, bad, total, CAP)

    def test_interrupted_charge_at_the_boundary_waits(self):
        self.t0.return_value = (CAP - D(".01"), D(0))
        with self.assertRaises(Stop):
            ac.debit("debit", dict(missing_samples=[dict(prefill=5)], extra_train_tokens=0), True, CAP)
        self.assertEqual(ac.snapshot(CAP)["jobs"], [])

    def test_unissued_wave_does_not_create_ledger_or_answers(self):
        self.t0.return_value = (CAP - self.initial, D(0))
        self.reserve()
        with closing(sqlite3.connect(":memory:")) as journal:
            journal.execute("CREATE TABLE jobs (response BLOB,actual TEXT)")
            journal.execute("INSERT INTO jobs VALUES ('x',?)", (str(self.initial),))
            with self.assertRaisesRegex(Stop, "next sampling wave"):
                ac.guard_wave(
                    self.req, CAP, journal, {"e": {"parameters": {"max_tokens": 16384}, "prefill": 22}}
                )
            self.assertEqual(journal.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        self.assertEqual(len(ac.snapshot(CAP)["jobs"]), 1)

    def test_no_unfunded_wave(self):
        self.t0.return_value = (CAP - self.initial, D(0))
        self.reserve()
        initial = ac.snapshot(CAP)["jobs"]
        with self.assertRaises(Stop):
            ac.additional_cover(self.req, CAP, self.initial, D(".0000001"), "d" * 64)
        with self.assertRaises(Stop):
            ac.settle(self.req, self.initial + D(".0001"), True, CAP)
        self.assertEqual(ac.snapshot(CAP)["jobs"], initial)
        self.assertEqual(D(ac.snapshot(CAP)["available_usd"]), 0)
        ac.settle(self.req, self.initial, True, CAP)
        self.assertEqual(D(ac.snapshot(CAP)["available_usd"]), 0)

    def test_hold_growth_idempotent(self):
        self.reserve()
        for n in [".3", ".1", ".3", ".7"]:
            ac.additional_cover(self.req, CAP, self.initial, D(n), "b" * 64)
        self.assertEqual(D(ac.snapshot(CAP)["reserved_usd"]), self.initial + D(".7"))
        proof = ac.settle(self.req, self.initial + D(".31"), True, CAP)
        self.assertEqual([r["n"] for r in proof["extensions"]], [1, 2])

    def test_no_growth_below_initial(self):
        self.reserve()
        ac.additional_cover(self.req, CAP, self.initial - 1, D(1), "d" * 64)
        proof = ac.settle(self.req, self.initial - 1, True, CAP)
        self.assertEqual(proof["extensions"], [])

    def test_two_competing_reservations(self):
        self.t0.return_value = (CAP - D(6), D(0))
        ac.snapshot(CAP)

        def apply(k):
            req = self.jobs[k]
            try:
                ac.reserve(*plan.bounds(req), CAP, fingerprint(req))
            except Stop:
                return False
            return True

        with ThreadPoolExecutor(2) as pool:
            result = list(pool.map(apply, plan.TAIL[:2]))
        self.assertEqual(sorted(result), [False, True])
        self.assertGreaterEqual(D(ac.snapshot(CAP)["available_usd"]), 0)

    def test_two_competing_waves(self):
        self.t0.return_value = (CAP - 2 * D(self.jobs[plan.TAIL[0]]["reservation_usd"]) - D(".25"), D(0))
        for k in plan.TAIL[:2]:
            req = self.jobs[k]
            ac.reserve(*plan.bounds(req), CAP, fingerprint(req))

        def extra(k):
            req = self.jobs[k]
            try:
                ac.additional_cover(req, CAP, D(req["reservation_usd"]), D(".2"), "a" * 64)
            except Stop:
                return False
            return True

        with ThreadPoolExecutor(2) as pool:
            ok = list(pool.map(extra, plan.TAIL[:2]))
        self.assertEqual(sorted(ok), [False, True])
        self.assertEqual(D(ac.snapshot(CAP)["available_usd"]), D(".05"))

    def test_recovery_multiplier_and_replay(self):
        event = dict(missing_samples=[dict(prefill=99)], extra_train_tokens=0)
        row = ac.debit("debit", event, True, CAP)
        self.assertEqual(D(row["reserved_usd"]), D("1.5") * D(row["uncached_upper_usd"]))
        self.assertEqual(row, ac.debit("debit", event, False, CAP))
        self.assertEqual(row, ac.debit("debit", event, True, CAP))
        self.assertEqual(len(ac.snapshot(CAP)["jobs"]), 1)
        with self.assertRaises(Stop):
            ac.debit("debit", dict(event, missing_samples=[dict(prefill=11)]), True, CAP)

    def test_closed_legacy_and_inflight_legacy(self):
        self.t0.return_value = (D(278), D(0))
        self.assertTrue(ledger.reserve("previous", D(1)))
        with self.assertRaises(Stop):
            self.reserve()
        ledger.settle("previous", D(".25"))
        self.reserve()
        self.assertGreater(D(ac.snapshot(CAP)["reserved_usd"]) + D("278.25"), 280)

    def test_different_cap(self):
        self.t0.return_value = (D(282), D(0))
        with self.assertRaises(Stop):
            ac.reserve(self.key, self.maximum, self.initial, D(285), self.hash)
        ac.reserve(self.key, self.maximum, self.initial, D(286), self.hash)
        with self.assertRaises(Stop):
            ac.settle(self.req, self.initial, True, CAP)
        ac.settle(self.req, self.initial, True, D(286))

    def test_deny_repeated_or_replaced_admission(self):
        self.reserve()
        with self.assertRaises(Stop):
            self.reserve()
        changed = dict(self.req, questions=999)
        with self.assertRaises(Stop):
            ac.settle(changed, D(1), True, CAP)
        with self.assertRaises(Stop):
            ac.settle(dict(self.req, metadata="new"), D(1), True, CAP)
        self.assertIsNone(ac.snapshot(CAP)["jobs"][0][2])


if __name__ == "__main__":
    unittest.main()
