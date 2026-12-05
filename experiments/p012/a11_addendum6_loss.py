"""Observe the unfiltered loss on H4's 1e-4 boundary, using the same LLaMA-Factory trainer."""

from importlib.metadata import distribution
import json
import math
from pathlib import Path
import sys


def check_loss(value, step, run, commit):
    if math.isfinite(value):
        return
    with (run / "NONFINITE_LOSS.json").open("x") as out:
        json.dump({"run_id": run.name, "code_commit": commit, "optimizer_step": step, "loss": str(value),
                   "learning_rate": 1e-4, "status": "failed_nonfinite_no_retry"}, out, indent=2)
    raise FloatingPointError("H4 reached a nonfinite training loss")


def main(config_path):
    from transformers import Trainer
    from llamafactory.extras.misc import get_device_count, is_env_enabled, use_ray
    from llamafactory.train.sft.trainer import CustomSeq2SeqTrainer

    run = config_path.parent
    manifest = json.loads((run / "MANIFEST.json").read_bytes())
    cfg = manifest["config"]
    if (not run.name.startswith("a11_h4_") or cfg["learning_rate"] != 1e-4
            or cfg["gradient_accumulation_steps"] != 1 or cfg["seed"] != 17):
        raise ValueError("Nonfinite loss observer is restricted to the H4 upper boundary")
    original = Trainer.training_step
    if (get_device_count() != 1 or is_env_enabled("FORCE_TORCHRUN") or use_ray()
            or CustomSeq2SeqTrainer.training_step is not original):
        raise ValueError("The loss observer requires the pinned single-process SFT training step")

    def observed(trainer, *args, **kwargs):
        loss = original(trainer, *args, **kwargs)
        check_loss(loss.detach().item(), trainer.state.global_step + 1, run, manifest["code_commit"])
        return loss

    Trainer.training_step = observed
    entry, = [e for e in distribution("llamafactory").entry_points
              if e.group == "console_scripts" and e.name == "llamafactory-cli"]
    sys.argv = ["llamafactory-cli", "train", str(config_path)]
    try:
        return entry.load()()
    finally:
        Trainer.training_step = original


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
