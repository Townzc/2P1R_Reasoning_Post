"""Offline replay invariants. Only tiny mock shards in temporary directories."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from operations.p012 import a11_note1_rebuild as r

ROOT = r.tr.REPORT/"amendment11_addendum9_results_v1"


def digest(raw):
    return sha256(raw).hexdigest()


def trajectory(n=3):
    history = [dict(step=i, epoch=i/64, grad_norm=0.1, learning_rate=1e-6, loss=.5/i) for i in range(1, n+1)]
    return dict(global_step=n, max_steps=n, log_history=history+[{"train_runtime": 3, "step": n}])


class TestFrozenScope(unittest.TestCase):
    def test_closed_identity_and_all_public_bindings(self):
        sources = r.sources()
        endpoints = [name for source in sources for name in r.endpoints(source)]
        self.assertEqual((len(sources), len(set(endpoints))), (8, 14))
        self.assertEqual([len(r.endpoints(s)) for s in sources].count(4), 2)
        self.assertEqual(r.WORKER_SHA, r.sha256_file(Path(r.tr.__file__)))
        for source in sources:
            b = r.tr.read(ROOT/"bindings"/(source+".json"))
            self.assertEqual((b["training_manifest_sha256"], b["members_sha256"]["training/checkpoint/trainer_state.json"]),
                             r.PINS[source])
            with ZipFile(ROOT/"evidence"/(source+".zip")) as z:
                m = json.loads(z.read("training/MANIFEST.json"))
                self.assertEqual(m["native_manifest_sha256"], r.PINS[source][0])
                state = z.read("training/checkpoint/trainer_state.json")
                self.assertEqual(digest(state), r.PINS[source][1])
                self.assertEqual(len(r.trace(json.loads(state), m["dose"]["expected_updates"])),
                                 m["dose"]["expected_updates"])
                if source == r.tr.run_id(*r.tr.FIRST):
                    self.assertEqual(json.loads(z.read("training/CONTROL_PASS.json"))["reference_state_sha256"],
                                     r.CONTROL_SHA)
        for name, ref in r.prior().items():
            file = ROOT/"retirements"/(name+".json")
            self.assertEqual(r.sha256_file(file), ref["receipt_sha256"])
            actual = {s["path"]: s["sha256"] for s in r.tr.read(file)["shards"]}
            self.assertEqual(actual, ref["original_shards"])
        for bad in (sources[0]+"_step128", sources[0]+"_control", "../"+sources[0],
                    sources[0].replace("20261203", "20261204")):
            with self.assertRaisesRegex(ValueError, "outside"):
                r.rebuild(bad)

    def test_trajectory_every_step_and_field(self):
        expected = trajectory()
        observed = deepcopy(expected)
        observed["log_history"][-1]["train_runtime"] = 100
        self.assertTrue(r.compare_trace(expected, observed, 3)["matched"])
        for field in ("loss", "learning_rate", "epoch", "grad_norm"):
            observed = deepcopy(expected)
            observed["log_history"][1][field] += 1e-7
            diff = r.compare_trace(expected, observed, 3)
            self.assertFalse(diff["matched"])
            self.assertEqual(diff["first_difference"], 2)
        for bad in (dict(expected, max_steps=2), dict(expected, global_step=1),
                    dict(expected, log_history=expected["log_history"][1:])):
            with self.assertRaises(ValueError):
                r.compare_trace(expected, bad, 3)
        observed["log_history"][0]["loss"] = float("nan")
        with self.assertRaises(ValueError):
            r.compare_trace(expected, observed, 3)


class TestIsolatedReplay(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.training = Path(tmp.name)/"training"
        self.replay = self.training/"note1_replay"
        roots = patch.multiple(r, TRAIN=self.training, REPLAY=self.replay)
        roots.start()
        self.addCleanup(roots.stop)
        self.source = next(s for s in r.sources() if r.SELECT[s][3:] == ("R", 3e-6))
        self.names = r.endpoints(self.source)
        self.src = self.training/self.source
        self.work = self.replay/self.source
        (self.src/"inputs").mkdir(parents=True)
        (self.src/"inputs/examples.jsonl").write_bytes(b"frozen")
        (self.src/"inputs/dataset_info.json").write_bytes(b"{}")
        self.man = dict(control_run=None, control_only=False, code_commit=r.B2, dataset={"sha256": digest(b"frozen")},
                        dose={"expected_updates": 3}, effective_config=dict(dataset_dir="inputs", output_dir="checkpoint",
                        seed=17, learning_rate=3e-6))
        self.state = trajectory()
        self.blobs = {name: {f"model-{i}.safetensors": f"{name} shard {i}".encode() for i in range(2)}
                      for name in self.names}
        self.refs = {name: dict(commit="1"*40, receipt_sha256="a"*64,
                          original_shards={k: digest(v) for k, v in blobs.items()}) for name, blobs in self.blobs.items()}
        for p in [patch.object(r, "prior", return_value=self.refs),
                  patch.object(r, "original", return_value=(self.man, self.state)),
                  patch.object(r.gate, "admit"), patch.object(r.gate, "environment", return_value={})]:
            p.start()
            self.addCleanup(p.stop)

    def simulate(self, cmd, *, env, check):
        self.assertEqual(env["P012_CODE_COMMIT"], r.B2)
        self.assertTrue(check)
        self.assertEqual(cmd[-2:], ["_launch", self.source])
        for name, blobs in self.blobs.items():
            folder = self.replay/name/"checkpoint"
            folder.mkdir(parents=True)
            for filename, data in blobs.items():
                (folder/filename).write_bytes(data)
        r.tr.save(self.work/"checkpoint/trainer_state.json", self.state)
        for root in (self.src, self.work):
            r.tr.save(root/"SMOKE.json", {"observed": 0.5, "passed": None})
        r.tr.save(self.work/"TIMING.json", dict(success=True, code_commit=r.B2, device_index=0,
                                                wall_seconds=10, peak_gpu_memory_MiB_sampled=100))

    def test_one_replay_then_read_only_and_partial_retirement(self):
        prior = deepcopy(self.man)
        with patch.object(r.subprocess, "run", side_effect=self.simulate) as run:
            paths = r.rebuild(self.source)
            r.gate.admit.assert_called_once_with(32)
            self.assertEqual(set(paths), set(self.names))
            saved = r.tr.read(self.work/"MANIFEST.json")
            self.assertEqual(self.man, prior)
            self.assertEqual(saved, r.replay_manifest(self.man, self.work))
            self.assertEqual(self.man["effective_config"]["output_dir"], "checkpoint")
            self.assertEqual((self.src/"inputs/examples.jsonl").read_bytes(), b"frozen")
            self.assertNotIn(str(self.training), r.receipt_path(self.source).read_text())
            self.assertEqual(paths, r.rebuild(self.source))
            retired = self.names[1]
            paths[retired].rename(paths[retired].with_name("retired"))
            self.assertEqual(set(r.rebuild(self.source)), set(self.names)-{retired})
            (paths[self.names[0]]/"model-0.safetensors").write_bytes(b"mismatch")
            with self.assertRaisesRegex(ValueError, "Partial or changed"):
                r.remaining(self.source)
            run.assert_called_once()

    def test_mismatch_does_not_repeat(self):
        self.blobs[self.names[-1]]["model-0.safetensors"] = b"drift"
        with patch.object(r.subprocess, "run", side_effect=self.simulate) as run:
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                r.rebuild(self.source)
            self.assertFalse(r.receipt_path(self.source).exists())
            receipt = r.tr.read(self.work/"REBUILD_FAILED.json")
            self.assertFalse(receipt["pass"])
            self.assertFalse(receipt["endpoints"][self.names[-1]]["matched"])
            with self.assertRaisesRegex(ValueError, "failed verification"):
                r.rebuild(self.source)
            run.assert_called_once()

    def test_never_overlap_or_overwrite(self):
        stale = self.replay/"previous"/"checkpoint"
        stale.mkdir(parents=True)
        (stale/"model.safetensors").write_bytes(b"pending")
        with patch.object(r.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "storage"):
                r.rebuild(self.source)
            self.assertEqual((stale/"model.safetensors").read_bytes(), b"pending")
            self.work.mkdir()
            with self.assertRaises(ValueError):
                r.rebuild(self.source)
            run.assert_not_called()

    def test_mirrored_reference_never_changes_source(self):
        self.replay.mkdir(parents=True)
        control = self.source+"_control"
        reference = self.training/control/"trainer_state.json"
        reference.parent.mkdir()
        reference.write_bytes(b"control")
        with patch.object(r, "CONTROL_SHA", digest(b"control")):
            r.prepare(self.source, dict(self.man, control_run=control))
            self.assertEqual((self.replay/control/"trainer_state.json").read_bytes(), reference.read_bytes())
            self.assertEqual(reference.read_bytes(), b"control")


if __name__ == "__main__":
    unittest.main()
