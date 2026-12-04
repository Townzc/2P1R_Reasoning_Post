"""Store B3 AdamW moments in host RAM between optimizer updates."""
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()
SCIENCE = "085f5ffcce3604ed25d5574d0760fc6c6021a50d"
MOMENTS = ("exp_avg", "exp_avg_sq")


@contextmanager
def park_adam_moments(device_type, expected_steps):
    import torch
    from torch.optim.optimizer import register_optimizer_step_post_hook, register_optimizer_step_pre_hook

    parked = []
    stats = {"optimizer_steps": 0, "expected_steps": expected_steps,
             "largest_parked_bytes": 0, "largest_parked_tensors": 0}

    def restore(opt, args, kwargs):
        if isinstance(opt, torch.optim.AdamW):
            for state, key, device in parked:
                state[key] = state[key].to(device=device, non_blocking=False, copy=True)
            parked.clear()

    def park(opt, args, kwargs):
        if not isinstance(opt, torch.optim.AdamW):
            return
        if parked or stats["optimizer_steps"] >= expected_steps:
            raise RuntimeError("Unexpected B3 AdamW update")
        stats["optimizer_steps"] += 1
        if stats["optimizer_steps"] == expected_steps:
            return  # Preserve the native final optimizer state for serialization.
        total = 0
        for group in opt.param_groups:
            for param in group["params"]:
                state = opt.state.get(param)
                if not state:
                    continue
                for key in MOMENTS:
                    value = state[key]
                    if value.device.type != device_type or value.device != param.device:
                        raise ValueError("Unexpected moment device")
                    state[key] = value.detach().to(device="cpu", non_blocking=False, copy=True)
                    parked.append((state, key, value.device))
                    total += value.numel() * value.element_size()
        if not total:
            raise RuntimeError("AdamW did not produce first and second moments")
        stats["largest_parked_bytes"] = max(stats["largest_parked_bytes"], total)
        stats["largest_parked_tensors"] = max(stats["largest_parked_tensors"], len(parked))

    pre = register_optimizer_step_pre_hook(restore)
    post = register_optimizer_step_post_hook(park)
    try:
        yield stats
        if stats["optimizer_steps"] != expected_steps or parked:
            raise RuntimeError("Incomplete B3 AdamW update count")
    finally:
        pre.remove()
        post.remove()


def worker(trainer, config_path):
    import yaml
    from experiments.p012.local_b0 import save

    config = yaml.safe_load(config_path.read_text())
    run = config_path.parent
    arm = run.name.removeprefix("a11_b3_qwen_").removesuffix("_s17")
    if arm not in {"l", "p", "r", "s2", "s4"} or run != Path("/p012/training") / f"a11_b3_qwen_{arm}_s17":
        raise ValueError("Unexpected training directory")
    expected = {"optim": "adamw_torch", "per_device_train_batch_size": 8, "gradient_accumulation_steps": 1,
                "cutoff_len": 4352, "seed": 17, "data_seed": 17, "template": "qwen", "finetuning_type": "full"}
    if any(config.get(k) != v for k, v in expected.items()) or os.environ["P012_CODE_COMMIT"] != SCIENCE:
        raise ValueError("Scientific checkout or B3 recipe differs")
    expected_steps = json.loads((run / "MANIFEST.json").read_bytes())["dose"]["expected_updates"]
    if expected_steps != (128 if arm == "l" else 1024):
        raise ValueError("Unexpected B3 dose")
    entry, = [e for e in distribution("llamafactory").entry_points
              if e.group == "console_scripts" and e.name == "llamafactory-cli"]
    stats = {}
    try:
        with park_adam_moments("cuda", expected_steps) as stats:
            sys.argv = [trainer, "train", str(config_path)]
            try:
                result = entry.load()()
            except SystemExit as stop:
                result = stop.code
            if result not in (None, 0):
                raise RuntimeError(f"Trainer returned {result}")
    finally:
        save(run / "ADAM_STATE_TRANSPORT.json", dict(stats,
             policy="synchronous CPU storage of AdamW moments between GPU optimizer steps",
             adapter_commit=os.environ["P012_ADAM_TRANSPORT_COMMIT"],
             adapter_sha256=sha256(SCRIPT.read_bytes()).hexdigest(), science_commit=SCIENCE,
             allocator=os.environ["PYTORCH_CUDA_ALLOC_CONF"]))


def main():
    sys.path.insert(0, str(Path.cwd()))
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2], Path(sys.argv[3]))
        return
    sys.path.insert(1, str(SCRIPT.parent))
    from a11_gpu_exec import checkout
    from experiments.p012 import local_b0

    if checkout(Path.cwd(), "P012_CODE_COMMIT") != SCIENCE or sys.argv[1:3] != ["train", "qwen"]:
        raise ValueError("Only the reviewed Qwen B3 training entry is supported")
    checkout(SCRIPT.parent, "P012_ADAM_TRANSPORT_COMMIT")
    original_launch = local_b0.launch

    def launch(work, phase, command, device, role):
        trainer = str(Path(sys.executable).with_name("llamafactory-cli"))
        if phase != "training" or device != 0 or command != [trainer, "train", str(work / "config.yaml")]:
            raise ValueError("Unexpected trainer or training command")
        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
        original_launch(work, phase, [sys.executable, str(SCRIPT), "--worker", trainer,
                                      str(work / "config.yaml")], device, role)

    local_b0.launch = launch
    from experiments.p012 import a11_logiqa
    sys.argv[0] = a11_logiqa.__file__
    a11_logiqa.main()


if __name__ == "__main__":
    main()
