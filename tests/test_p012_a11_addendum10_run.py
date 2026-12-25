"""CPU checks for the frozen Addendum 10 adapter. No model or device is opened."""
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.p012 import a11_addendum10_run as run


class Adapter(unittest.TestCase):
    def test_all_fits_and_splits(self):
        requests = run.requests()
        self.assertEqual(len(requests), 39)
        for req in requests:
            self.assertEqual(req["steps"], req["n"]*req["epochs"]//8)
            cfg, _, n, digest = run.endpoint(req, "test")
            self.assertEqual(n, run.c1.COUNTS[req["task"]])
            self.assertEqual((cfg.protocol, cfg.n, cfg.max_tokens), ("omi2", 1, 4096))
            self.assertEqual(cfg.model, run.grid.MODEL_IDS[req["model"]])
            self.assertEqual(req["config"]["save_strategy"], "no")
            if req["block"] == "S1":
                self.assertIn(req["steps"], (32, 64, 128, 256))
                with self.assertRaises(ValueError):
                    run.endpoint(req, "validation")
            else:
                _, _, count, held = run.endpoint(req, "validation")
                self.assertEqual(count, 500)
                self.assertNotEqual(digest, held)

    def test_first_loss(self):
        req = run.requests()[0]
        loss = Decimal(str(req["first_loss"]))
        self.assertTrue(run.first_step(req, float(loss+Decimal("0.0002")))["passed"])
        for value in (float(loss+Decimal("0.00021")), float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                run.first_step(req, value)

    def test_numeric_format_is_not_the_box_metric(self):
        rows = [dict(id=str(i)) for i in range(3)]
        answers = [r"\boxed{abc}", r"\boxed{1} \boxed{incomplete", r"\boxed{2}"]
        raw = [dict(text=x, draw=0, id=str(i)) for i, x in enumerate(answers)]
        labels = [dict(id=str(i), draw=0, format_compliant=False, answer=answer, correct=i==2)
                  for i, answer in enumerate(("abc", None, "2"))]
        result = run.metrics("test", rows, raw, labels)
        self.assertEqual(result["boxed"], {"0":1,"1":0,"2":1})
        self.assertEqual(result["greedy"], {"0":0,"1":0,"2":1})
        labels[1]["answer"] = "1"
        with self.assertRaises(ValueError):
            run.metrics("test", rows, raw, labels)

    def test_prevent_test_until_validation_complete(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            rows = run.requests()[12:15]
            proof = run.decision(rows, {r["run_id"]: 42 for r in rows})
            self.assertEqual(proof["winner"], rows[0]["run_id"])
            for req in rows:
                path = run.path_for(root, req, "validation", 1)
                path.mkdir(parents=True)
                (path/"DONE.json").write_text("{}")
                (path/"RESULT.json").write_text(json.dumps(dict(val_correct=42)))
                if req != rows[-1]:
                    with self.assertRaises(ValueError):
                        run.authorize_test(root, rows[0])
                (path.parent/"SELECTION.json").write_text(json.dumps(proof))
            run.authorize_test(root, rows[0])
            with self.assertRaises(ValueError):
                run.authorize_test(root, rows[1])
            (path/"RESULT.json").write_text(json.dumps(dict(val_correct=43)))
            with self.assertRaises(ValueError):
                run.authorize_test(root, rows[0])

    def test_no_trimming_input_and_digest_drift(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            req = dict(run.requests()[0])
            path = root / req["data_file"]
            path.parent.mkdir(parents=True)
            raw = (b'{"problem":"x","solution":"y  "}\n')*req["n"]
            path.write_bytes(raw)
            req["data_sha256"] = run.sha256_file(path)
            self.assertEqual(run.stage_inputs(root, req)[1][0]["solution"], "y  ")
            path.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "bytes changed"):
                run.stage_inputs(root, req)


if __name__ == "__main__":
    unittest.main()
