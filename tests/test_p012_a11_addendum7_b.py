from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from experiments.p012 import a11_addendum7 as reg, a11_grid as grid, a11_b4 as b4
from operations.p012 import a11_addendum7_analysis as numeric, a11_addendum7_b4_analysis as logiqa
from operations.p012 import a11_addendum7_b4_exec as b4_exec, a11_addendum7_exec as entry
from operations.p012.a11_addendum6_analysis import fit
from operations.p012.a11_addendum7_evidence import load


class PacketBTests(unittest.TestCase):
    def test_m1_scope_and_b0_immutability(self):
        cells = [a for a in reg.registered(grid.Arm) if a.group == "m1"]
        self.assertEqual(Counter(reg.disposition(a,17) for a in cells), {"train":22,"reuse_b0":2,"conditional":8})
        for a in cells:
            self.assertEqual(a.device, 0)
            with self.assertRaises(ValueError):
                entry.route("train", a, 29, 1, 1)
            with self.assertRaises(ValueError):
                entry.route("sampled", a, 17, 1, 1)
            if reg.historical(a, 17):
                self.assertEqual((a.model, a.task, a.lr, a.k, a.e), ("qwen_instruct", "math", 1e-5, 1, 2))
                self.assertIn(a.p, (512, 4096))
                for phase in ("train", "greedy"):
                    with self.assertRaises(ValueError):
                        entry.route(phase, a, 17, 1, 1)
        with self.assertRaises(ValueError):
            reg.disposition(replace(cells[0], lr=3e-7), 17)
        with self.assertRaises(ValueError):
            reg.disposition(replace(cells[0], model="llama_base"), 17)

    def test_m1_strict_max_and_incomplete_counts(self):
        for a, b, c, trigger in [(2100, 2100, 2101, True), (2200, 2100, 2200, False),
                                  (2100, 2300, 2200, False), (2100, 2200, 2200, False)]:
            self.assertEqual(reg.upper_open({1e-6:a, 3e-6:b, 1e-5:c}), trigger)
        for bad in ({}, {1e-6:100, 3e-6:200, 1e-5:5001}):
            with self.assertRaises(ValueError):
                reg.upper_open(bad)
        for p, k in reg.m1.HASHES:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                reg.m1.file_spec(b"x","math",p,k)

    def test_m1_archive_reuse(self):
        order, scores, info = load("m1", grid.REPORT)
        self.assertEqual((len(order), len(info), len(scores["sampled"])), (5000, 2, 0))
        self.assertEqual({k[1]:sum(v.values()) for k,v in scores["greedy"].items()}, {"L":2158,"P":2174})

    def test_m1_frozen_thresholds_and_conditional_rates(self):
        order = list(range(5000))
        data = {}
        for m in (reg.ANCHOR, "qwen_instruct"):
            for arm in reg.SHAPES:
                for r in reg.RATES:
                    count = 2400 if arm in {"L","P"} else 2150
                    if arm == "R" and r == 3e-6:
                        count += 200
                    if m == "qwen_instruct" and arm == "K8" and r == 1e-5:
                        count = 2446
                    data[m,arm,17,r] = {q:q<count for q in order}
        def simple(inputs, order):
            return {"arms": {lab:fit(t,order)[-1] for lab,t in inputs.items()},
                    "crossfit_contrasts": {pair:{"classification":"below_threshold","delta_pp":0}
                                           for pair in ("P_minus_L","L_minus_R","P_minus_R")}}
        with patch.object(numeric, "compare_tables", simple):
            with self.assertRaises(KeyError):
                numeric.m1(order, {"greedy":data})
            extra = "qwen_instruct","K8",17,3e-5
            data[extra] = {q:q<2300 for q in order}
            out = numeric.m1(order, {"greedy":data})
            self.assertEqual(len(out["predictions"]), 8)
            for name in ("M1-a", "M1-e", "M1-g", "M1-h"):
                self.assertTrue(out["predictions"][name])
            data[extra] = {q:q<2447 for q in order}
            self.assertFalse(numeric.m1(order, {"greedy":data})["predictions"]["M1-e"])
            data[reg.ANCHOR,"P",17,3e-5] = data[extra]
            with self.assertRaisesRegex(ValueError, "Untriggered"):
                numeric.m1(order, {"greedy":data})

    def test_b4_candidates_devices_and_seed_gate(self):
        cells = list(b4.registered())
        self.assertEqual(Counter(c.block for c in cells), {"b4_1":6, "b4_2":2, "b4_3":3, "b4_4":9})
        self.assertEqual(len({c.train_dir for c in cells}), 20)
        self.assertEqual([(c.arm, c.rate) for c in cells[:6]], [(a, r) for r in (3e-6,1e-6) for a in ("L","P","R")])
        for arm, rate, seed in [("L",1e-5,17),("S4",3e-5,17),("S4",3e-6,29),("S2",1e-6,17),("P",3e-7,29),
                                ("L",1e-6,42),("R",1e-4,17),("base",3e-6,17)]:
            with self.assertRaises(ValueError):
                b4.Cell(arm,rate,seed)
        for c in cells:
            self.assertEqual(replace(c,device=0).train_dir, c.train_dir)
            self.assertNotEqual(replace(c,eval_attempt=2).result_dir, c.result_dir)
            self.assertEqual(c.check()["dose"]["expected_updates"],128 if c.arm=="L" else 1024)
            self.assertEqual(c.check()["config"]["cutoff_len"],4352)
            self.assertIn("--learning-rate", b4_exec.cell_args(c))
            self.assertLessEqual(c.check()["actual_differences"].keys(), {"seed","data_seed","learning_rate"})
        with patch.object(entry, "device_uuid", side_effect=lambda index:entry.DEVICES[1-index]):
            for i in (0,1):
                with self.assertRaises(ValueError):
                    entry.verify_device(i)

    def test_b4_4_tie_low_and_no_trigger_at_1e_5(self):
        counts = {1e-6:700, 3e-6:710, 1e-5:720, 3e-5:720}
        self.assertIsNone(b4.second_rate(counts))
        self.assertEqual(b4.second_rate({**counts, 3e-6:720}), 3e-6)
        self.assertEqual(b4.second_rate({**counts, 3e-5:721}), 3e-5)
        with self.assertRaises(ValueError):
            b4.second_rate({1e-6:720,1e-5:750})
        data = logiqa.baseline()
        data["P",29,3e-6] = data["P",29,1e-5]
        with self.assertRaises(ValueError):
            logiqa.triggers(data)

    def test_b4_seed_common_candidates_and_privacy(self):
        data = logiqa.baseline()
        for c in b4.registered():
            if c.seed == 17 or c.rate == 1e-6:
                data[c.arm,c.seed,c.rate] = data[c.arm,c.seed,1e-5]
        self.assertTrue(all(d["selected_seed29_rate"] == 1e-6 for d in logiqa.triggers(data).values()))
        inputs = {s:{r:v["labels"]["strict"] for (a,t,r),v in data.items() if a == "L" and t == s} for s in (17,29)}
        self.assertEqual(fit(inputs,logiqa.order_of(data))[2]["common_rates"], [1e-6,1e-5])
        with self.assertRaises(ValueError):
            logiqa.b3.checked_rows(json.dumps({"text":"forbidden", "recognition_category":"valid_box",
                                               "output_tokens":3}).encode())
        data["P",29,3e-6] = data["P",29,1e-5]
        with self.assertRaisesRegex(ValueError, "Untriggered"):
            logiqa.triggers(data)

    def test_b4_decisions_including_strict_token_and_correct_counts(self):
        data = logiqa.baseline()
        for c in b4.registered():
            if c.seed == 17:
                data[c.arm,17,c.rate] = {"scores": {"strict_correct": 713, "length_limit": 131}}
        strict = {"arms": {a:{"full_test_upper_bound":{"selected_on_all":3e-6}} for a in logiqa.ARMS},
                  "crossfit_contrasts":{a+"_minus_"+b:{"delta_pp":-4, "classification":"threshold_met"}
                                        for a,b in (*logiqa.PAIRS,("S4","P"))}}
        self.assertEqual(logiqa.decisions(data,strict), dict(zip(
            ("B4-"+c for c in "abcdefg"),[True,False,False,False,False,True,True])))
        data["L",17,3e-6]["scores"]["length_limit"] = 132
        data["P",17,3e-5]["scores"]["strict_correct"] = 714
        self.assertFalse(logiqa.decisions(data,strict)["B4-f"])
        self.assertFalse(logiqa.decisions(data,strict)["B4-g"])
