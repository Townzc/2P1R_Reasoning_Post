"""Check the scheduler without models, credentials or network."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import json
from operations.p012 import a11_addendum9_queue as q


class Queue(unittest.TestCase):
    def test_all_core(self):
        rows = [r for t,m in q.ORDER for d in q.tr.DRAWS for r in q.base_grid(t,m,d)]
        self.assertEqual(len(set(rows)),144)
        self.assertEqual(rows[0], q.tr.FIRST)
        self.assertEqual(set(rows), {r for r in q.tr.registered() if r[-1] in q.tr.RATES[r[1]]})

    def test_first_group_only_and_all_branches(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"decisions").mkdir()
            (root/"CONTROL_PASS.json").write_text(json.dumps({"code_commit":"f"*40,"pass":True}))
            for winner in (0,1,2):
                fits = []
                def fake(item, trigger=None):
                    fits.append(item)
                    m,t,d,a,lr = item
                    rates = q.tr.RATES[t]
                    if trigger:
                        proof = q.tr.read(trigger)
                        self.assertEqual(lr, proof["extra_lr"])
                        self.assertEqual(proof["draw"], q.tr.DRAWS[0])
                    return dict(model=m,task=t,draw=d,arm=a,lr=lr,epoch=16 if a=="R" else 2,
                                val_correct=100+int(rates[winner]==lr)), 600
                calls=[]
                with patch.object(q,"ROOT",root), patch.object(q.gate,"check"), patch.object(q,"fit",fake), \
                     patch.object(q,"evaluate",side_effect=lambda req:calls.append(req)), \
                     patch.object(q,"announce"),patch.object(q,"execution_commit",return_value="f"*40):
                    q.run_queue()
                self.assertEqual(len(calls),4)
                self.assertEqual(len(fits),144 if winner==1 else 192)
                self.assertEqual(len(set(fits)),len(fits))
                for p in (root/"decisions").glob("*.json"):
                    p.unlink()

    def test_forecast(self):
        self.assertAlmostEqual(q.forecast(3.2*3600)["projected_gpu_hours"],47.9)
        self.assertTrue(q.forecast(4.1*3600)["above_prior_threshold"])
        self.assertFalse(q.forecast(4.1*3600)["stop"])
        self.assertIsNone(q.forecast(4.1*3600)["limit"])

    def test_no_science_retry(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            log=root/"log"
            log.write_text("CUDA out of memory")
            self.assertTrue(q.retryable(root, log))
            (root/"SCIENTIFIC_FAILURE.json").touch()
            with self.assertRaises(RuntimeError):
                q.retryable(root,log)

    def test_cpu_source_and_env(self):
        with patch.dict("os.environ", {"P012_CODE_COMMIT": "f"*40, "SECRET": "unused"}):
            for key,value in q.tr.DETERMINISTIC_ENV.items():
                self.assertEqual(q.gate.environment("train")[key],value)
                self.assertNotIn(key,q.gate.environment("eval"))
            self.assertNotIn("SECRET",q.gate.environment("train"))
