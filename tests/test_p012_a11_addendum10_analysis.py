"""Addendum 10 on historical controls plus explicitly synthetic prospective rows."""
import json
import unittest
from unittest.mock import patch

from experiments.p012 import a11_addendum10_data as data
from operations.p012 import a11_addendum10_analysis as a


def outcome(ids, correct, boxed):
    return dict(greedy={k:int(i < correct) for i,k in enumerate(ids)},
                boxed={k:int(i < boxed) for i,k in enumerate(ids)})


def synthetic(refs):
    rows = []
    for spec in data.grid_rows():
        r = data.identity(*spec)
        old = refs[r["model"], 32, 2]
        ids = list(old["greedy"])
        r.update(val_correct=None, greedy=None, boxed=None)
        if r["block"] == "S1":
            n = r["n"]
            correct = sum(refs[r["model"], n, 2]["greedy"].values())
            gain = -1 if n == 128 else (150 if len(ids) == 5000 else 40)
            r.update(outcome(ids, correct+gain, 2774 if len(ids) == 5000 else 1200))
        else:
            r["val_correct"] = 100 if r["lr"] < 1e-5 else 99
            if r["lr"] == 1e-6:
                correct = {(32,2):500, (32,16):650, (256,2):700}[r["n"],r["epochs"]]
                r.update(outcome(ids, correct, 3000))
        rows.append(r)
    return rows


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = a.load_references()

    def test_real_historical_replay_and_paired_interval(self):
        check = json.loads((a.REVIEW/"ANALYSIS_CHECKS.json").read_bytes())
        self.assertEqual((check["archives"], check["paired_responses"]), (21, 79233))
        self.assertEqual((a.c1.REPLICATES, a.c1.SEED), (10000, 20261217))
        self.assertEqual(a.summary(self.refs["llama_base",16,2])["boxed"], 181)
        self.assertEqual(a.summary(self.refs[a.LI,32,2])["correct"], 533)
        pair = a.paired(self.refs[a.LI,512,16], self.refs[a.LI,512,2])
        self.assertEqual(pair, check["old_n512_repeat_minus_two"][a.LI])
        self.assertEqual(pair["accuracy"]["delta_pp"], -7.36)
        self.assertEqual(pair["boxed"]["delta_pp"], 7.82)
        self.assertAlmostEqual(pair["accuracy_among_boxed"]["delta_pp"], (956/4711-1324/4320)*100)

    def test_s2_gate_uses_only_n32_even_when_n16_fails(self):
        rows = synthetic(self.refs)
        small, gate = [r for r in rows if r["block"] == "S1" and r["model"] == a.LI and r["n"] in (16,32)]
        small.update(outcome(small["greedy"], 0, 1000))
        self.assertFalse(a.s2_gate([small])["run"])
        self.assertTrue(a.s2_gate([small,gate])["run"])
        gate.update(outcome(gate["greedy"], 682, 1000))
        self.assertFalse(a.s2_gate([small,gate])["run"])
        with self.assertRaises(ValueError):
            a.s2_gate([gate,gate])
        gate["greedy"]["other_id"] = gate["greedy"].pop(next(iter(gate["greedy"])))
        with self.assertRaises(ValueError):
            a.s2_gate([gate])

    def test_all_predictions_and_exact_thresholds(self):
        with patch.object(a.c1, "REPLICATES", 48):
            report = a.analyze(synthetic(self.refs))
        self.assertEqual(len(report["predictions"]), 7)
        self.assertTrue(all(r["holds"] is True for r in report["predictions"].values()))
        self.assertEqual(report["blocks"]["S1"]["more_questions_noninferior_count"], 7)
        self.assertEqual(report["blocks"]["S2"]["repeat_minus_two"]["pooled"]["delta_pp"], 3.0)
        self.assertFalse(report["interpretation"]["main_c1_figure_or_claims_changed"])
        self.assertIn("consistent with", report["interpretation"]["guidance"][0])
        json.dumps(report, allow_nan=False)

    def test_missing_optional_blocks_remain_unjudged(self):
        rows = [r for r in synthetic(self.refs) if r["block"] == "S1"]
        with patch.object(a.c1, "REPLICATES", 12):
            ans = a.analyze(rows)
        self.assertEqual(ans["predictions"]["S2-a"]["status"], "awaiting_results")
        rows[0]["run_id"] = "another_run"
        with self.assertRaises(ValueError):
            a.analyze(rows)

    def test_selection_is_validation_only(self):
        self.assertEqual(a.select_rate({1e-6:123, 3e-6:123, 1e-5:123}), 1e-6)
        for counts in ({1e-6:2}, {1e-6:0, 3e-6:501, 1e-5:4}, {1e-6:0, 3e-6:4, 1e-4:1}):
            with self.assertRaises(ValueError):
                a.select_rate(counts)
        rows = [r for r in synthetic(self.refs) if r["block"] == "S2"]
        ids = self.refs[a.LI,32,2]["greedy"].keys()
        selected, decisions = a.select_tests(rows, ids)
        self.assertEqual(len(selected), 9)
        self.assertTrue(all(d["selected_lr"] == 1e-6 for d in decisions))
        loser = next(r for r in rows if r["lr"] == 3e-6)
        loser.update(outcome(ids, 0, 1))
        with self.assertRaises(ValueError):
            a.select_tests(rows, ids)

    def test_no_unadmitted_data_and_no_incomplete_grids(self):
        rows = synthetic(self.refs)
        for subset in (rows[:11], [rows[0]]*12):
            with self.assertRaises(ValueError):
                a.analyze(subset)
        gate = next(r for r in rows if r["model"] == a.LI and r["block"] == "S1" and r["n"] == 32)
        gate.update(outcome(gate["greedy"], 0, 4000))
        with self.assertRaises(ValueError):
            a.analyze(rows)

    def test_mixed_draw_directions_and_empty_box_denominators(self):
        rows = [r for r in synthetic(self.refs) if r["block"] == "S2"]
        ids = self.refs[a.LI,32,2]["greedy"].keys()
        for row in rows:
            if row["epochs"] == 16 and row["lr"] == 1e-6:
                row.update(outcome(ids, 499 if row["draw"] == a.c1.DRAWS[0] else 1000, 2500))
        with patch.object(a.c1, "REPLICATES", 48):
            result, verdict = a.s2_analysis(rows, ids)
            stats = a.paired(outcome(ids,0,0), outcome(ids,1,1))["accuracy_among_boxed"]
        self.assertFalse(verdict["S2-a"])
        self.assertGreater(result["repeat_minus_two"]["pooled"]["delta_pp"], 3)
        self.assertIsNone(stats["delta_pp"])
        self.assertIsNone(stats["lower95_pp"])
        self.assertEqual(stats["undefined_replicates"], 48)


if __name__ == "__main__":
    unittest.main()
