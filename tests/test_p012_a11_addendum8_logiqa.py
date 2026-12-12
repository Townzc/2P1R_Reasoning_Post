import contextlib
from dataclasses import replace
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from experiments.p012 import a11_l2 as reg, a11_logiqa as b3
from operations.p012 import a11_addendum8_logiqa_analysis as analysis
from operations.p012.a11_addendum7_b4_exec import cell_args


def sample(finished=1300, valid=1240, correct=472, peak=558):
    result = []
    for i in range(1572):
        letter = "A" if i < peak else "BCD"[i % 3]
        gold = letter if i < correct else ("B" if letter == "A" else "A")
        category = "length_limit" if i >= finished else "valid_box" if i < valid else "unresolved"
        result.append({"id": f"logiqa/test/{i:05d}", "draw": 0, "gold": gold,
                       "strict_prediction": letter if category == "valid_box" else None,
                       "recognized_letter": None, "recognition_category": category,
                       "output_tokens": 4096 if category == "length_limit" else 10})
    return result


class LogiQATests(unittest.TestCase):
    def test_scope(self):
        cells = list(reg.registered())
        self.assertEqual(len(cells), 20)
        self.assertEqual(len({c.train_dir for c in cells}), 20)
        self.assertEqual({(c.arm, c.rate, c.seed) for c in cells if c.family == "llama3"},
                         {(a, r, s) for a in ("L", "P", "R") for r in (3e-6, 1e-5, 3e-5) for s in (17, 29)})
        self.assertEqual({(c.arm, c.rate, c.seed) for c in cells if c.family == "qwen"},
                         {("E4", 1e-5, 17), ("E8", 1e-5, 17)})
        for args in (("S4", 3e-6, 17), ("L", 1e-6, 17), ("E4", 1e-5, 29), ("E8", 3e-5, 17), ("P", 1e-5, 42)):
            with self.assertRaises(ValueError):
                reg.Cell(*args)

    def test_route_and_recipe(self):
        for c in reg.registered():
            self.assertEqual(replace(c, device=0).check(), dict(c.check(), physical_index=0))
            self.assertEqual(c.check()["config"]["cutoff_len"], 4352)
            self.assertEqual(c.check()["config"]["template"], c.family)
            self.assertEqual(c.check()["config"]["model_name_or_path"], b3.MODELS[c.family])
            self.assertIn("--addendum8", cell_args(c))
            if c.family == "qwen":
                self.assertEqual(set(c.check()["actual_differences"]), {"num_train_epochs"})
            else:
                self.assertEqual(c.check()["dose"], b3.grid_dose(b3.ARMS[c.arm][0]))

    def test_reject_wrong_family_and_legacy_entry(self):
        for c in (reg.Cell("L", 1e-5, 17), reg.Cell("E4", 1e-5, 17)):
            args = cell_args(c)
            other = "qwen" if c.family == "llama3" else "llama3"
            with patch("sys.argv", ["main", "check", other, *args]), self.assertRaises(ValueError):
                b3.main()
            with patch("sys.argv", ["main", "check", c.family, *args[1:]]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    b3.main()

    def test_screen_exception_is_l2_only(self):
        with patch.object(b3, "read", return_value={}), patch.object(b3, "read_examples", side_effect=LookupError):
            with self.assertRaises(ValueError):
                b3.full_sft(Path("."), "llama3", "L")
            with self.assertRaises(ValueError):
                b3.full_sft(Path("."), "qwen", "E4", reg.Cell("E4", 1e-5, 17))
            with patch.object(b3, "execution_commit", return_value="f"*40), self.assertRaises(LookupError):
                b3.full_sft(Path("."), "llama3", "L", reg.Cell("L", 1e-5, 17))

    def test_gate_uses_valid_finished_only(self):
        g = reg.gate(sample())
        self.assertTrue(g["continue"])
        self.assertEqual(g["strict_correct"], 472)
        self.assertEqual(g["valid_letters"]["A"], 558)
        self.assertTrue(reg.gate(sample(valid=1235, peak=555))["continue"])
        self.assertTrue(reg.gate(sample(finished=1258, valid=1240))["continue"])
        for kwargs in ({"correct": 471}, {"peak": 559}, {"finished": 1257}, {"valid": 1234, "peak": 555},
                       {"finished": 0, "valid": 0}):
            self.assertFalse(reg.gate(sample(**kwargs))["continue"])
        with self.assertRaises(ValueError):
            reg.gate(sample()[:-1])

    def test_failed_gate_and_exempt_e2(self):
        with patch.object(reg, "completed", return_value=None), patch.object(b3, "choice_rows", return_value=sample(0, 0)):
            for c in reg.registered():
                if c.block in ("l2_1", "e2_logiqa"):
                    reg.trigger(c, Path("."), "f"*40)
                else:
                    with self.assertRaises(ValueError):
                        reg.trigger(c, Path("."), "f"*40)

    def test_l2_4_selection(self):
        self.assertEqual(reg.second_rate({3e-6: 1, 1e-5: 4, 3e-5: 4}), 1e-5)
        self.assertEqual(reg.second_rate({3e-6: 4, 1e-5: 4, 3e-5: 4}), 3e-6)
        for bad in ({1e-5: 1}, {3e-6: 0, 1e-5: 0, 3e-5: 1573}):
            with self.assertRaises(ValueError):
                reg.second_rate(bad)
        d = {("P", 17, r): {"scores": {"strict_correct": 500}} for r in reg.RATES}
        with self.assertRaises(ValueError):
            analysis.rate_choices({**d, ("P", 29, 1e-5): {}})

    def test_no_unfinished_credit_or_extra_fields(self):
        rows = sample(0, 0)
        for row in rows:
            row["strict_prediction"] = row["gold"]
        def payload():
            return b"\n".join(json.dumps(x).encode() for x in rows)
        stats = analysis.old.b3.checked_rows(payload())[0]
        self.assertEqual((stats["strict_correct"], stats["tolerant_correct"]), (0, 0))
        self.assertIsNone(stats["strict_accuracy_pct_among_finished"])
        rows[0]["text"] = "forbidden"
        with self.assertRaises(ValueError):
            analysis.old.b3.checked_rows(payload())

    def test_failed_gate_leaves_six_unadjudicated(self):
        d = {k: v for k, v in analysis.old.baseline().items() if k in (("L", 17, 1e-5), ("P", 17, 1e-5))}
        d["P", 17, 1e-5]["gate"] = reg.gate(sample(correct=471))
        result = analysis.l2(d)
        self.assertEqual(result["predictions"], {"L2-0": False})
        self.assertEqual(len(result["not_adjudicated"]), 6)
        with self.assertRaises(ValueError):
            analysis.l2({**d, ("P", 17, 3e-6): d["P", 17, 1e-5]})
