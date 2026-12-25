"""Offline integration checks for the additional R/L controls and publication gate."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from operations.p012 import a11_addendum9_publish as publish, a11_addendum9_queue as queue
from operations.p012 import a11_note1_conditions as c


class Conditions(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        train = self.root/"training"
        (self.root/"note1").mkdir()
        self.sources = {}
        self.refs = c.replay.prior()
        for name in (c.L, c.ctrl.SOURCE):
            archive = c.tr.REPORT/"amendment11_addendum9_results_v1"/"evidence"/(name+".zip")
            with ZipFile(archive) as z:
                man = json.loads(z.read("training/MANIFEST.json"))
                data = z.read("training/checkpoint/trainer_state.json")
                smoke = z.read("training/SMOKE.json")
            self.assertEqual((man.pop("native_manifest_sha256"), c.ev.sha(data)), c.replay.PINS[name])
            source = train/name
            (source/"inputs").mkdir(parents=True)
            (source/"inputs/examples.jsonl").write_bytes(b"fixture")
            (source/"inputs/dataset_info.json").write_bytes(b"{}")
            (source/"SMOKE.json").write_bytes(smoke)
            man["effective_config"] = dict(man["config"], output_dir=str(source/"checkpoint"),
                                           dataset_dir=str(source/"inputs"))
            self.sources[name] = (man, json.loads(data))
        for name in (*c.ctrl.ENDPOINTS, c.L):
            # Use tiny synthetic weights. The traces and original state pins are real.
            row = self.refs[name]
            row["original_shards"] = {k:c.ev.sha((name+k).encode()) for k in row["original_shards"]}
        for p in (patch.object(c.tr, "ROOT", self.root), patch.object(c, "BASE", self.root/"note1"),
                  patch.object(c.replay, "TRAIN", train), patch.object(c.replay, "REPLAY", train/"note1_replay"),
                  patch.object(c.ctrl, "CONTROL", train/"note1_control"),
                  patch.object(c.replay, "prior", return_value=self.refs),
                  patch.object(c.replay, "original", side_effect=self.sources.__getitem__),
                  patch.object(c.ctrl.gate, "admit"), patch.object(c.ctrl.gate, "environment", return_value={}),
                  patch.object(c.ctrl.subprocess, "run", side_effect=self.worker)):
            p.start()
            self.addCleanup(p.stop)
        self.announce = Mock()
        self.holds = []
        self.pair = c.BASE/c.PAIR

    def worker(self, cmd, *, env, check):
        self.assertTrue(check)
        self.assertEqual(env["P012_CODE_COMMIT"], c.replay.B2)
        if cmd[-1] == "_launch":
            names, target = (c.ctrl.SOURCE,), c.ctrl.CONTROL
            self.assertEqual(c.tr.read(target/c.ctrl.SOURCE/"MANIFEST.json")["c1"]["intermediate_steps"], [])
        else:
            self.assertEqual(cmd[-2:], ["_launch", c.L])
            names, target = (c.L,), c.replay.REPLAY
        for name in names:
            folder = target/name/"checkpoint"
            folder.mkdir(parents=True)
            for key in self.refs[name]["original_shards"]:
                (folder/key).write_bytes((name+key).encode())
        source = names[-1]
        work = target/source
        c.tr.save(work/"TIMING.json", dict(success=True, device_index=0, code_commit=c.replay.B2,
                  wall_seconds=1, peak_gpu_memory_MiB_sampled=1))
        c.tr.save(work/"checkpoint/trainer_state.json", self.sources[source][1])
        (work/"SMOKE.json").write_bytes((c.replay.TRAIN/source/"SMOKE.json").read_bytes())

    def controls(self):
        c.controls(self.announce, self.holds.append)
        return c.tr.read(self.pair)

    def test_pair_before_existing_recovery_and_no_double_fit(self):
        proof = self.controls()
        self.assertEqual(self.holds, [10, 10])
        self.announce.assert_any_call("note1_final_control", run=c.ctrl.SOURCE)
        self.assertFalse(c.ev.SENSITIVE.search(self.pair.read_bytes()))
        self.assertEqual(c.ctrl.receipt_path().name, "CONTROL_FINAL.json")
        self.assertEqual(c.ctrl.ENDPOINTS, (c.ctrl.SOURCE,))
        self.assertEqual(proof["final_r"]["verdict_sha256"],
                         "92a3aa75332a200b8343e206eae71020cbd7a4ab64f8bbe7ca14e98e069e886a")
        self.assertEqual(proof["final_r"]["control_intermediate_steps"], [])
        self.assertEqual(set(proof["final_r"]["endpoints"]), {c.ctrl.SOURCE})
        self.assertEqual(proof["final_r"]["trace"]["control_losses"],
                         c.tr.losses(self.sources[c.ctrl.SOURCE][1], 1024))
        self.assertEqual(proof["l_replay"]["trace"]["steps"], 128)
        self.assertEqual(proof, self.controls())
        self.assertEqual(set(c.replay.rebuild(c.L)), {c.L})
        self.assertEqual(c.ctrl.subprocess.run.call_count, 2)

    def test_restart_after_final_and_after_both_before_pair(self):
        c.ctrl.run()
        proof = self.controls()
        self.assertEqual(self.holds, [10])
        self.pair.unlink()
        self.holds.clear()
        self.assertEqual(proof, self.controls())
        self.assertEqual(self.holds, [])
        self.assertEqual(c.ctrl.subprocess.run.call_count, 2)

    def test_rehashed_loss_or_source_drift_rejected(self):
        proof = self.controls()
        obsolete = deepcopy(proof)
        obsolete["final_r"]["control_intermediate_steps"] = [512]
        with self.assertRaises(ValueError):
            c.validate(obsolete)
        for key in ("final_r", "l_replay"):
            altered = deepcopy(proof)
            trace = altered[key]["trace"]
            if key == "final_r":
                trace["control_losses"][-1] += .01
                trace["original_sha256"] = trace["control_sha256"] = c.replay.fingerprint(trace["control_losses"])
            else:
                trace["original_sha256"] = trace["replay_sha256"] = "a"*64
            with self.assertRaises(ValueError):
                c.validate(altered)
            for field in ("original_manifest_sha256", "original_state_sha256", "original_training_commit",
                          "worker_sha256", "before_note_sha256"):
                altered = deepcopy(proof)
                altered[key][field] = "0"*64
                with self.subTest(key=key, field=field), self.assertRaises(ValueError):
                    c.validate(altered)

    def test_only_r_final_shards_retired_once_after_matching_pair(self):
        self.controls()
        commit, digest = "a"*40, c.ev.sha256_file(self.pair)
        with self.assertRaises(ValueError):
            c.retire_control(commit, "b"*64)
        shard = next((c.ctrl.CONTROL/c.ctrl.SOURCE/"checkpoint").glob("*.safetensors"))
        old = shard.read_bytes()
        shard.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            c.retire_control(commit, digest)
        self.assertEqual(len(list(c.ctrl.CONTROL.rglob("*.safetensors"))), 2)
        shard.write_bytes(old)
        ack = c.retire_control(commit, digest)
        self.assertEqual(set(ack["shards"]), {c.ctrl.SOURCE})
        self.assertEqual(c.retire_control(commit, digest), ack)
        self.assertEqual(c.ctrl.remaining(), {})
        self.assertEqual(set(c.replay.remaining(c.L)), {c.L})
        self.assertTrue(c.ctrl.receipt_path().is_file())
        self.assertTrue(c.replay.receipt_path(c.L).is_file())

    def test_pair_release_and_receipt_push_recovery(self):
        self.controls()
        commit = "f"*40
        retired = c.BASE/"CONTROL_FINAL_RETIRED.json"
        pub = Mock(BASE=self.root/"output", HERE=self.root/"local", store=publish.store)
        done = pub.HERE/"control_pair_done"
        def remote(command):
            if command.startswith("if test"):
                return b"ready"
            if command.startswith("cat note1/"):
                return (c.BASE/command.split("/")[-1]).read_bytes()
            self.assertIn("retire "+commit+" "+c.ev.sha256_file(self.pair), command)
            self.assertFalse(retired.exists())
            return c.ev.encode(c.retire_control(commit, c.ev.sha256_file(self.pair)))
        pub.remote.side_effect = remote
        pub.git.side_effect = lambda op, *args: commit if op == "log" else "blob"
        pub.release.side_effect = [ConnectionError(), commit, ConnectionError(), "b"*40]
        with self.assertRaises(ConnectionError):
            c.collect_pair(pub)
        self.assertFalse(retired.exists())
        self.assertEqual(set(c.ctrl.remaining()), {c.ctrl.SOURCE})
        with self.assertRaises(ConnectionError):
            c.collect_pair(pub)
        self.assertTrue(retired.exists())
        self.assertFalse(done.exists())
        c.collect_pair(pub)
        self.assertEqual(done.read_bytes(), retired.read_bytes())
        self.assertEqual(pub.release.call_args.args[0][0].name, retired.name)
        for request in pub.release.call_args_list:
            self.assertIn("final-only R", request.args[1])
        self.assertEqual(c.ctrl.remaining(), {})
        self.assertEqual(set(c.replay.remaining(c.L)), {c.L})
        c.collect_pair(pub)
        self.assertEqual(pub.release.call_count, 4)

    def test_failed_comparison_stops_before_m1_and_restores_hooks(self):
        before = queue.train
        def run():
            queue.train(None, None)
            queue.note.recover(self.announce, self.holds.append)
        with patch.object(queue, "train", return_value=(c.L, 1, 4.)) as train, \
             patch.object(queue.note, "recover") as recover, patch.object(queue, "run_queue", side_effect=run), \
             patch.object(c.smoke, "verify_host") as smoke, patch.object(c, "controls", side_effect=ValueError):
            with self.assertRaises(ValueError):
                c.run_queue()
            smoke.assert_called_once_with(c.tr.ROOT, c.L, minimum=1)
            recover.assert_not_called()
            self.assertIs(queue.train, train)
            self.assertIs(queue.note.recover, recover)
        self.assertIs(queue.train, before)


if __name__ == "__main__":
    unittest.main()
