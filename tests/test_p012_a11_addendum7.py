import contextlib
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.p012 import a11_addendum7 as reg, a11_grid as grid
from experiments.p012.a11_addendum6_run import dispatch
from operations.p012 import a11_addendum7_analysis as analysis, a11_addendum7_exec as entry
from operations.p012.a11_addendum7_evidence import label, load


class PacketATests(unittest.TestCase):
    def setUp(self):
        self.cells = [a for a in reg.registered(grid.Arm) if a.task == "gsm8k"]
        self.ids = [str(i) for i in range(100)]

    def vec(self, value):
        return {q: value for q in self.ids}

    def test_complete_seed_scope_and_cli(self):
        self.assertEqual(len(set(a.name for a in self.cells)), 38)
        self.assertEqual(sum(a.group == "h5" for a in self.cells), 24)
        self.assertEqual(sum(reg.samples(a) for a in self.cells), 30)
        with patch("experiments.p012.a11_addendum6_run.dispatch", return_value=True) as mocked:
            for a in self.cells:
                seed = 29 if a.group == "h5" else 17
                for s in (17, 29):
                    with patch("sys.argv", ["grid", "check", a.name, "--seed", str(s)]), contextlib.redirect_stderr(io.StringIO()):
                        if s == seed:
                            grid.main()
                            self.assertEqual(mocked.call_args.args[0], a)
                            self.assertIs(mocked.call_args.args[2], reg)
                        else:
                            with self.assertRaises(SystemExit):
                                grid.main()
                            with self.assertRaises(ValueError):
                                entry.route("train", a, s, 1, 1)
                if a.group == "t2":
                    with self.assertRaises(ValueError):
                        entry.route("sampled", a, seed, 1, 1)
                else:
                    self.assertIn("--sampled", entry.route("sampled", a, seed, 1, 1))
            self.assertEqual(mocked.call_count, 38)
        for change in ({"model": "llama_instruct"}, {"task": "math"}, {"lr": 3e-5}, {"redraw": 1}, {"k": 4}):
            with self.assertRaises(ValueError):
                reg.disposition(replace(self.cells[0], **change), 29)

    def test_first_loss_inclusive_tolerance_and_missing_references(self):
        self.assertIsNone(reg.smoke(.57, {})["pass"])
        self.assertTrue(reg.smoke(.5702, {"old": .57})["pass"])
        self.assertFalse(reg.smoke(.5702, {"old": .57, "other": .5699})["pass"])
        with self.assertRaises(ValueError):
            reg.smoke(float("nan"), {})

    def test_semantics_of_phase_guards(self):
        with patch.object(entry, "device_uuid", return_value="GPU-different"):
            with self.assertRaises(ValueError):
                entry.verify_device(0)
        from types import SimpleNamespace
        with self.assertRaises(ValueError):
            dispatch(self.cells[0], SimpleNamespace(seed=17), reg)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                reg.greedy_packet(self.cells[0], 29, grid.REPORT, Path(tmp))
            for p, k in reg.data.HASHES["gsm8k"]:
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    reg.data.file_spec(b"altered", "gsm8k", p, k)
            with self.assertRaises(ValueError):
                reg.data.relative_source("gsm8k", 4096, 8)

    def test_training_updates_and_original_recipe(self):
        rows = json.loads((reg.REVIEW_A / "CHECKS.json").read_bytes())["checks"]
        self.assertEqual([row["arm"] for row in rows], [a.name for a in self.cells])
        for a, row in zip(self.cells, rows):
            t = row["training"]
            self.assertEqual(t["data"]["sha256"], reg.data.HASHES[a.task][a.p, a.k])
            self.assertEqual(t["dose"]["expected_updates"], a.p*a.k*a.e//8)
            self.assertEqual(t["config"], grid.arm_recipe(a, grid.model_spec(a), row["seed"])[1])
            self.assertLessEqual(set(t["actual_differences"]), {"data_seed", "seed", "learning_rate"})
            self.assertEqual(row["questions"], 1319)
            if reg.samples(a):
                s = row["sampling_configuration"]
                self.assertEqual((s["temperature"], s["top_p"], s["n"], s["seed"]), (0.7, 1.0, 8, 17))

    def test_complete_h5_direction_and_scope(self):
        g, s = {}, {}
        levels = {"L": .5, "R": .49, "P": .6, "K8": .55}
        for a in self.cells:
            if a.group != "h5":
                continue
            coord = a.model, label(a)
            y = levels[label(a)]
            if a.model == "qwen_instruct" and label(a) == "K8":
                y = .70
            for seed in (17, 29):
                g[*coord, seed, a.lr] = self.vec(y)
            s[*coord, 29, a.lr] = self.vec(y-.01)
            g[*coord, 17, 3e-5] = self.vec(.99)
        result = analysis.h5(self.ids, {"greedy": g, "sampled": s})
        self.assertEqual(result["same_best_out_of_8"], 8)
        self.assertEqual(result["sampled_lower_out_of_24"], 24)
        self.assertEqual(result["models"]["qwen_instruct"]["best_by_seed"]["K8"], {17: 1e-6, 29: 1e-6})
        self.assertEqual(result["predictions"], dict(zip(
            ("H5-" + c for c in "abcdefghijkl"),
            [True, True, False, False, True, True, True, True, True, False, True, True])))
        reverse = result["models"]["qwen_instruct"]["greedy"]["crossfit_contrasts"]["P_minus_K8"]
        self.assertEqual(reverse["classification"], "clear")
        self.assertFalse(analysis.positive(reverse))
        self.assertFalse(analysis.unresolved(reverse))

    def test_f1_six_frozen_targets_and_sampled_interval_without_three_point_floor(self):
        samples, greedy = {}, {}
        for a in self.cells:
            if a.group == "f1":
                coord = a.model, label(a), 17, a.lr
                greedy[coord] = self.vec(analysis.FROZEN_F1[a.p, a.k, a.e][0]/100)
                samples[coord] = self.vec(.51)
        samples[reg.ANCHOR, "P", 17, 3e-6] = self.vec(.5)
        r = analysis.f1(self.ids, {"greedy": greedy, "sampled": samples})
        self.assertEqual(len(r["predictions"]), 5)
        self.assertTrue(all(r["predictions"].values()))
        self.assertAlmostEqual(r["rmse_pp"]["formula"], 0)
        self.assertAlmostEqual(r["sampled_4096_4_minus_P"]["delta_pp"], 1)
        for item in r["cells"].values():
            self.assertLess(abs(item["formula_from_coefficients_pct"]-item["frozen_predictions_pct"]["formula"]), .01)
        greedy[reg.ANCHOR, "p4096_k1_e1", 17, 3e-6] = self.vec(.40)
        p = analysis.f1(self.ids, {"greedy": greedy, "sampled": samples})["predictions"]
        self.assertTrue(p["F1-a"])
        self.assertFalse(p["F1-b"])

    def test_t2_both_anchors_use_only_two_rates_and_point_tie_passes(self):
        g = {}
        for model in reg.OTHERS:
            for lab in ("P", "K8", "S2", "S4"):
                for lr in (3e-6, 1e-5):
                    g[model, lab, 17, lr] = self.vec(.6 if lab in {"P", "S2"} else .5)
                g[model, lab, 17, 1e-6] = self.vec(.98)
        result = analysis.t2(self.ids, {"greedy": g})
        self.assertEqual(result["predictions"], {"T2-"+c: True for c in "abcd"})
        for view in result["models"].values():
            self.assertTrue(all(x["common_rates"] == [3e-6, 1e-5] for x in view["arms"].values()))

    def test_pending_and_invalidated_rows_are_excluded(self):
        a = self.cells[0]
        for status in ("pending_review", "invalidated"):
            row = {reg.key(a, 29): {"status": status}}
            with patch("operations.p012.a11_addendum7_evidence.historical",
                       return_value=(self.ids, {"greedy": self.vec(.5)}, {})):
                _, scores, _ = load("h5", grid.REPORT, {"endpoints": row}, Path("."))
            self.assertFalse(scores["sampled"])
            self.assertFalse(any(c[2] == 29 for c in scores["greedy"]))
