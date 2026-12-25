"""C1 registration, frozen S1 losses and CPU-only trainer callback tests."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from experiments.p012 import a11_addendum9 as train


class Registration(unittest.TestCase):
    def test_explicit_grid(self):
        runs = list(train.registered())
        self.assertEqual(len(runs), 240)
        self.assertEqual(sum(lr in train.RATES[task] for _, task, _, _, lr in runs), 144)
        self.assertEqual(len({train.run_id(*s) for s in runs}), 240)
        for s in runs:
            self.assertRegex(train.run_id(*s), "^[a-z0-9_]+$")
            self.assertEqual(train.grid_dose(s[3])["expected_updates"], 128 if s[3] == "L" else 1024)
        for i, invalid in enumerate(("llama_base", "logiqa", 17, "K4", 1e-4)):
            x = list(train.FIRST)
            x[i] = invalid
            with self.assertRaises(ValueError):
                train.run_id(*x)
        with self.assertRaises(ValueError):
            train.run_id(*train.FIRST, attempt=3)

    def test_s1_first_losses(self):
        for draw, (inputs, expected, sha) in train.S1.items():
            path, = (train.REPORT / "amendment11_s1_s17_v1").glob(f"*qwen_instruct*draw{draw}*.zip")
            self.assertEqual(train.sha256_file(path), sha)
            with ZipFile(path) as z:
                m = json.loads(z.read("training/MANIFEST.json"))
                state = json.loads(z.read("training/checkpoint/trainer_state.json"))
            self.assertEqual(m["dataset"]["sha256"], inputs)
            self.assertEqual(train.losses(state, 128)[0], expected)
            self.assertEqual(m["config"]["seed"], 17)

    def test_one_extension_inclusive_tie(self):
        for task, rates in train.RATES.items():
            for counts, expected in [([2, 2, 2], train.OUTER[task][0]), ([1, 2, 2], None),
                                     ([1, 2, 3], train.OUTER[task][1])]:
                decision = dict(task=task, model="qwen_instruct", cell="R", draw=train.DRAWS[0],
                                validation_correct={str(r): v for r, v in zip(rates, counts)}, extra_lr=expected)
                self.assertEqual(train.extension(task, decision["validation_correct"]), expected)
                if expected:
                    spec = dict(decision, lr=expected, draw=train.DRAWS[-1])
                    train.validate_boundary(spec, decision)
                    with self.assertRaises(ValueError):
                        train.validate_boundary(spec, dict(decision, draw=train.DRAWS[1]))
                    with self.assertRaises(ValueError):
                        train.validate_boundary(spec, dict(decision, cell="P"))
            with self.assertRaises(ValueError):
                train.extension(task, dict(zip(rates, (0, 2, 501))))
            with self.assertRaises(ValueError):
                train.extension(task, dict(zip(rates, (0, 2))))

    def test_tolerance_and_missing_steps(self):
        before = [1.] * 128
        for x, passed in [(1.0002, True), (.9998, True), (.9997, False)]:
            self.assertEqual(train.compare_losses(before, before[:127] + [x])["pass"], passed)
        with self.assertRaises(ValueError):
            train.compare_losses(before, before[:-1])
        with self.assertRaises(ValueError):
            train.compare_losses(before, before[:127] + [float("nan")])
        with self.assertRaises(ValueError):
            train.losses({"global_step": 2, "log_history": [{"step": 2, "loss": .3}] * 2}, 2)


class Callback(unittest.TestCase):
    def test_reference_and_saved_trajectory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def simulate(args, callbacks):
                self.assertEqual(args, {"num_train_epochs": 16})
                handler, = callbacks
                rows = []
                state = SimpleNamespace(global_step=0, max_steps=1024)
                state.save_to_json = lambda path: train.save(Path(path), {"global_step": state.global_step,
                                                                        "log_history": rows, "max_steps": 1024})
                handler.on_train_begin(None, state, None)
                model = SimpleNamespace(save_pretrained=lambda folder, **kw: (Path(folder) / "model.safetensors").touch())
                tok = SimpleNamespace(save_pretrained=lambda folder: (Path(folder) / "tokenizer.json").touch())
                for step in range(1, 1025):
                    state.global_step = step
                    logs = {"loss": .5062, "step": step}
                    rows.append(logs)
                    handler.on_log(None, state, None, logs=logs, model=model, processing_class=tok)
                self.assertEqual(state.global_step, 1024)

            mocks = {"transformers": SimpleNamespace(TrainerCallback=object),
                     "llamafactory.train.tuner": SimpleNamespace(run_exp=simulate),
                     "llamafactory.extras.misc": SimpleNamespace(get_device_count=lambda: 1, use_ray=lambda: False)}
            selection = dict(zip(("model", "task", "draw", "cell", "lr"), train.FIRST))
            spec = dict(selection, run_id=train.run_id(*train.FIRST), dose=train.grid_dose("R"),
                        s1_first_loss=.5062, intermediate_steps=train.SNAPSHOTS,
                        data={"sha256": train.hashlib.sha256(b"mock").hexdigest()})
            for name in ("ref", "actual"):
                work = root / name
                (work / "inputs").mkdir(parents=True)
                (work / "inputs/examples.jsonl").write_bytes(b"mock")
                train.save(work / "MANIFEST.json", dict(
                    code_commit=train.PROTOCOL, launcher_sha256=train.sha256_file(Path(train.__file__)), c1=spec,
                    control_only=name=="ref", effective_config={"num_train_epochs": 16},
                    control_run="ref" if name=="actual" else None))
                with patch.object(train, "enable_determinism"), patch.dict(sys.modules, mocks), patch.object(train, "execution_commit", return_value=train.PROTOCOL):
                    train.worker(work)
            self.assertFalse(list(root.glob("ref_step*")))
            self.assertEqual(train.read(root / "ref/trainer_state.json")["global_step"], 128)
            self.assertEqual(sorted(p.name for p in root.glob("actual_step*")),
                             ["actual_step128", "actual_step256", "actual_step512"])
            self.assertTrue(train.read(root / "actual/CONTROL_COMPARISON.json")["pass"])


if __name__ == "__main__":
    unittest.main()
