"""Only an attributed, unpublished Note 1 subprocess failure may trigger standby."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from operations.p012 import a11_note1_standby as standby


B2 = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
B3 = "c3e5de696306aa9ddc0a64a247a16afb23a7a6c8"
TRAINED = "a11_c1_det_qwen_instruct_gsm8k_20261203_p_lr1em06_s17_v1"
BASE = "base_llama_instruct_math"
MATH = "a11_c1_det_llama_instruct_math_20261204_r_lr3em06_s17_v1"


def stopped(cmd, native=False):
    error = (str(subprocess.CalledProcessError(1, cmd)) if native else
             "Command " + repr(cmd) + " returned non-zero exit status 1.")
    return dict(event="stopped", detail="subprocess.CalledProcessError: " + error)


class StandbyTests(unittest.TestCase):
    def case(self, mode="m1", action="forward"):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.note = self.root/"note1"
        for folder in (self.root/"completed", self.note/"ready", self.note/"acks"):
            folder.mkdir(parents=True)
        (self.note/"B3.head").write_text(B3+"\n")
        (self.note/"REQUIRED").touch()
        self.name = {"m1": TRAINED, "m2_val": BASE, "m2_test": BASE, "m3": MATH}[mode]
        self.source = self.root/"completed"/(self.name+".json")
        self.source.write_text(json.dumps(dict(name=self.name, code_commit=B2)))
        self.job = self.note/"jobs"/self.name
        self.output = self.job/mode
        is_m1 = mode == "m1"
        phase = "teacher_forcing" if is_m1 else "generation"
        work = self.job/phase if is_m1 else self.output
        work.mkdir(parents=True)
        self.timing = work/"TIMING.json"
        self.timing.write_text(json.dumps(dict(phase=phase, device_index=0, code_commit=B3,
                                               success=action == "score")))
        self.log = work/("score.log" if action == "score" else phase+".log")
        self.log.write_text("RuntimeError: synthetic worker failure\n")
        module = "experiments.p012.a11_note1_" + ("m1" if is_m1 else "eval")
        self.cmd = ["python", "-B", "-m", module, action] + (["--out"] if is_m1 else []) + [str(self.output)]
        self.event = dict(event="note1_"+mode[:2], endpoint=self.name)
        self.events = [self.event, stopped(self.cmd)]

    def accept(self):
        result = standby.evidence(self.root, self.events)
        self.assertIsInstance(result, dict)
        for key in ("endpoint", "event"):
            self.assertEqual(result[key], self.event[key])
        self.assertEqual(result["log_sha256"], sha256(self.log.read_bytes()).hexdigest())
        self.assertEqual(result["timing_sha256"], sha256(self.timing.read_bytes()).hexdigest())
        self.assertEqual(result["error_sha256"], sha256(self.events[-1]["detail"].encode()).hexdigest())
        self.assertFalse(result["measurement_complete"])
        self.assertTrue(result["retained"])
        self.assertNotIn(str(self.root), json.dumps(result))

    def reject(self, events=None):
        try:
            result = standby.evidence(self.root, self.events if events is None else events)
        except ValueError:
            return
        self.assertIsNone(result)

    def test_forward_generate_and_score(self):
        self.case()
        self.accept()
        for mode in ("m2_val", "m2_test", "m3"):
            for action in ("generate", "score"):
                with self.subTest(mode=mode, action=action):
                    self.case(mode, action)
                    self.accept()

    def test_real_exception_rendering_and_wrapped_generation(self):
        self.case()
        self.cmd[0] = "/opt/fixture/train/bin/python"
        self.cmd.extend(["--data", "gsm8k_held="+str(self.root/"held.jsonl")])
        self.events[-1] = stopped(self.cmd, native=True)
        self.accept()
        self.case("m3", "generate")
        py = "/opt/fixture/eval/bin/python"
        wrapped = [py, "-B", "-m", "operations.p012.a11_gpu_exec", "--worker", "0",
                   "GPU-placeholder", py, *self.cmd[1:]]
        self.events[-1] = stopped(wrapped, native=True)
        self.accept()

    def test_requires_immediately_preceding_measurement(self):
        self.case()
        stop = self.events[-1]
        for events in ([], [stop], [self.event], [stop, self.event], self.events+[dict(event="finished")],
                       [self.event, dict(event="training", run=self.name), stop],
                       [dict(event="note1_replay", run=self.name), stop]):
            with self.subTest(events=events):
                self.reject(events)

    def test_no_scientific_or_main_task_failures(self):
        self.case()
        detail = self.events[-1]["detail"]
        for bad in ("ValueError: Wrong M1 weights", "RuntimeError: Admission closed",
                    detail.replace("subprocess.CalledProcessError", "ValueError"),
                    detail.replace("exit status 1.", "exit status 0.")):
            with self.subTest(error=bad):
                self.reject([self.event, dict(event="stopped", detail=bad)])
        for module in ("experiments.p012.a11_addendum9", "experiments.p012.a11_addendum9_eval",
                       "operations.p012.a11_note1_rebuild", "operations.p012.a11_note1_control"):
            self.reject([self.event, stopped([*self.cmd[:3], module, *self.cmd[4:]])])

    def test_wrong_command_or_output_option(self):
        self.case()
        for cmd in (self.cmd[:-1], self.cmd+["--out", str(self.output)], [*self.cmd[:4], "check", *self.cmd[5:]],
                    ["python", "forward", "--out", str(self.output)], [*self.cmd, 0]):
            self.reject([self.event, stopped(cmd)])
        self.case("m2_val", "generate")
        self.reject([self.event, stopped([*self.cmd[:-2], "score", self.cmd[-1]])])
        self.reject([self.event, stopped([*self.cmd[:-2], "train", self.cmd[-1]])])

    def test_endpoint_directory_and_measurement_must_match(self):
        self.case()
        stop = self.events[-1]
        for uid in ("../"+self.name, self.name+"/..", str(self.job), MATH, ""):
            with self.subTest(uid=uid):
                self.reject([dict(self.event, endpoint=uid), stop])
        for bad in (self.note/"jobs"/MATH/"m1", self.job/"m3", self.job/"m1_old", self.root/"m1"):
            self.reject([self.event, stopped([*self.cmd[:-1], str(bad)])])
        self.reject([dict(self.event, event="note1_m3"), stop])
        self.case("m2_test", "score")
        self.reject([dict(self.event, event="note1_m3"), self.events[-1]])

    def test_wrong_source_and_timing_bindings(self):
        self.case()
        for path, changes in ((self.source, [dict(name=MATH), dict(code_commit=B3)]),
                              (self.timing, [dict(code_commit=B2), dict(success=True),
                                             dict(device_index=1), dict(phase="generation")])):
            original = json.loads(path.read_text())
            for fields in changes:
                with self.subTest(fields=fields):
                    path.write_text(json.dumps(dict(original, **fields)))
                    self.reject()
            path.write_text(json.dumps(original))
        self.case("m2_val", "score")
        self.timing.write_text(json.dumps(dict(json.loads(self.timing.read_text()), success=False)))
        self.reject()

    def test_missing_timing_log_or_completion(self):
        for mode, action in (("m1", "forward"), ("m2_test", "score"), ("m3", "generate")):
            self.case(mode, action)
            for path in (self.log, self.source, self.timing):
                with self.subTest(mode=mode, missing=path.name):
                    data = path.read_bytes()
                    path.unlink()
                    try:
                        self.reject()
                    finally:
                        path.write_bytes(data)

    def test_aliased_evidence_or_written_score_is_not_a_failure(self):
        self.case("m3", "score")
        for path in (self.log, self.timing, self.source):
            with self.subTest(alias=path.name):
                copy = self.root/path.name
                path.rename(copy)
                path.symlink_to(copy)
                try:
                    self.reject()
                finally:
                    path.unlink()
                    copy.rename(path)
        (self.output/"row.json").write_text("{}")
        self.reject()

    def test_ready_or_ack_prevents_skip(self):
        for folder in ("ready", "acks"):
            self.case()
            (self.note/folder/(self.name+".json")).write_text("{}")
            self.reject()


if __name__ == "__main__":
    unittest.main()
