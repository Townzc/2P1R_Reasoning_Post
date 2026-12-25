"""CPU checks of the Addendum 9 validation, inference and prediction rules."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from operations.p012 import a11_addendum9_analysis as a


def sample(task, model, n=100):
    """Synthetic data with a test optimum at a validation loser, and tied early stops."""
    low, mid, high = a.GRIDS[task]
    base = {"L": 40, "P": 50, "K8": 48, "R": 36}
    rows = []
    for i, d in enumerate(a.DRAWS):
        for arm in a.ARMS:
            for lr in (low, mid, high):
                for epoch in a.EPOCHS[arm]:
                    final = epoch == a.EPOCHS[arm][-1]
                    count = base[arm] + (5 if arm == "R" and not final else 0)
                    if task == "gsm8k" and arm == "L":
                        count += 2*i
                    if lr == high and final:
                        count += 2
                    val = 200 if lr == mid else 190
                    if arm == "R" and ((epoch, lr) in {(4, low), (2, mid), (2, high)}):
                        val = 210
                    row = dict(task=task, model=model, draw=d, arm=arm, lr=lr, epoch=epoch, val_correct=val,
                               greedy={str(q): int(q < count) for q in range(n)})
                    if task == "gsm8k" and final:
                        row["sampled"] = {q: x*8 for q, x in row["greedy"].items()}
                    rows.append(row)
    return rows


def counts_of(rows):
    return {(r["draw"], r["arm"], r["lr"], r["epoch"]): r["val_correct"] for r in rows}


class SelectionTests(unittest.TestCase):
    def test_expansion(self):
        for task, rates in a.GRIDS.items():
            lo, hi = a.OUTER[task]
            for counts, expected in (((0, 0, 0), lo), ((0, 1, 1), None), ((0, 0, 1), hi)):
                self.assertEqual(a.outer_rate(task, dict(zip(rates, counts))), expected)
                self.assertEqual(a.outer_rate(task, dict(zip(map(str, rates), counts))), expected)
            for invalid in (-1, 501, True, 2.2):
                with self.assertRaises(ValueError):
                    a.outer_rate(task, dict(zip(rates, (1, invalid, 3))))
            with self.assertRaises(ValueError):
                a.outer_rate(task, {rates[0]: 1, rates[1]: 2})
            with self.assertRaises(ValueError):
                a.outer_rate(task, {rates[0]: 1, rates[1]: 2, lo: 3})

    def test_early_stop_and_shared_rate(self):
        counts = counts_of(sample("math", a.LI))
        d, e, f = a.DRAWS
        counts[e, "R", 3e-7, 16] = 205
        counts[f, "R", 3e-7, 16] = 205
        decision, main, shared = a.selections("math", counts)
        self.assertIsNone(decision["R"]["added_rate"])
        self.assertEqual(main[d, "R*"], (d, "R", 1e-6, 2))
        self.assertEqual(main[e, "R@2"], (e, "R", 3e-7, 2))
        self.assertEqual(main[d, "R"], (d, "R", 1e-6, 16))
        self.assertEqual(shared[d, "R"], (d, "R", 3e-7, 16))

    def test_required_grid(self):
        counts = counts_of(sample("math", a.LI))
        d = a.DRAWS[0]
        counts[d, "R", 3e-7, 16] = 201
        with self.assertRaises(ValueError):
            a.selections("math", counts)
        for draw in a.DRAWS:
            for epoch in a.EPOCHS["R"]:
                counts[draw, "R", 1e-7, epoch] = 499
        decisions, main, _ = a.selections("math", counts)
        self.assertEqual(decisions["R"]["added_rate"], 1e-7)
        self.assertEqual(main[d, "R*"], (d, "R", 1e-7, 2))
        counts[d, "R", 1e-5, 16] = 498
        with self.assertRaises(ValueError):
            a.selections("math", counts)

    def test_incomplete_or_leaking(self):
        rows = sample("gsm8k", a.QI)
        with patch.dict(a.N, gsm8k=100):
            for bad in (rows[:-1], rows + [rows[0]], [dict(rows[0], seed=29)] + rows[1:]):
                with self.assertRaises(ValueError):
                    a.analyze(bad, {"gsm8k": {a.QI: 200}})
            for bad in (dict(rows[0], sampled={"bad": 0}), dict(rows[0], greedy={"bad": 0})):
                with self.assertRaises(ValueError):
                    a.analyze([bad]+rows[1:], {"gsm8k": {a.QI: 200}})
            row = next(r for r in rows if r["arm"] == "R" and r["epoch"] == 2)
            row["sampled"] = rows[0]["sampled"]
            with self.assertRaises(ValueError):
                a.analyze(rows, {"gsm8k": {a.QI: 200}})


class StatisticTests(unittest.TestCase):
    def test_question_paired_bootstrap(self):
        diff = np.array([[1, 0, 1, -1], [0, 0, -1, 1], [-1, 1, 0, 0]])
        result = a.contrast(dict(zip(a.DRAWS, diff)), 1)
        rng = np.random.Generator(np.random.PCG64(20261217))
        idx = rng.integers(0, 4, size=(10000, 4))
        for vector, stats in zip([*diff, diff.mean(axis=0)], [*result["by_draw"].values(), result["pooled"]]):
            self.assertAlmostEqual(stats["delta_pp"], vector.mean()*100)
            lo, hi = np.quantile(vector[idx].mean(axis=1)*100, [.025, .975], method="linear")
            self.assertAlmostEqual(stats["lower95_pp"], lo)
            self.assertAlmostEqual(stats["upper95_pp"], hi)
        self.assertAlmostEqual(a.bootstrap([1, 1, 0, 0], 8)["delta_pp"], 6.25)

    def test_direction_and_strict_interval(self):
        stats = a.bootstrap([1]*3 + [0]*97)
        self.assertEqual(stats["delta_pp"], 3)
        self.assertTrue(stats["abs_delta_at_least_3pp"])
        stats.update(lower95_pp=0.1, upper95_pp=5, ci_excludes_zero=True)
        self.assertEqual(a.classify(stats, [3, 3, 3]), "clear")
        self.assertEqual(a.classify(stats, [3, 0, 6]), "indeterminate")
        self.assertEqual(a.classify(stats, [3, -1, 7]), "indeterminate")
        stats.update(lower95_pp=-3, upper95_pp=2.99, ci_excludes_zero=False)
        self.assertEqual(a.classify(stats, [0, 0, 0]), "indeterminate")
        stats["lower95_pp"] = -2.99
        self.assertEqual(a.classify(stats, [0, 0, 0]), "equivalent")

    def test_predictions_and_validation_only(self):
        rows = [row for t in a.GRIDS for m in a.MODELS for row in sample(t, m)]
        baselines = {t: {a.LI: 209, a.QI: 210} for t in a.GRIDS}
        with patch.dict(a.N, math=100, gsm8k=100), patch.object(a, "REPLICATES", 1000):
            result = a.analyze(rows, baselines)
        json.dumps(result, allow_nan=False)
        blocks = result["blocks"]
        self.assertEqual(result["descriptive_match_fraction"], 0)
        self.assertEqual(result["predictions"], {"C1-"+k: k in "abcefhjklmn" for k in "abcdefghijklmno"})
        self.assertTrue(blocks["math"][a.QI]["no_net_gain"])
        self.assertFalse(blocks["gsm8k"][a.LI]["no_net_gain"])
        selected = blocks["gsm8k"][a.QI]["primary"]
        self.assertEqual(selected["greedy"]["arms"]["L"]["range_pp"], 4.)
        self.assertIsNone(selected["sampled"]["contrasts"]["P_minus_R*"]["pooled"])
        self.assertEqual(selected["sampled"]["contrasts"]["L_minus_R@2"]["by_draw"], {})
        self.assertEqual(selected["selection"]["R*"][a.DRAWS[0]]["epoch"], 2)
        q = blocks["math"][a.QI]["primary"]
        for arm in ("L", "R", "K8"):
            for d in a.DRAWS[:2]:
                q["selection"][arm][d]["is_lowest"] = True
        q["greedy"]["arms"]["R"]["max_pct"] = 51.92
        q["greedy"]["arms"]["K8"]["range_pp"] = 2
        pr = q["greedy"]["contrasts"]["P_minus_R"]["pooled"]
        pr.update(classification="indeterminate", delta_pp=3, ci_excludes_zero=True)
        blocks["gsm8k"][a.QI]["s1_fixed_L_abs_diff_pp"] = {d: 1.5 for d in a.DRAWS}
        pred = a.predictions(blocks)
        self.assertTrue(pred["C1-i"] and pred["C1-l"] and pred["C1-o"])
        self.assertFalse(pred["C1-j"] or pred["C1-n"])

    def test_compact_directory(self):
        with TemporaryDirectory() as root:
            path = Path(root)
            (path/"untuned").mkdir()
            (path/"untuned"/"baseline.json").write_text(json.dumps(
                dict(task="math", model=a.LI, val_correct=200)))
            for i, row in enumerate(sample("math", a.LI)):
                folder = path/str(i)/str(row["epoch"])
                folder.mkdir(parents=True)
                (folder/"row.json").write_text(json.dumps(row))
            with patch.dict(a.N, math=100), patch.object(a, "REPLICATES", 1000):
                result = a.directory(path, "math", a.LI)
            self.assertEqual(set(k for k, v in result["predictions"].items() if v is not None),
                             {"C1-f", "C1-g", "C1-h"})

    def test_s1_replay(self):
        replay = a.s1_replay()
        self.assertTrue(replay["byte_identical"])
        self.assertEqual(len(replay["sources"]), 9)
        self.assertEqual(replay["recomputed"]["results"][a.QI]["samples"]["20261203"]["correct"], 924)


if __name__ == "__main__":
    unittest.main()
