import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from operations.p012 import a11_checkpoint_storage as storage


class CheckpointStorageTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for key in ("TRAINING", "RUNS", "OPS", "DURABLE", "LEGACY"):
            path = self.root / key
            path.mkdir()
            replacement = patch.object(storage, key, path)
            replacement.start()
            self.addCleanup(replacement.stop)

    def historical(self, run, parents=512, updates=128):
        root = storage.TRAINING / run
        checkpoint = root / "checkpoint"
        checkpoint.mkdir(parents=True)
        shards = []
        for i in (1, 2):
            data = bytes([i]) * i
            name = f"model-{i}.safetensors"
            (checkpoint / name).write_bytes(data)
            shards.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        (checkpoint / "tokenizer.json").write_bytes(b"{}")
        storage.save(root / "CHECKPOINT_FILES.json", shards)
        storage.save(root / "STATUS.json", {"run_id": run, "success": True})
        storage.save(root / "MANIFEST.json", {"run_id": run, "dose": {"parents": parents, "expected_updates": updates}})
        return {"release_commit": "a"*40, "evidence_sha256": "b"*64, "parents": parents, "updates": updates,
                "checkpoint_manifest_sha256": storage.digest(root / "CHECKPOINT_FILES.json"),
                "training_manifest_sha256": storage.digest(root / "MANIFEST.json")}

    def test_protection_precedes_pressure_and_late_tiers(self):
        name = "a11_e1_qwen_short"
        self.assertEqual(storage.tier(name, 512, 128, {name}), "protected")
        for run, n in (("a11_h1_any", 512), ("a11_b3_qwen_l_s17", 512), ("a11_d_m2_any", 16384)):
            self.assertEqual(storage.tier(run, n, 128, set()), "protected")
        self.assertEqual(storage.tier("a11_h2_llama_instruct_gsm8k_p512_k8_e2_lr3em06_s17_v1",512,1024,set()), "last_resort")
        self.assertEqual(storage.tier("a11_d_g2_qwen_instruct_gsm8k_p8192_k2_e2_s17_v1",8192,4096,set()), "last_resort")
        self.assertEqual(storage.tier("a11_e1_qwen_long",512,1025,set()), "retain")
        with self.assertRaises(ValueError):
            storage.acquire_candidate(name, {"parents": 512, "updates": 128}, {name}, {"protected"}, "invalid")

    def test_unlink_interruption_resumes_only_from_the_bound_declaration(self):
        run = "a11_e1_qwen_short"
        spec = self.historical(run)
        unlink = Path.unlink
        broken = storage.TRAINING / run / "checkpoint/model-2.safetensors"
        def interrupt(path, **kwargs):
            if path == broken:
                raise OSError("simulated interrupted unlink")
            return unlink(path, **kwargs)
        with patch.object(Path, "unlink", interrupt), self.assertRaises(OSError):
            storage.acquire_candidate(run, spec, set(), {"old_short"}, "disk check")
        self.assertTrue((storage.DURABLE / "retirement" / (run+"_DECLARED.json")).is_file())
        result = storage.acquire_candidate(run, spec, set(), {"old_short"}, "disk check")
        self.assertEqual(result["run_name"], run)
        self.assertEqual(result["checkpoint_manifest_sha256"], spec["checkpoint_manifest_sha256"])
        self.assertEqual(result["weight_bytes"], 3)
        self.assertTrue((storage.TRAINING / run / "checkpoint/tokenizer.json").is_file())
        self.assertEqual(storage.acquire_candidate(run, spec, set(), {"old_short"}, "disk check"), result)

    def test_free_space_then_old_before_last_resort(self):
        old, reserve, keep = "a11_e1_qwen_short", "a11_g1_one", "a11_b0_math_l_s17_v1"
        history = {k: self.historical(k) for k in (old, reserve, keep)}
        def usage():
            first_gone = not (storage.TRAINING / old / "checkpoint/model-1.safetensors").exists()
            free = 10*storage.GIB if first_gone else 9*storage.GIB-2
            return {"training": free, "evaluation": free}
        with patch.object(storage, "space", usage):
            read_only = storage.admissions("a11_b3_qwen_l_s17", "qwen", history, {keep}, inspect_only=True)
            self.assertFalse(read_only["admitted"])
            result = storage.admissions("a11_b3_qwen_l_s17", "qwen", history, {keep})
            self.assertTrue(result["admitted"])
            self.assertEqual(result["retired_during_check"], [old])
            self.assertEqual(storage.admissions("a11_b3_qwen_p_s17", "qwen", history, {keep})["retired_during_check"], [])
        for run in (reserve, keep):
            self.assertTrue((storage.TRAINING / run / "checkpoint/model-1.safetensors").exists())

    def test_unpublished_p1_prevents_unnecessary_old_deletion(self):
        p1 = "a11_p1_qwen_instruct_math_p16_k1_e2_s17_v1"
        old = "a11_e1_qwen_short"
        self.historical(p1,16,4)
        history = {old:self.historical(old)}
        stem = p1 + "_greedy_v1"
        storage.save(storage.DURABLE / "public/p1" / (stem + ".json"), {"arm":p1.removeprefix("a11_").removesuffix("_s17_v1"), "checkpoint_manifest_sha256":storage.digest(storage.TRAINING/p1/"CHECKPOINT_FILES.json")})
        with patch.object(storage, "space", return_value={"training":0, "evaluation":0}):
            result=storage.admissions("a11_h2_next", "llama", history, set())
        self.assertFalse(result["admitted"])
        self.assertEqual(result["awaiting_p1_publication"], [p1])
        self.assertEqual(result["retired_during_check"], [])
        self.assertTrue((storage.TRAINING / old / "checkpoint/model-1.safetensors").exists())
        with self.assertRaises(FileNotFoundError):
            storage.release_p1(p1,set())

    def test_insufficient_recoverable_capacity_preserves_optional_weights(self):
        old = "a11_e1_qwen_short"
        history = {old: self.historical(old)}
        with patch.object(storage, "space", return_value={"training": 5, "evaluation": 5}):
            result = storage.admissions("a11_b3_qwen_l_s17", "qwen", history, set())
        self.assertFalse(result["admitted"])
        self.assertEqual(result["retired_during_check"], [])
        self.assertTrue((storage.TRAINING / old / "checkpoint/model-1.safetensors").exists())

    def test_p1_release_checks_remote_commit_packet_and_native_files(self):
        from zipfile import ZipFile
        run = "a11_p1_qwen_instruct_math_p16_k1_e2_s17_v1"
        arm = run.removeprefix("a11_").removesuffix("_s17_v1")
        stem = run + "_greedy_v1"
        spec = self.historical(run, 16, 4)
        result = {"arm": arm, "git": {"git_head": storage.SCIENCE}}
        storage.save(storage.RUNS / stem / "RESULTS.json", result)
        area = storage.DURABLE / "public/p1"
        area.mkdir(parents=True)
        packet = area / (stem + ".zip")
        with ZipFile(packet, "w") as z:
            z.writestr("RESULTS.json", json.dumps(result))
            for f in ("MANIFEST.json", "CHECKPOINT_FILES.json"):
                z.write(storage.TRAINING / run / f, "training/" + f)
        ack = {"arm": arm, "release_commit": "a"*40, "evidence_sha256":storage.digest(packet),
               "checkpoint_manifest_sha256":spec["checkpoint_manifest_sha256"]}
        storage.save(area/(stem+".json"), {**ack, "result":result, "science_commit":storage.SCIENCE})
        with self.assertRaises(FileNotFoundError):
            storage.release_p1(run, set())
        with self.assertRaises(ValueError):
            storage.published_new(run, dict(ack, evidence_sha256="e"*64))
        storage.save(storage.OPS / "published" / (stem + "_PUBLISHED.json"), ack)
        retired = storage.release_p1(run, set())
        self.assertEqual((retired["tier"], retired["checkpoint_manifest_sha256"]), ("published_p1", spec["checkpoint_manifest_sha256"]))
        self.assertTrue((storage.TRAINING / run / "CHECKPOINT_FILES.json").is_file())
        self.assertFalse((storage.TRAINING / run / "checkpoint/model-1.safetensors").exists())

    def test_legacy_alias_must_resolve_to_the_same_named_training_directory(self):
        name = "a11_e1_qwen_short"
        spec = self.historical(name)
        original = storage.TRAINING / name
        original.rename(storage.LEGACY / name)
        original.symlink_to(storage.LEGACY / name)
        device, size = storage.placement(name, spec)
        self.assertEqual(device, (storage.LEGACY / name).stat().st_dev)
        self.assertGreater(size, 0)
        replacement = storage.LEGACY / "unrelated"
        (storage.LEGACY / name).rename(replacement)
        original.unlink()
        original.symlink_to(replacement)
        with self.assertRaisesRegex(ValueError, "alias"):
            storage.acquire_candidate(name, spec, set(), {"old_short"}, "fixture")
        self.assertTrue((replacement / "checkpoint/model-1.safetensors").exists())

    def test_space_on_the_other_volume_cannot_satisfy_a_training_shortfall(self):
        wrong = "a11_e1_a"
        right = "a11_e1_b"
        history = {name: self.historical(name) for name in (wrong, right)}
        correct_device = storage.TRAINING.stat().st_dev
        other_device = correct_device + 1
        def location(name, spec):
            return (correct_device if name == right else other_device, 4096)
        def usage():
            pending = (storage.TRAINING / right / "checkpoint/model-1.safetensors").exists()
            return {"training": 7*storage.GIB + (-2 if pending else 4096), "evaluation": 8*storage.GIB}
        with (patch.object(storage, "volume_devices", return_value={"training":correct_device, "evaluation":other_device}),
              patch.object(storage, "placement", location), patch.object(storage, "space", usage)):
            result = storage.admissions("a11_b3_qwen_l_s17", "qwen", history, set())
        self.assertTrue(result["admitted"])
        self.assertEqual(result["retired_during_check"], [right])
        self.assertTrue((storage.TRAINING / wrong / "checkpoint/model-1.safetensors").exists())

    def test_mismatched_weights_are_preserved(self):
        run = "a11_b0_math_l_s17_v1"
        spec = self.historical(run)
        root = storage.TRAINING / run / "checkpoint"
        (root/"model-2.safetensors").write_bytes(b"XX")
        with self.assertRaisesRegex(ValueError, "shard hash"):
            storage.acquire_candidate(run,spec,set(),{"old_short"},"disk check")
        self.assertTrue((root/"model-1.safetensors").exists())
        self.assertFalse((storage.DURABLE/"retirement").exists())


if __name__ == "__main__":
    unittest.main()
