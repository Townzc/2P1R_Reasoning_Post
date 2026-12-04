"""Admit the three B3 seed-29 runs to the original, hash-pinned AdamW memory transport."""
from hashlib import sha256
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()
SCIENCE = "8c4bce33aa89dd596a53e8dfe4648456285a227a"
ADAPTER_SHA = "0f4a912c33a0e2c503d708e2e32e3a23a6aa7c383a963020636f62cbb02960d5"
STEPS = {"L": 128, "P": 1024, "R": 1024}


def checked_run(config, run, manifest):
    arm = manifest["cell"]
    if arm not in STEPS or run != Path("/p012/training") / f"a11_b3_qwen_{arm.lower()}_s29":
        raise ValueError("Expected the registered seed-29 run directory")
    expected = {"optim": "adamw_torch", "template": "qwen", "finetuning_type": "full",
                "seed": 29, "data_seed": 29, "per_device_train_batch_size": 8,
                "gradient_accumulation_steps": 1, "cutoff_len": 4352}
    if (any(config.get(k) != v for k, v in expected.items()) or config != manifest["effective_config"]
            or manifest["code_commit"] != SCIENCE or manifest["run_id"] != run.name
            or manifest["dose"]["expected_updates"] != STEPS[arm]):
        raise ValueError("Seed-29 configuration, checkout or dose differs")
    return STEPS[arm]


def main():
    sys.path.insert(0, str(Path.cwd()))
    from a11_gpu_exec import checkout
    from experiments.p012 import local_b0

    if checkout(Path.cwd(), "P012_CODE_COMMIT") != SCIENCE:
        raise ValueError("Expected the reviewed seed-29 science checkout")
    routing_head = checkout(SCRIPT.parent, "P012_ADAM_TRANSPORT_COMMIT")
    original = SCRIPT.with_name("a11_b3_adam_transport.py")
    if sha256(original.read_bytes()).hexdigest() != ADAPTER_SHA:
        raise ValueError("Original B3 memory adapter hash differs")
    import a11_b3_adam_transport as adapter
    if Path(adapter.__file__).resolve() != original:
        raise ValueError("Expected the hash-verified original B3 memory adapter")

    trainer = str(Path(sys.executable).with_name("llamafactory-cli"))
    if sys.argv[1:2] == ["--worker"]:
        import yaml
        config_path = Path(sys.argv[2])
        run = config_path.parent
        if config_path.name != "config.yaml" or os.environ["PYTORCH_CUDA_ALLOC_CONF"] != "expandable_segments:True":
            raise ValueError("Unexpected seed-29 trainer input or allocator")
        config = yaml.safe_load(config_path.read_text())
        steps = checked_run(config, run, json.loads((run / "MANIFEST.json").read_bytes()))
        entry, = [e for e in distribution("llamafactory").entry_points
                  if e.group == "console_scripts" and e.name == "llamafactory-cli"]
        stats = {}
        try:
            with adapter.park_adam_moments("cuda", steps) as stats:
                sys.argv = [trainer, "train", str(config_path)]
                try:
                    result = entry.load()()
                except SystemExit as stop:
                    result = stop.code
                if result not in (None, 0):
                    raise RuntimeError(f"Trainer returned {result}")
        finally:
            local_b0.save(run / "ADAM_STATE_TRANSPORT.json", dict(
                stats, science_commit=SCIENCE, adapter_commit=routing_head, adapter_sha256=ADAPTER_SHA,
                entry_sha256=sha256(SCRIPT.read_bytes()).hexdigest(), training_seed=29,
                allocator=os.environ["PYTORCH_CUDA_ALLOC_CONF"],
                policy="synchronous CPU storage of AdamW moments between GPU optimizer steps"))
        return

    if sys.argv[1:3] != ["train", "qwen"]:
        raise ValueError("Expected the Qwen B3 training entry")
    original_launch = local_b0.launch

    def launch(work, phase, command, device, role):
        if (phase, device, command) != ("training", 0, [trainer, "train", str(work / "config.yaml")]):
            raise ValueError("Unexpected trainer or training command")
        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
        original_launch(work, phase, [sys.executable, str(SCRIPT), "--worker", str(work / "config.yaml")], device, role)

    local_b0.launch = launch
    from experiments.p012 import a11_logiqa
    # The guard selects the training seed before the scientific launcher creates any run directory.
    if "--training-seed" in sys.argv or any(v.startswith("--training-seed=") for v in sys.argv):
        raise ValueError("This entry selects training seed 29")
    sys.argv.extend(["--training-seed", "29"])
    a11_logiqa.main()


if __name__ == "__main__":
    main()
