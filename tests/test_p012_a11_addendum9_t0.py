from decimal import Decimal
import unittest
from unittest.mock import patch

from experiments.p012 import a11_addendum9_t0 as t


class T0Tests(unittest.TestCase):
    def test_extending_legacy_seed_contract(self):
        for i in range(1, 513):
            for a in range(1, 5):
                self.assertEqual(t.parameters("concise", i, a)["sampling_seed"], t.a7.attempt_seed(i, a))
        self.assertEqual(t.parameters("long", 571, 1)["sampling_seed"], 2302)
        self.assertEqual(t.parameters("concise", 513, 1)["sampling_seed"], 9053)
        for stage, limit, count in [("long", 4096, 6123), ("concise", 2048, 4096)]:
            self.assertEqual([t.parameters(stage, 1, a)["temperature"] for a in range(1, 5)], [0., .7, .7, .7])
            self.assertEqual(t.parameters(stage, count, 4)["max_tokens"], limit)
            for i, a in [(0, 1), (count+1, 1), (1, 5), (1, 0)]:
                with self.assertRaises(ValueError):
                    t.parameters(stage, i, a)

    def test_tail_keeps_frozen_order(self):
        ids = list(reversed(range(6623)))
        order = dict(full_eligible_order=ids, training4096=ids[500:4596], holdout500=ids[:500],
                     demonstrations=[-1, -2, -3, -4])
        self.assertEqual(t.order_ids(order), ids[500:])
        order["demonstrations"][0] = 0
        with self.assertRaises(ValueError):
            t.order_ids(order)

    def test_test_overlap(self):
        q = "one two three four five six seven eight nine ten eleven twelve thirteen"
        for x in (q, "start " + q.upper() + " end"):
            with self.assertRaisesRegex(ValueError, "overlap"):
                t.check_exclusion([dict(raw_problem=x)], [dict(problem=q)] * 5000)

    def test_budget_and_liabilities(self):
        self.assertEqual(t.admit(236, 1, 2), Decimal(240))
        for amounts in [(236, 1.01, 2), (1, -1, 1), (0, 0, 0), (0, 0, "NaN")]:
            with self.assertRaises(ValueError):
                t.admit(*amounts)
        prices = dict(prefill=0.3, sample=0.807)
        self.assertEqual(t.usage_cost(99180, 1322903, prices), Decimal("1.097336721"))
        req = dict(id="example", prompt_token_ids=[12])
        self.assertTrue(t.wave_cost("long", [req], prices, 1, 2, 300))
        with self.assertRaisesRegex(ValueError, "uncached"):
            t.wave_cost("long", [req], prices, "239.999", 0, 5)
        with self.assertRaises(ValueError):
            t.wave_cost("long", [req] * 2, prices, 1, 2, 5)

    def samples(self, n, stage):
        key = t.STAGES[stage][0]
        requests = [{"attempts": [t.parameters(stage, i, a) for a in range(1, 5)]} for i in range(1, n+1)]
        raw = [{key: i, "attempt": a} for i in range(1, n+1) for a in range(1, 5)]
        return requests, raw, [{"id": i} for i in range(1, n+1)]

    def test_first_eligible_and_order(self):
        requests, raw, rows = self.samples(2, "long")
        with patch.object(t, "chosen_row", side_effect=[None, None, None, None, None, rows[1]]):
            self.assertEqual(t.consume("long", requests, raw[:6][::-1], rows, None, None, 1), ([rows[1]], [2], []))
        with patch.object(t, "chosen_row", return_value=None), self.assertRaisesRegex(ValueError, "insufficient"):
            t.consume("long", requests, raw, rows, None, None, 1)

    def test_missing_duplicates_and_extra_attempts(self):
        requests, raw, rows = self.samples(1, "long")
        for responses, error in [(raw[:1]*2, "Duplicate"), (raw[1:], "Missing"), (raw[:2], "Surplus")]:
            with patch.object(t, "chosen_row", return_value=rows[0]), self.assertRaisesRegex(ValueError, error):
                t.consume("long", requests, responses, rows, None, None, 1)

    def test_concise_fallback_limit(self):
        with patch.object(t, "chosen_row", return_value=None):
            requests, raw, rows = self.samples(26, "concise")
            selected, _, fallback = t.consume("concise", requests, raw, rows, None, None, 26)
            self.assertEqual(selected, rows)
            self.assertEqual(fallback, list(range(1, 27)))
            with self.assertRaisesRegex(ValueError, "fallback"):
                t.consume("concise", *self.samples(27, "concise"), None, None, 27)

    def test_replay_pins(self):
        for path, digest in t.PINS.items():
            t.data.checked(path, digest)
        for stage, count in [("long", 786), ("concise", 513)]:
            responses, manifest = t.originals(stage)
            self.assertEqual(len(responses), count)
            self.assertEqual(manifest["teacher"], t.TEACHER)
            self.assertEqual(len(manifest["ordered_parent_ids"]), 512)
            folder = t.A6 if stage == "long" else t.A7
            name = stage + ".jsonl"
            self.assertEqual(t.sha256_file(folder / name), manifest["files"][name])
