"""Exercise the optional standby without loading a model, network or live run."""
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from operations.p012 import a11_note1_standby as s


class Continuation(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(TemporaryDirectory()))
        self.stack.enter_context(patch.object(s.q, "ROOT", self.root))
        self.stack.enter_context(patch.object(s.q.note.notes, "pre_note", return_value={"replay"}))
        for key in ("note1/jobs","note1/ready","note1/acks","completed","training"):
            (self.root/key).mkdir(parents=True, exist_ok=True)
        self.failed = dict(endpoint="initial", event="note1_m1", mode="teacher_forcing")
        self.weights = self.root/"training/model.safetensors"
        self.weights.write_bytes(b"keep")
        self.original = s.q.note.measure
        self.calls = []

    def measurement(self, name, announce, replay_path, replay):
        self.calls.append(name)
        if name == "healthy":
            return
        announce("note1_m1", endpoint=name)
        if name == "integrity":
            raise ValueError("Wrong M1 weights")
        folder = self.root/"note1/jobs"/name/"teacher_forcing"
        folder.mkdir(parents=True)
        (folder/"TIMING.json").write_text(json.dumps(dict(code_commit=s.B3,device_index=0,
                                            phase="teacher_forcing", success=False)))
        (folder/"teacher_forcing.log").write_text("restricted sample")
        (self.root/"completed"/(name+".json")).write_text(json.dumps(dict(name=name,code_commit=s.B2)))
        cmd=["python","-B","-m",s.q.note.M1,"forward","--out",str(folder.parent/"m1")]
        raise subprocess.CalledProcessError(1, cmd)

    def run_guard(self, run, recover=None):
        with patch.object(s.q.note,"measure",self.measurement), patch.object(s.q.note,"recover",recover), \
                patch.object(s.conditions,"run_queue",side_effect=run):
            s.resume(self.root, self.failed)

    def test_continues_without_retrying_or_fabricating_completion(self):
        def controller():
            for key in ("initial","later","later","healthy"):
                s.q.note.measure(key,s.q.announce)
        with patch.object(s,"check"):
            self.run_guard(controller)
        self.assertIs(s.q.note.measure, self.original)
        self.assertEqual(self.calls, ["later","healthy"])
        folder=self.root/"note1"
        self.assertEqual({p.stem for p in (folder/"deferred").iterdir()}, {"initial","later"})
        self.assertNotIn("restricted sample",(folder/"deferred/later.json").read_text())
        for key in ("ready","acks"):
            self.assertFalse(list((folder/key).iterdir()))
        self.assertEqual(self.weights.read_bytes(), b"keep")

    def test_replay_failure_defers_rest_of_replays(self):
        def controller():
            s.q.note.recover(s.q.announce, None)
            s.q.note.measure("healthy",s.q.announce)
        def recover(announce, hold):
            s.q.note.measure("replay", announce, self.root, {"pass": True})
            self.fail("Cannot proceed to next replay with retained weights")
        with patch.object(s,"check"):
            self.run_guard(controller, recover)
        self.assertEqual(self.calls, ["replay","healthy"])
        self.assertIn("note1_replays_deferred",(self.root/"events.jsonl").read_text())

    def test_prior_replay_failure_does_not_start_another(self):
        self.failed["endpoint"]="replay"
        self.run_guard(lambda: s.q.note.recover(s.q.announce,None),self.fail)
        self.assertIn("note1_replays_deferred",(self.root/"events.jsonl").read_text())

    def test_integrity_failure_propagates(self):
        with self.assertRaisesRegex(ValueError, "Wrong M1 weights"):
            self.run_guard(lambda: s.q.note.measure("integrity",s.q.announce))
        self.assertFalse((self.root/"note1/deferred/integrity.json").exists())

    def test_main_failure_propagates(self):
        def controller():
            raise subprocess.CalledProcessError(1, ["python","-m",s.q.EVAL])
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_guard(controller)

    def test_admission_failure_propagates(self):
        with patch.object(s,"check",side_effect=RuntimeError("Admission closed")):
            with self.assertRaisesRegex(RuntimeError, "Admission closed"):
                self.run_guard(lambda: s.q.note.measure("later",s.q.announce))

    def test_cannot_launch_on_an_idle_lock(self):
        (self.root/"queue.pid").write_text(str(os.getpid()))
        with self.assertRaisesRegex(RuntimeError,"No active scheduler"):
            s.standby(os.getpid())

    def test_finished_scheduler_does_not_restart(self):
        (self.root/"queue.pid").write_text(str(os.getpid()))
        s.q.announce("finished")
        with patch.object(fcntl,"flock",side_effect=[BlockingIOError(),None]), patch.object(s,"resume") as again:
            s.standby(os.getpid())
            again.assert_not_called()
        self.assertFalse((self.root/"note1/deferred").exists())

    def test_standby_adopts_only_after_a_measurement_child_exit(self):
        pid=self.root/"queue.pid"
        pid.write_text(str(os.getpid()))
        try:
            self.measurement("job",s.q.announce,None,None)
        except subprocess.CalledProcessError:
            import traceback
            s.q.announce("stopped",detail=traceback.format_exc()[-1700:])
        def controller():
            s.q.note.measure("job",s.q.announce)
            s.q.note.measure("healthy",s.q.announce)
        with patch.object(fcntl,"flock",side_effect=[BlockingIOError(),None]), patch.object(s,"check"), \
                patch.object(s.q.gate,"check"), patch.object(s.q.note,"check"), \
                patch.object(s.q.note,"measure",self.measurement), \
                patch.object(s.conditions,"run_queue",side_effect=controller) as again:
            s.standby(os.getpid())
            again.assert_called_once()
        self.assertEqual(self.calls,["job","healthy"])
        self.assertTrue((self.root/"note1/deferred/job.json").is_file())
        self.assertFalse((self.root/"note1/ready/job.json").exists())
        self.assertEqual(self.weights.read_bytes(),b"keep")
