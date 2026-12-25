"""Offline C1 evidence and coverage checks. No real file is modified."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum9_closeout as audit

BASE = audit.B.parent/"amendment11_addendum9_results_v1"
SOURCE = "a11_c1_det_qwen_instruct_gsm8k_20261203_r_lr1em05_s17_v1"
NAME = SOURCE+"_step128"


class Closeout(unittest.TestCase):
    def test_real_endpoint(self):
        rec = audit.verify_endpoint(BASE, NAME)
        self.assertTrue(rec["passed"])
        self.assertEqual(rec["source"], SOURCE)
        self.assertEqual((rec["responses"], rec["val_correct"], rec["retired_bytes"]), (1819,353,6174895424))

    def test_archive_and_row_tampering(self):
        original = audit.read
        for folder in ("rows", "evidence"):
            def corrupt(path):
                data = original(path)
                return data+b" " if BASE/folder in path.parents else data
            with patch.object(audit, "read", side_effect=corrupt), self.assertRaisesRegex(ValueError, "binding"):
                audit.verify_endpoint(BASE, NAME)

    def test_wrong_receipt(self):
        original = audit.read

        def corrupt(path):
            data = original(path)
            if BASE/"retirements" in path.parents:
                wrong = dict(json.loads(data), retired_bytes=1)
                return json.dumps(wrong).encode()
            return data

        with patch.object(audit, "read", side_effect=corrupt), self.assertRaisesRegex(ValueError, "Retirement"):
            audit.verify_endpoint(BASE, NAME)

    def test_incomplete_queue(self):
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "Missing"):
            audit.verify_results(Path(tmp))

    def test_expected_grid_with_one_boundary_extension(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"decisions").mkdir()
            observed = {}
            for task, rates in audit.RATES.items():
                for model in audit.MODELS:
                    for arm, epochs in audit.EPOCHS.items():
                        extra = 3e-7 if (task,model,arm)==("gsm8k","qwen_instruct","R") else None
                        counts = dict(zip(rates, [300 if extra else 299,300,280]))
                        decision = dict(task=task, model=model, cell=arm, draw=20261203, extra_lr=extra,
                                        validation_correct=counts)
                        data = json.dumps(decision).encode()
                        (root/"decisions"/f"{task}_{model}_{arm}.json").write_bytes(data)
                        for d in audit.DRAWS:
                            for lr in rates + ((extra,) if extra else ()):
                                for epoch in epochs:
                                    observed[task,model,d,arm,lr,epoch] = dict(
                                        val_correct=counts.get(lr,250) if epoch==epochs[-1] else 400,
                                        boundary_sha256=audit.digest(data) if lr==extra else None)
            self.assertEqual(len(audit.expected_grid(root, observed)), 264)
            key = "gsm8k","qwen_instruct",20261205,"R",3e-7,4
            row = observed.pop(key)
            with self.assertRaisesRegex(ValueError, "Missing registered"):
                audit.expected_grid(root, observed)
            observed[key] = row
            observed["gsm8k","qwen_instruct",20261203,"R",1e-6,16]["val_correct"] = 299
            with self.assertRaisesRegex(ValueError, "Decision mismatch"):
                audit.expected_grid(root, observed)
