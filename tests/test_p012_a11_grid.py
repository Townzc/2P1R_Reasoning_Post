import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import json
import tempfile

from experiments.p012 import a11_grid as grid
from experiments.p012.training_config import CELLS, CONFIG_CELLS, training_config, grid_dose


class Amendment11Tests(unittest.TestCase):
    def test_shapes_do_not_expand_the_historic_pool(self):
        self.assertLessEqual(max(s[0] for s in CELLS.values()), 4096)
        for arm in grid.arms().values():
            if not arm.p:
                continue
            cell = grid.SHAPES[arm.p, arm.k, arm.e]
            conf = training_config("model", "revision", arm.family, "a11", "in", "out", 17, cell)
            self.assertEqual(grid_dose(cell)["expected_updates"], arm.p * arm.k * arm.e // 8)
            self.assertGreaterEqual(conf["max_samples"], arm.p * arm.k)
            self.assertEqual(CONFIG_CELLS[cell], (arm.p, arm.k, arm.e))

    def test_b1_evaluation_preserves_r1_protocol_and_full_input(self):
        for model in ("llama_instruct", "qwen_instruct"):
            a = grid.Arm("b1", model, "math")
            cfg, raw = grid.eval_request(a, None, grid.REPORT)
            rows = [json.loads(x) for x in raw.split(b"\n") if x]
            self.assertEqual(len(rows), 5000)
            self.assertEqual(sum(r["math500_id"] is not None for r in rows), 500)
            self.assertEqual(
                (cfg["protocol"], cfg["max_tokens"], cfg["batch_size"]), ("li_release_math500", 16384, 1024)
            )
            self.assertEqual(
                (cfg["template_family"], cfg["chat_template_file"], cfg["stop_strings"]),
                (a.family, None, ["Problem:"]),
            )

    def test_token_weighting_and_epoch_completeness(self):
        w = {
            "train_t1": {"group": "train", "target_tokens": 2},
            "train_t4": {"group": "train", "target_tokens": 4},
            "held_t3": {"group": "held", "target_tokens": 3},
        }
        vals = {"eval_train_t1_loss": 1.0, "eval_train_t4_loss": 4.0, "eval_held_t3_loss": 2.0}
        history = [{"step": step, **vals} for step in range(0, 1025, 64)]
        result = grid.losses({"log_history": history}, w)
        self.assertEqual(len(result), 17)
        self.assertEqual(result[0]["train_nll_per_target_token"], 3.0)
        self.assertEqual(result[-1]["held_nll_per_target_token"], 2.0)
        with self.assertRaises(ValueError):
            grid.losses({"log_history": history[1:]}, w)

    def test_d_admission_binds_stats_and_file(self):
        a = grid.Arm("d_g1", "llama_base", "gsm8k", 512)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / "d0_v1" / a.task
            folder.mkdir(parents=True)
            data = folder / a.datafile
            data.write_text("fixture")
            entry = {"sha256": grid.sha256_file(data), "rows": 512}
            receipt = folder.parent / "STATS.json"
            receipt.write_text(
                json.dumps(
                    {"tasks": {a.task: {"trainable": True, "top": 32768, "files": {a.datafile: entry}}}}
                )
            )
            h = grid.sha256_file(receipt)
            self.assertEqual(grid.dataspec(a, base, h), (data, entry))
            for invalid in (None, "0" * 64):
                with self.assertRaises(ValueError):
                    grid.dataspec(a, base, invalid)
            with self.assertRaises(ValueError):
                grid.dataspec(replace(a, p=65536), base, h)
            data.write_text("changed")
            with self.assertRaises(ValueError):
                grid.dataspec(a, base, h)

    def test_clean_git_commit_is_required(self):
        with (
            patch.object(grid, "execution_commit", return_value="a" * 40),
            patch.object(grid.subprocess, "check_output", side_effect=["b" * 40, ""]),
        ):
            with self.assertRaises(ValueError):
                grid.provenance()
