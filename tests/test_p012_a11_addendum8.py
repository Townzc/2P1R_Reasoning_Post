import contextlib
import io
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from experiments.p012 import a11_addendum8 as reg, a11_grid as grid
from operations.p012 import a11_addendum8_analysis as analysis, a11_addendum7_exec as entry


class NumericTests(unittest.TestCase):
    def setUp(self):
        self.cells = [a for a in reg.registered(grid.Arm) if a.group in ("m2", "e2")]

    def test_exact_scope(self):
        self.assertEqual(Counter(a.group for a in self.cells), {"m2": 16, "e2": 10})
        self.assertEqual(len({a.name for a in self.cells}), 26)
        want = {(m, "math", *s, r, 29) for m in ("llama_instruct", "qwen_instruct")
                for r in (1e-6, 3e-6) for s in ((512, 1, 2), (4096, 1, 2), (512, 8, 2), (512, 1, 16))}
        want.update((m, t, 512, 1, e, 1e-5 if m == "llama_base" else 3e-6, 17)
                    for m in ("llama_instruct", "qwen_instruct", "llama_base") for t in ("math", "gsm8k")
                    for e in (4, 8) if (m, t) != ("llama_base", "math"))
        self.assertEqual(want, {(a.model, a.task, a.p, a.k, a.e, a.lr, reg.seed_for(a)) for a in self.cells})

    def test_closed_seed_and_rate(self):
        for a in self.cells:
            seed = reg.seed_for(a)
            self.assertEqual(reg.disposition(a, seed), "train")
            for invalid, bad in ((a, 46-seed), (replace(a, lr=3e-5), seed), (replace(a, redraw=1), seed),
                                 (replace(a, task="logiqa"), seed), (replace(a, loss_curve=True), seed)):
                with self.assertRaises(ValueError):
                    reg.disposition(invalid, bad)
            if a.group == "m2":
                with self.assertRaises(ValueError):
                    reg.disposition(replace(a, lr=1e-5), 29)

    def test_direct_grid_refuses_unregistered_seeds_and_sampling(self):
        with patch("experiments.p012.a11_addendum6_run.dispatch", return_value=True) as dispatch:
            for a in self.cells:
                for flags in (["--seed", str(46-reg.seed_for(a))], ["--seed", str(reg.seed_for(a)), "--sampled"]):
                    with patch("sys.argv", ["grid", "check", a.name, *flags]), contextlib.redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit):
                            grid.main()
            dispatch.assert_not_called()

    def test_two_device_route(self):
        for a in self.cells:
            s = reg.seed_for(a)
            for phase in ("check", "greedy", "train"):
                cmd = entry.route(phase, a, s, 1, 1, 0, reg)
                self.assertEqual(entry.route(phase, a, s, 1, 1, 1, reg), cmd + ["--addendum7-device", "1"])
            with self.assertRaises(ValueError):
                entry.route("sampled", a, s, 1, 1, 1, reg)
            with self.assertRaises(ValueError):
                entry.route("check", a, s, 1, 1, 1)
            with patch.object(grid, "read", return_value={"device_index": 0}):
                with self.assertRaisesRegex(ValueError, "same physical"):
                    grid.evaluate(a, SimpleNamespace(seed=s, addendum7_device=1), Path("test"), {})

    def test_recipe_and_dose(self):
        for a in self.cells:
            seed = reg.seed_for(a)
            cell, config = grid.arm_recipe(a, grid.model_spec(a), seed)
            self.assertEqual(grid.grid_dose(cell)["expected_updates"], a.p*a.k*a.e//8)
            self.assertEqual((config["seed"], config["data_seed"], config["learning_rate"], config["num_train_epochs"]),
                             (seed, seed, a.lr, a.e))
            if a.group == "e2":
                self.assertEqual(reg.source_arm(a).e, 2)
                self.assertTrue(reg.recipe_source(a)["archive"].endswith("/L_evidence.zip"))

    def test_smoke_at_tolerance(self):
        self.assertTrue(reg.smoke(.5002, {"a": .5})["pass"])
        self.assertFalse(reg.smoke(.5003, {"a": .5, "b": .5003})["pass"])
        self.assertIsNone(reg.smoke(.5, {})["pass"])

    def test_m2_inclusive_counts_and_direction(self):
        order = list(range(5000))
        scores = {}
        for m in reg.MODELS:
            for lab in reg.SHAPES:
                for seed in (17, 29):
                    for r in (1e-6, 3e-6, 1e-5):
                        scores[m, lab, seed, r] = {i: i < (2346 if seed == 17 else 2446) for i in order}
        def view(*args):
            signs = {"L_minus_R": -4, "P_minus_L": 0, "P_minus_K8": 0, "P_minus_R": 4, "K8_minus_R": 4}
            return {"crossfit_contrasts": {k: {"delta_pp": v, "classification": "clear" if v else "equivalent"}
                                           for k, v in signs.items()}}
        with patch.object(analysis, "view", side_effect=view):
            result = analysis.m2(order, scores)
            self.assertEqual(result["within_2pp_out_of_16"], 16)
            self.assertEqual(result["predictions"], {f"M2-{k}": k not in "ad" for k in "abcdefgh"})
            for lab in reg.SHAPES:
                scores["qwen_instruct", lab, 29, 1e-6][2446] = True
            preds = analysis.m2(order, scores)["predictions"]
            self.assertFalse(preds["M2-g"])
            self.assertFalse(preds["M2-h"])

    def test_e2_strict_order_and_thresholds(self):
        ids = list(range(20))
        with patch.object(analysis, "contrast", return_value={}) as paired:
            for counts, expected in (((8, 7, 6, 5), True), ((8, 7, 7, 5), False), ((8, 7, 6, 7), False)):
                scores = {e: {q: q < n for q in ids} for e, n in zip(analysis.EPOCHS, counts)}
                row = analysis.ladder(ids, scores, 3e-6)
                self.assertEqual(row["strictly_decreasing"], expected)
                self.assertEqual(len(row["contrasts"]), 4)
            self.assertEqual(paired.call_count, 12)
        tables = {"math": {m: {"strictly_decreasing": True, "questions": 5000, "correct": {2: 875, 4: 800}}
                           for m in reg.MODELS},
                  "gsm8k": {m: {"questions": 1319, "correct": {2: 500, 4: 539, 8: 461}} for m in grid.MODEL_IDS
                            if m in {"llama_base", *reg.MODELS}}}
        tables["gsm8k"]["llama_base"]["correct"][8] = 460
        self.assertTrue(all(analysis.e2_predictions(tables)["predictions"].values()))
        tables["math"][reg.ANCHOR]["correct"][4] = 801
        tables["gsm8k"]["llama_base"]["correct"][4] = 540
        d = analysis.e2_predictions(tables)["predictions"]
        self.assertFalse(d["E2-c"])
        self.assertFalse(d["E2-g"])
