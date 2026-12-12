"""CPU tests of the alternative physical route and the unchanged recipe boundary."""
import contextlib
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from experiments.p012 import a11_addendum7 as reg, a11_addendum8 as next_reg, a11_grid as grid
from operations.p012 import a11_addendum7_exec as entry


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.cells = list(reg.registered(grid.Arm))
        self.example = next(a for a in self.cells if a.group == "m1")
        self.args = SimpleNamespace(addendum7_device=1, seed=17, private=None, d0_stats_sha=None,
                                    eval_attempt=1, references=None)

    def test_closed_scope(self):
        eligible = 0
        for a in self.cells:
            seed = 29 if a.group == "h5" else 17
            permitted = a.group == "m1" and reg.disposition(a, seed) != "reuse_b0"
            self.assertEqual(grid.route_device(a, seed, None), 0)
            self.assertEqual(entry.route("check", a, seed, 1, 1), entry.route("check", a, seed, 1, 1, 0))
            for phase in ("train", "greedy", "check"):
                if permitted or (a.group == "m1" and phase == "check"):
                    regular = entry.route(phase, a, seed, 1, 1, 0)
                    self.assertEqual(entry.route(phase, a, seed, 1, 1, 1), regular + ["--addendum7-device", "1"])
                    self.assertEqual(grid.route_device(a, seed, 1), 1)
                else:
                    with self.assertRaises(ValueError):
                        entry.route(phase, a, seed, 1, 1, 1)
            with self.assertRaises(ValueError):
                entry.route("sampled", a, seed, 1, 1, 1)
            with self.assertRaises(ValueError):
                entry.route("train", a, 29, 1, 1, 1)
            eligible += permitted
        self.assertEqual(eligible, 30)
        for a in grid.arms().values():
            if a.group not in reg.GROUPS | next_reg.GROUPS:
                self.assertEqual(grid.route_device(a, 17, None), a.device)
                with self.assertRaises(ValueError):
                    grid.route_device(a, 17, 1)
        for device in (-1, 2):
            with self.assertRaises(ValueError):
                entry.route("train", self.example, 17, 1, 1, device)

    def test_direct_grid_scope(self):
        with patch("experiments.p012.a11_addendum6_run.dispatch", return_value=True) as dispatch:
            for a in self.cells:
                seed = 29 if a.group == "h5" else 17
                argv = ["grid", "check", a.name, "--seed", str(seed), "--addendum7-device", "1"]
                with patch("sys.argv", argv), contextlib.redirect_stderr(io.StringIO()):
                    if a.group == "m1":
                        grid.main()
                        self.assertEqual(dispatch.call_args.args[1].addendum7_device, 1)
                    else:
                        with self.assertRaises(SystemExit):
                            grid.main()
            self.assertEqual(dispatch.call_count, 32)

    def test_training_device_and_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "sample.jsonl"
            data.write_bytes(b'{"training_tokens":{"llama3":12,"qwen":13}}\n')
            spec = {"sha256": grid.sha256_file(data), "rows": 1}
            with patch.object(grid, "dataspec", return_value=(data, spec)), patch.object(grid, "train") as train:
                for model in ("llama_instruct", "qwen_instruct"):
                    a = next(x for x in self.cells if x.group == "m1" and x.model == model)
                    payloads = []
                    for device in (0, 1):
                        self.args.addendum7_device = device or None
                        run = root / f"{model}_{device}"
                        run.mkdir()
                        grid.train_arm(a, self.args, run, {"git_head": "test"})
                        call = train.call_args.args
                        self.assertEqual(call[3:5], (device, f"GPU-{device + 1}"))
                        payloads.append(call[1:3])
                    self.assertEqual(*payloads)

    def test_generation_device_and_no_mid_cell_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "train"
            run.mkdir()
            a = self.example
            grid.save(run / "A11_BINDING.json", {"arm": a.name, "dataset_sha256": "test", "git_head": "test"})
            grid.save(run / "TIMING.json", {"device_index": 1})
            self.args.addendum7_device = None
            with self.assertRaisesRegex(ValueError, "same physical device"):
                grid.evaluate(a, self.args, run, {"git_head": "test"})
            self.args.addendum7_device = 1
            with (patch.object(grid, "ROOT", root), patch.object(grid, "verify_versions"),
                  patch.object(grid, "dataspec", return_value=(None, {"sha256": "test"})),
                  patch.object(grid, "eval_request", return_value=({}, b"")),
                  patch.object(grid, "launch", side_effect=InterruptedError) as launch):
                with self.assertRaises(InterruptedError):
                    grid.evaluate(a, self.args, run, {"git_head": "test"})
                self.assertEqual(launch.call_args.args[3:], (1, "GPU-2"))

    def test_entry_receipt_and_uuid(self):
        for index in (0, 1):
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "receipt.json"
                argv = ["exec", "greedy", self.example.name, "--seed", "17", "--device", str(index), "--receipt", str(dest)]
                with (patch("sys.argv", argv), patch.object(grid, "provenance", return_value={"git_head": "test"}),
                      patch.object(entry, "device_uuid", return_value=entry.DEVICES[index]) as uuid,
                      patch.object(entry.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run,
                      patch.dict(entry.os.environ), patch.object(entry.os, "umask"), contextlib.redirect_stderr(io.StringIO())):
                    self.assertEqual(entry.main(), 0)
                    uuid.assert_called_once_with(index)
                    rec = json.loads(dest.read_text())
                    self.assertEqual((rec["physical_index"], rec["expected_gpu_uuid"]), (index, entry.DEVICES[index]))
                    self.assertEqual("--addendum7-device" in run.call_args.args[0], bool(index))
                    self.assertEqual(rec["generation_transport_sha256"], entry.TRANSPORT_SHA)

    def test_boundary_reads_both_devices_from_shared_runs(self):
        # Exercise the real directory lookup and trigger, substituting counts for model outputs.
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            upper = replace(self.example, lr=3e-5)
            archives = {}
            for rate, device, score in [(3e-6, 0, 1800), (1e-6, 1, 1810), (1e-5, 1, 1811)]:
                arm = replace(upper, lr=rate)
                directory = runs / f"a11_{reg.key(arm, 17)}_v1_greedy_v1"
                directory.mkdir()
                grid.save(directory / "TIMING.json", {"device_index": device})
                path = directory / "evidence.zip"
                path.touch()
                archives[rate] = (path, score)
            observed = []

            def count(a, seed, path, config, raw, science):
                self.assertEqual((seed, path, science), (17, archives[a.lr][0], "same"))
                observed.append(json.loads((path.parent / "TIMING.json").read_text())["device_index"])
                return archives[a.lr][1], {}

            with patch.object(reg, "validate_greedy", side_effect=count):
                reg.check_condition(upper, None, runs, {}, b"", "same")
                self.assertEqual(sorted(observed), [0, 1, 1])
                archives[1e-5] = archives[1e-5][0], 1810
                with self.assertRaisesRegex(ValueError, "strict M1 maximum"):
                    reg.check_condition(upper, None, runs, {}, b"", "same")
                archives[3e-6][0].rename(runs / "absent.zip")
                with self.assertRaisesRegex(ValueError, "exactly one"):
                    reg.check_condition(upper, None, runs, {}, b"", "same")
