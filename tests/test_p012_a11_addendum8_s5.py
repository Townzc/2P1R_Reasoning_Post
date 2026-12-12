from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from experiments.p012 import a11_s5 as s5, a11_grid as grid, a11_addendum8 as reg
from operations.p012 import a11_addendum8_s5_analysis as analysis, a11_addendum7_exec as entry


class ScaleTests(unittest.TestCase):
    def setUp(self):
        self.cells = list(s5.registered(grid.Arm))
        self.pilot = grid.Arm("s5", s5.LARGE, "gsm8k", 4096, lr=3e-6)

    def test_scope_and_routes(self):
        self.assertEqual(len({a.name for a in self.cells}), 30)
        self.assertEqual(Counter(reg.disposition(a, 17) for a in self.cells),
                         {"untuned": 2, "train": 20, "conditional": 8})
        for a in self.cells:
            self.assertEqual(a.family, "qwen")
            self.assertEqual(reg.samples(a), bool(a.p))
            with self.assertRaises(ValueError):
                reg.disposition(a, 29)
            for phase in ("train", "greedy", "sampled"):
                if not a.p and phase != "greedy":
                    with self.assertRaises(ValueError):
                        entry.route(phase, a, 17, 1, 1, 1, reg)
                else:
                    one = entry.route(phase, a, 17, 1, 1, 1, reg)
                    self.assertIn("--addendum7-device", one)
                    self.assertEqual("--sampled" in one, phase == "sampled")
        for bad in (replace(self.pilot, model="qwen_instruct"), replace(self.pilot, task="math"),
                    replace(self.pilot, lr=3e-5), replace(self.pilot, p=512, lr=3e-7)):
            with self.assertRaises(ValueError):
                reg.disposition(bad, 17)

    def test_strict_boundaries_and_slow_grid(self):
        cases = ((s5.SMALL, 1e-5, 3e-5), (s5.LARGE, 1e-6, 3e-7))
        for m, edge, extra in cases:
            counts = {r: 20 for r in s5.RATES}
            self.assertIsNone(s5.boundary(m, "P", counts))
            counts[edge] += 1
            for lab in ("P", "R"):
                self.assertEqual(s5.boundary(m, lab, counts), extra)
            for lab in ("K8", "L"):
                self.assertIsNone(s5.boundary(m, lab, counts))
            with self.assertRaises(ValueError):
                s5.boundary(m, "P", {3e-6: 1, 1e-6: 2})
        self.assertIsNone(s5.boundary(s5.LARGE, "P", {3e-6: 1, 1e-6: 2}, True))

    def test_timing_and_scoring(self):
        self.assertFalse(s5.time_rule(1800, 400, 800)["two_rates_only"])
        self.assertTrue(s5.time_rule(1800, 400, 800.001)["two_rates_only"])
        for bad in (0, -1, float("nan"), float("inf"), "1"):
            with self.assertRaises(ValueError):
                s5.time_rule(100, 200, bad)
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            greedy, sampled = base / "g.zip", base / "s.zip"
            timing = {"success": True, "code_commit": "a"*40, "device_index": 1, "wall_seconds": 1800}
            pilot = {"arm": self.pilot.name, "git": {"git_head": "a"*40}, "generation": timing}
            with ZipFile(greedy, "w") as z:
                z.writestr("RESULTS.json", json.dumps(dict(pilot, train=timing, evaluation_wall_seconds_including_scoring=400)))
                z.writestr("training/TIMING.json", json.dumps(timing))
                z.writestr("training/MANIFEST.json", json.dumps({"run_id": "same"}))
            for index in (1, 0):
                with ZipFile(sampled, "w") as z:
                    z.writestr("RESULTS.json", json.dumps(dict(pilot, generation=dict(timing, device_index=index),
                               responses=10552, evaluation_wall_seconds_including_scoring=801)))
                    z.writestr("evaluation/SOURCE_CHECKPOINT.json", json.dumps({"training_run_id": "same"}))
                if index == 1:
                    self.assertTrue(s5.trial_timing(greedy, sampled, self.pilot, "a"*40)["two_rates_only"])
                else:
                    with self.assertRaises(ValueError):
                        s5.trial_timing(greedy, sampled, self.pilot, "a"*40)

    def test_time_gate_and_conditional_grid(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            for a in self.cells:
                if a.model != s5.LARGE:
                    continue
                needs = bool(a.p and a != self.pilot and (a.lr in (1e-5, 3e-7) or a.p*a.k*a.e//8 == 1024))
                if needs:
                    with self.assertRaises(ValueError):
                        reg.check_condition(a, d, d, None, None, "a"*40)
                else:
                    reg.check_condition(a, d, d, None, None, "a"*40)

    def test_same_device_for_all_three_phases(self):
        for device in (0, 1):
            launch = Mock()
            with patch.object(s5, "read", return_value={"device_index": device}):
                route = s5.sample_launcher(device, Path("t"), Path("g"), launch)
                route("work", "generation", ["generate"], 0, "GPU-1")
                launch.assert_called_once_with("work", "generation", ["generate"], device, f"GPU-{device+1}")
                with self.assertRaises(ValueError):
                    s5.sample_launcher(1-device, Path("t"), Path("g"), launch)
            with patch.object(s5, "read", side_effect=[{"device_index": device}, {"device_index": 1-device}]):
                with self.assertRaises(ValueError):
                    s5.sample_launcher(device, Path("t"), Path("g"), launch)

    def test_storage_reserve(self):
        a, b = Mock(), Mock()
        a.stat.return_value.st_dev, b.stat.return_value.st_dev = 1, 2
        with patch.object(s5.shutil, "disk_usage", return_value=Mock(free=15*2**30)):
            self.assertEqual(s5.check_space(s5.LARGE, a, b)["training_required_bytes"], 15*2**30)
            b.stat.return_value.st_dev = 1
            with self.assertRaises(ValueError):
                s5.check_space(s5.LARGE, a, b)

    def test_predictions_use_signed_effects_and_strict_comparisons(self):
        def model(delta, base):
            effects = {k: {"classification": "threshold_met" if abs(d) >= 3 else "below_threshold", "delta_pp": d}
                       for k, d in (("P_minus_L", delta), ("P_minus_R", 5), ("K8_minus_R", 4), ("L_minus_R", 0))}
            arms = {a: {"full_test_upper_bound": {"selected_on_all": 3e-6}} for a in reg.SHAPES}
            return {"greedy": {"crossfit_contrasts": effects, "arms": arms},
                    "sampled": {"crossfit_contrasts": dict(effects)}, "untuned_greedy_pct": base}
        data = {s5.SMALL: model(8, 44), "qwen_instruct": model(6, 50), s5.LARGE: model(2, 66)}
        self.assertTrue(all(analysis.predictions(data).values()))
        data[s5.SMALL] = model(6, 45)
        data[s5.LARGE]["sampled"]["crossfit_contrasts"]["P_minus_R"] = {"classification": "threshold_met", "delta_pp": -4}
        self.assertEqual({k for k, v in analysis.predictions(data).items() if not v}, {"S5-g", "S5-i", "S5-j"})
