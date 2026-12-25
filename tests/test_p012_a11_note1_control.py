"""CPU-only checks of the B3 final-only control. All mock output is isolated."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from operations.p012 import a11_note1_control as c


class FinalOnlyTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.training = Path(temp.name)/"training"
        self.work = self.training/"note1_control"/c.SOURCE
        self.src = self.training/c.SOURCE
        (self.src/"inputs").mkdir(parents=True)
        (self.src/"inputs/examples.jsonl").write_bytes(b"private source")
        (self.src/"inputs/dataset_info.json").write_bytes(b"{}")
        archive = c.tr.REPORT/"amendment11_addendum9_results_v1"/"evidence"/(c.SOURCE+".zip")
        with ZipFile(archive) as z:
            self.man = json.loads(z.read("training/MANIFEST.json"))
            original = z.read("training/checkpoint/trainer_state.json")
        self.assertEqual(self.man["native_manifest_sha256"], c.prior.PINS[c.SOURCE][0])
        self.assertEqual(sha256(original).hexdigest(), c.prior.PINS[c.SOURCE][1])
        self.state = json.loads(original)
        self.new_state = deepcopy(self.state)
        self.man["effective_config"] = dict(self.man["config"], output_dir=str(self.src/"checkpoint"),
                                            dataset_dir=str(self.src/"inputs"))
        self.blobs = {name: {f"model-{i}.safetensors": f"{name}:{i}".encode() for i in (1, 2)}
                      for name in c.ENDPOINTS}
        self.refs = {name: dict(commit="2"*40, receipt_sha256="a"*64,
                    original_shards={k:sha256(v).hexdigest() for k,v in files.items()})
                    for name, files in self.blobs.items()}
        self.extra = None
        patches = (patch.object(c, "CONTROL", self.work.parent), patch.object(c.prior, "TRAIN", self.training),
                   patch.object(c.prior, "original", return_value=(self.man, self.state)),
                   patch.object(c.gate, "environment", return_value={"P012_CODE_COMMIT": "1"*40}),
                   patch.object(c.gate, "admit"), patch.object(c.subprocess, "run", side_effect=self.train))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def train(self, cmd, *, env, check):
        self.assertEqual(cmd[-2:], ["operations.p012.a11_note1_control", "_launch"])
        self.assertTrue(check)
        self.assertEqual(env["P012_CODE_COMMIT"], c.prior.B2)
        self.assertEqual(c.check_prepared(self.man), self.work)
        for name, files in self.blobs.items():
            path = c.CONTROL/name/"checkpoint"
            path.mkdir(parents=True)
            for filename, data in files.items():
                (path/filename).write_bytes(data)
        if self.extra:
            (c.CONTROL/self.extra).mkdir()
        c.tr.save(self.work/"checkpoint/trainer_state.json", self.new_state)
        c.tr.save(self.work/"TIMING.json", dict(code_commit=c.prior.B2, success=True, device_index=0,
                  wall_seconds=1., peak_gpu_memory_MiB_sampled=123, hardware="unpublished_private_device"))

    def test_coordinates_and_only_three_changes(self):
        self.assertEqual(c.prior.SELECT[c.SOURCE], ("qwen_instruct", "gsm8k", 20261203, "R", 3e-6))
        self.assertEqual(c.ENDPOINTS, (c.SOURCE,))
        self.assertTrue(all(len(c.prior.prior()[name]["original_shards"]) == 2 for name in c.ENDPOINTS))
        clone = deepcopy(self.man)
        clone["c1"]["intermediate_steps"] = []
        clone["effective_config"].update(dataset_dir=str(self.work/"inputs"), output_dir=str(self.work/"checkpoint"))
        self.assertEqual(c.control_manifest(self.man), clone)
        self.assertEqual(self.man["c1"]["intermediate_steps"], [128, 256, 512])
        for bad in (clone, dict(self.man, run_id=c.SOURCE+"_step128"), dict(self.man, control_only=True)):
            with self.assertRaises(ValueError):
                c.control_manifest(bad)

    def test_success_and_no_duplicate_after_retirement(self):
        with patch.object(c.prior, "prior", return_value=self.refs):
            first = c.run()
            self.assertEqual(set(first), set(c.ENDPOINTS))
            self.assertEqual(first, c.run())
            c.gate.admit.assert_called_once_with(10)
            self.assertEqual(c.receipt_path(), self.work/"CONTROL_FINAL.json")
            report = c.tr.read(c.receipt_path())
            self.assertTrue(report["pass"])
            self.assertEqual(report["condition"], 1)
            self.assertEqual(report["review_commit"], "aa5d06b8b6c6e0a3ec3a731edaa7ab77c3211591")
            self.assertEqual(report["verdict_sha256"],
                             "92a3aa75332a200b8343e206eae71020cbd7a4ab64f8bbe7ca14e98e069e886a")
            self.assertEqual(report["control_intermediate_steps"], [])
            self.assertEqual(report["original_intermediate_steps"], [128, 256, 512])
            self.assertEqual(set(report["endpoints"]), {c.SOURCE})
            self.assertEqual(report["endpoints"][c.SOURCE]["step"], 1024)
            self.assertNotIn(str(self.training), c.receipt_path().read_text())
            self.assertNotIn("unpublished_private_device", c.receipt_path().read_text())
            self.assertEqual(report["trace"]["steps"], 1024)
            self.assertEqual(report["trace"]["max_abs_error"], 0)
            self.assertEqual(report["trace"]["control_losses"], c.tr.losses(self.state, 1024))
            first[c.SOURCE].rename(self.work/"retired")
            self.assertEqual(c.run(), {})
            c.subprocess.run.assert_called_once()

    def test_drift_at_final_step_preserves_failure(self):
        self.new_state["log_history"][1023]["loss"] += .0001
        with patch.object(c.prior, "prior", return_value=self.refs):
            with self.assertRaisesRegex(ValueError, "mismatch"):
                c.run()
            report = c.tr.read(self.work/"CONTROL_FINAL_FAILED.json")
            self.assertFalse(report["pass"])
            self.assertEqual(report["trace"]["first_difference"], 1024)
            self.assertAlmostEqual(report["trace"]["max_abs_error"], .0001)
            self.assertFalse(c.receipt_path().exists())
            self.assertEqual(len(list(c.CONTROL.glob("*/checkpoint/*.safetensors"))), 2)
            with self.assertRaisesRegex(ValueError, "failed verification"):
                c.run()
            c.subprocess.run.assert_called_once()

    def test_unintended_intermediate(self):
        self.extra = c.SOURCE+"_step512"
        with patch.object(c.prior, "prior", return_value=self.refs):
            with self.assertRaises(ValueError):
                c.run()
            self.assertFalse(c.tr.read(self.work/"CONTROL_FINAL_FAILED.json")["expected_directories_only"])

    def test_mismatched_final_shard(self):
        self.blobs[c.SOURCE]["model-2.safetensors"] = b"wrong shard"
        with patch.object(c.prior, "prior", return_value=self.refs):
            with self.assertRaises(ValueError):
                c.run()
            report = c.tr.read(self.work/"CONTROL_FINAL_FAILED.json")
            self.assertFalse(report["endpoints"][c.SOURCE]["matched"])
            self.assertEqual((self.work/"checkpoint/model-2.safetensors").read_bytes(), b"wrong shard")
            self.assertFalse(c.receipt_path().exists())

    def test_old_control_receipt_rejected(self):
        with patch.object(c.prior, "prior", return_value=self.refs):
            c.run()
            report = c.tr.read(c.receipt_path())
            report["control_intermediate_steps"] = [512]
            c.receipt_path().write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                c.run()
            c.subprocess.run.assert_called_once()

    def test_incomplete_state_and_short_schedule(self):
        for bad in (dict(self.state, max_steps=512), dict(self.state, global_step=512),
                    dict(self.state, log_history=self.state["log_history"][1:])):
            with self.assertRaises(ValueError):
                c.compare(self.state, bad)
        self.work.mkdir(parents=True)
        with self.assertRaises(ValueError):
            c.run()
        c.subprocess.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
