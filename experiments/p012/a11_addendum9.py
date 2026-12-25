"""P012 C1 training, model-only R snapshots and the paired 128-step control.

The orchestrator handles review, budget, device locking, evaluation and publication.
The control replays the first 128 steps of the 1024-step R schedule. No setting
in the LLaMA-Factory recipe is changed to shorten the control's schedule.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
from functools import lru_cache
import hashlib
import importlib.metadata as metadata
import json
import math
import os
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile

from .a11_logiqa import VERSIONS, model_spec
from .evaluation import execution_commit, sha256_file
from .local_b0 import launch, save, verify_versions
from .training_config import CELLS, LI_COMMIT, grid_dose, training_config

ROOT = Path("/p012/a9")
REPORT = Path("reports/p012_20261111")
DATA = REPORT / "amendment11_addendum9_review_a_v1/DATA.json"
DATA_SHA = "3fe4971fbaa9e8648e93835a8a7ce6344f5912693e68025babee7d8c82a1088d"
PROTOCOL = "29c90cacc67c09bf7a72e7457857d9a206b43e03"
FAMILIES = {"qwen_instruct": "qwen", "llama_instruct": "llama3"}
DRAWS = (20261203, 20261204, 20261205)
SHAPES = {k: CELLS[k] for k in ("L", "P", "K8", "R")}
RATES = {"gsm8k": (1e-6, 3e-6, 1e-5), "math": (3e-7, 1e-6, 3e-6)}
OUTER = {"gsm8k": (3e-7, 3e-5), "math": (1e-7, 1e-5)}
FIRST = ("qwen_instruct", "gsm8k", DRAWS[0], "R", 1e-5)
SNAPSHOTS = (128, 256, 512)
TOLERANCE = Decimal("0.0002")
# SHA-256 of the S1 training input, step-1 trainer log, SHA-256 of the public packet.
S1 = {
    20261203: ("5fc82310c8a78fec3ef47927b1c69a0e04ff83a570d87d652c029fde63fa0efb",
               .5062, "825fc74050e910eea433862ed4802e333a96cd6b7c1a317e7db49982f0831693"),
    20261204: ("baf09b74d05cd0db68c2eca5691ae47e9ac4d19b16ca460f5bd91907bfe57e9e",
               .4641, "7bf7b691f53ac02207807f94fc42f6083ab89fd3c5a42469ef59b6c650208b48"),
    20261205: ("3725e5d05f2f6e0e8cd0a01f300b0c16495f7054d5e2a8265f0ba515f2a45ca1",
               .4528, "a6f41dc730464ba5e71bdc46a9c074416b2887ad6e3e09ca608bdf8d45e1edbe"),
}


def read(path):
    return json.loads(path.read_bytes())


def registered():
    for model in FAMILIES:
        for task in RATES:
            for draw in DRAWS:
                for cell in SHAPES:
                    for lr in RATES[task] + OUTER[task]:
                        yield model, task, draw, cell, lr


def run_id(model, task, draw, cell, lr, attempt=1):
    if (model not in FAMILIES or task not in RATES or cell not in SHAPES or draw not in DRAWS
            or lr not in RATES[task] + OUTER[task] or attempt not in (1, 2)):
        raise ValueError("Unregistered C1 training")
    rate = format(lr, ".0e").replace("-", "m")
    return f"a11_c1_det_{model}_{task}_{draw}_{cell.lower()}_lr{rate}_s17_v{attempt}"


def extension(task, correct):
    scores = {float(k): v for k, v in correct.items()}
    if (len(correct) != 3 or set(scores) != set(RATES[task])
            or any(type(v) is not int or not 0 <= v <= 500 for v in scores.values())):
        raise ValueError("Need all three final validation counts out of 500")
    best = min(scores, key=lambda lr: (-scores[lr], lr))
    low, _, high = RATES[task]
    return {low: OUTER[task][0], high: OUTER[task][1]}.get(best)


def validate_boundary(spec, decision):
    if any(decision[k] != spec[k] for k in ("model", "task", "cell")) or decision["draw"] != DRAWS[0]:
        raise ValueError("Boundary decision belongs to another group")
    if spec["lr"] != decision["extra_lr"] or spec["lr"] != extension(spec["task"], decision["validation_correct"]):
        raise ValueError("Untriggered extension")


@lru_cache(None)
def historical(model, task, cell):
    path = REPORT / f"tier1_{model}_{task}_s17_v1" / f"{cell}_evidence.zip"
    with ZipFile(path) as z:
        raw = z.read("training/MANIFEST.json")
    return json.loads(raw)["config"], hashlib.sha256(raw).hexdigest()


@lru_cache(None)
def inspect_data(root, task, draw, name):
    if sha256_file(DATA) != DATA_SHA:
        raise ValueError("Package A manifest changed")
    spec = read(DATA)["tasks"][task]["draws"][str(draw)]["files"][name]
    path = root / "data" / task / str(draw) / name
    blob = path.read_bytes()
    if len(blob) != spec["bytes"] or hashlib.sha256(blob).hexdigest() != spec["sha256"]:
        raise ValueError("Package A training hash mismatch")
    rows = [json.loads(line) for line in blob.splitlines()]
    if len(rows) != spec["rows"] or any(r["task"] != task for r in rows):
        raise ValueError("Wrong task or row count")
    counts = Counter(r["parent_id"] for r in rows)
    stats = {}
    for family in FAMILIES.values():
        sizes = [r["training_tokens"][family] for r in rows]
        if min(sizes) <= 0 or max(sizes) > 4096:
            raise ValueError("Training token cutoff")
        stats[family] = {"maximum_full_tokens": max(sizes), "sum_full_tokens": sum(sizes), "over_cutoff_rows": 0}
    return {k: spec[k] for k in ("rows", "bytes", "sha256")}, stats, len(counts), set(counts.values())


def describe(model, task, draw, cell, lr, root=ROOT, verify_recipes=False):
    name = run_id(model, task, draw, cell, lr)
    family = FAMILIES[model]
    p, k, _ = SHAPES[cell]
    filename = f"p{p}_k{k}.jsonl"
    data, lengths, parents, solutions = inspect_data(root, task, draw, filename)
    if parents != p or solutions != {k} or data["rows"] != p*k:
        raise ValueError("Parent and solution dose mismatch")
    if task == "gsm8k" and cell in ("L", "R") and data["sha256"] != S1[draw][0]:
        raise ValueError("S1 input differs")
    s1 = S1[draw] if model == "qwen_instruct" and task == "gsm8k" and cell in ("L", "R") and lr == 1e-5 else None
    weights = model_spec(family)
    old = training_config(weights["repo"], weights["revision"], family, f"{task}_{cell.lower()}", "inputs",
                          "checkpoint", 17, cell)
    receipt = {}
    if verify_recipes:
        original, digest = historical(model, task, cell)
        if original != old:
            raise ValueError("Frozen training configuration differs")
        receipt["historical_manifest_sha256"] = digest
    cfg = dict(old, learning_rate=lr)
    diff = {k: {"reference": old[k], "requested": v} for k, v in cfg.items() if old[k] != v}
    return dict(run_id=name, model=model, task=task, draw=draw, cell=cell, lr=lr, seed=17,
                disposition="conditional" if lr in OUTER[task] else "train",
                data=dict(data, file=filename, name=cfg["dataset"]), length_report=lengths[family],
                model_revision=weights["revision"], config=cfg, actual_differences=diff, dose=grid_dose(cell),
                intermediate_steps=list(SNAPSHOTS) if cell == "R" else [], is_control_pair=(model, task, draw, cell, lr) == FIRST,
                s1_first_loss=s1[1] if s1 else None, s1_archive_sha256=s1[2] if s1 else None, **receipt)


def compare_losses(before, after):
    if len(before) != 128 or len(after) != 128 or not all(math.isfinite(x) for x in before + after):
        raise ValueError("Expect two complete finite 128-step loss sequences")
    errors = [abs(Decimal(str(x)) - Decimal(str(y))) for x, y in zip(before, after)]
    return {"steps": 128, "reference_losses": before, "saved_losses": after, "max_abs_error": float(max(errors)),
            "tolerance": float(TOLERANCE), "pass": max(errors) <= TOLERANCE}


def losses(state, n):
    rows = [row for row in state["log_history"] if "loss" in row]
    if state["global_step"] != n or [r["step"] for r in rows] != list(range(1, n + 1)):
        raise ValueError("Incomplete loss trajectory")
    return [r["loss"] for r in rows]


DETERMINISTIC_ENV = {"CUBLAS_WORKSPACE_CONFIG": ":4096:8", "FLASH_ATTENTION_DETERMINISTIC": "1",
                     "PYTHONHASHSEED": "17"}


def enable_determinism():
    if any(os.environ.get(k) != v for k, v in DETERMINISTIC_ENV.items()):
        raise ValueError("Deterministic environment must be set before import")
    import torch
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    from transformers import modeling_flash_attention_utils as fa
    if not fa.deterministic_g or not torch.are_deterministic_algorithms_enabled():
        raise RuntimeError("Deterministic algorithms inactive")


def flush_snapshot(source, target):
    # Move only serialized bytes off the GPU path. Never share live tensors with an I/O thread.
    shutil.copytree(source, target)
    for f in source.iterdir():
        if sha256_file(target / f.name) != sha256_file(f):
            raise RuntimeError("Snapshot staging mismatch")
    shutil.rmtree(source)


def worker(work):
    # Keep LLaMA-Factory's original run_exp, optimizer and trainer. Only observe
    # step logs and export model snapshots after completed optimizer updates.
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    enable_determinism()
    from llamafactory.extras.misc import get_device_count, use_ray
    from llamafactory.train.tuner import run_exp
    from transformers import TrainerCallback

    manifest = read(work / "MANIFEST.json")
    spec = manifest["c1"]
    reference = manifest["control_only"]
    control_path = manifest.get("control_run")
    selection = tuple(spec[k] for k in ("model", "task", "draw", "cell", "lr"))
    if (run_id(*selection) != spec["run_id"] or reference and selection != FIRST
            or manifest["launcher_sha256"] != sha256_file(Path(__file__))
            or sha256_file(work / "inputs/examples.jsonl") != spec["data"]["sha256"]):
        raise ValueError("Manifest or worker inputs changed")
    if get_device_count() != 1 or use_ray() or manifest["code_commit"] != execution_commit():
        raise ValueError("C1 requires the pinned one-device training process")

    copies = []
    class ReferenceComplete(Exception):
        pass

    class Observe(TrainerCallback):
        def on_train_begin(self, args, state, control, **kwargs):
            if state.max_steps != spec["dose"]["expected_updates"] or state.global_step != 0:
                raise ValueError("Incorrect schedule or attempted resume")
            self.values = []

        def on_log(self, args, state, control, logs=None, **kwargs):
            if not logs or "loss" not in logs:
                return
            step = state.global_step
            value = logs["loss"]
            if step != len(self.values) + 1 or not math.isfinite(value):
                save(work / "SCIENTIFIC_FAILURE.json", {"step": step, "loss": str(value)})
                raise ValueError("Missing or non-finite training loss")
            self.values.append(value)
            if step == 1:
                expected = spec["s1_first_loss"]
                ok = expected is None or abs(Decimal(str(expected)) - Decimal(str(value))) <= TOLERANCE
                save(work / "SMOKE.json", dict(observed=value, s1=expected, tolerance=float(TOLERANCE),
                                              passed=ok if expected is not None else None))
                if not ok:
                    save(work / "SCIENTIFIC_FAILURE.json", {"step": 1, "reason": "S1 loss mismatch"})
                    raise ValueError("First loss differs from S1")
            if reference and step == 128:
                # Exit before run_sft's unconditional final model export.
                state.save_to_json(str(work / "trainer_state.json"))
                raise ReferenceComplete
            if step in spec["intermediate_steps"]:
                folder = work.parent / f"{work.name}_step{step}" / "checkpoint"
                folder.parent.mkdir(parents=True, exist_ok=False)
                temp = Path(tempfile.mkdtemp(prefix="c1snapshot-", dir="/dev/shm" if sys.platform == "linux" else None))
                kwargs["model"].save_pretrained(str(temp), safe_serialization=True)
                tokenizer = kwargs.get("processing_class") or kwargs.get("tokenizer")
                tokenizer.save_pretrained(str(temp))
                copies.append(pool.submit(flush_snapshot, temp, folder))
                if step == 128 and control_path:
                    baseline = losses(read(work.parent / control_path / "trainer_state.json"), 128)
                    result = compare_losses(baseline, self.values)
                    save(work / "CONTROL_COMPARISON.json", result)
                    if not result["pass"]:
                        save(work / "SCIENTIFIC_FAILURE.json", {"step": step, "reason": "Control mismatch"})
                        raise ValueError("Saving control failed")

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            run_exp(args=manifest["effective_config"], callbacks=[Observe()])
            for transfer in copies:
                transfer.result()
    except ReferenceComplete:
        if not reference:
            raise
    else:
        if reference:
            raise RuntimeError("Did not observe the reference stopping point")


def inventory(folder):
    files = sorted(folder.iterdir())
    if (not any(p.suffix == ".safetensors" for p in files) or
            not {"config.json", "tokenizer_config.json", "tokenizer.json"} <= {p.name for p in files}
            or any(p.is_symlink() or not p.is_file() or p.name.startswith(("optimizer", "scheduler", "rng_state"))
                   for p in files)):
        raise ValueError("Missing weights or tokenizer, or unexpected recovery state")
    return [{"path": p.name, "bytes": p.stat().st_size, "sha256": sha256_file(p)} for p in files]


def start(a, selection):
    from huggingface_hub import snapshot_download
    import yaml

    root = a.root
    reference = a.phase == "reference"
    paired = selection == FIRST
    if reference and not paired:
        raise ValueError("Only the first R has a no-save control")
    spec = describe(*selection, root)
    if spec["disposition"] == "conditional":
        if not a.boundary:
            raise ValueError("Need a frozen extension decision")
        validate_boundary(spec, read(a.boundary))
    commit = execution_commit()
    if not paired:
        proof = read(root / "CONTROL_PASS.json")
        if proof["pass"] is not True or proof["code_commit"] != commit:
            raise ValueError("A matching passed control is required")
    elif (root / "CONTROL_PASS.json").exists():
        raise ValueError("The paired control has already passed")
    work = root / "training" / (run_id(*selection, attempt=a.attempt) + ("_control" if reference else ""))
    if a.attempt == 2:
        prev = work.parent / (run_id(*selection) + ("_control" if reference else ""))
        if (not prev.exists() or (prev / "SCIENTIFIC_FAILURE.json").exists()
                or (prev / "STATUS.json").is_file() and read(prev / "STATUS.json")["success"]):
            raise ValueError("Only a failed infrastructure attempt may be retried")
    control = None
    if paired and not reference:
        choices = [work.parent / (run_id(*selection, attempt=i) + "_control") for i in (1, 2)]
        control, = [c for c in choices if (c / "STATUS.json").exists() and read(c / "STATUS.json")["success"]]
        m = read(control / "MANIFEST.json")
        if (m["c1"] != spec or m["code_commit"] != commit or m["device_index"] != a.device
                or not m["control_only"]):
            raise ValueError("Mismatched control")
    needed = 32 if spec["cell"] == "R" and not reference else 10
    if shutil.disk_usage(root / "training").free < needed * 2**30:
        raise RuntimeError(f"Require {needed} GiB free for this training")
    weights = model_spec(FAMILIES[a.model])
    verify_versions(VERSIONS)
    vcs = json.loads(metadata.distribution("llamafactory").read_text("direct_url.json"))
    if vcs.get("vcs_info", {}).get("commit_id") != LI_COMMIT:
        raise RuntimeError("Incorrect LLaMA-Factory revision")
    snapshot = Path(snapshot_download(weights["repo"], revision=weights["revision"],
                                      cache_dir="/p012/hf", local_files_only=True))
    for f in weights["files"]:
        path = snapshot / f["path"]
        if path.stat().st_size != f["bytes"] or sha256_file(path) != f["sha256"]:
            raise ValueError("Model asset mismatch: " + f["path"])
    blob = (root / "data" / a.task / str(a.draw) / spec["data"]["file"]).read_bytes()
    if hashlib.sha256(blob).hexdigest() != spec["data"]["sha256"]:
        raise ValueError("Training input bytes changed")
    work.mkdir(parents=True, exist_ok=False)
    inputs = work / "inputs"
    inputs.mkdir()
    (inputs / "examples.jsonl").write_bytes(blob)
    save(inputs / "dataset_info.json", {spec["config"]["dataset"]: {
        "file_name": "examples.jsonl", "columns": {"prompt": "problem", "response": "solution"}}})
    effective = dict(spec["config"], dataset_dir=str(inputs), output_dir=str(work / "checkpoint"))
    (work / "config.yaml").write_text(yaml.safe_dump(effective, sort_keys=False))
    manifest = dict(run_id=work.name, code_commit=commit, protocol=PROTOCOL, c1=spec, model=weights,
                    package_a_sha256=DATA_SHA, deterministic_env=DETERMINISTIC_ENV,
                    deterministic_torch=True, deterministic_cudnn=True,
                    cell=a.cell, dataset=spec["data"], dose=spec["dose"], length_report=spec["length_report"],
                    config=spec["config"], effective_config=effective, device_index=a.device, versions=VERSIONS,
                    llamafactory_commit=LI_COMMIT, launcher_sha256=sha256_file(Path(__file__)), control_only=reference,
                    control_run=control.name if control else None,
                    boundary_sha256=sha256_file(a.boundary) if spec["disposition"] == "conditional" else None)
    save(work / "MANIFEST.json", manifest)
    success = False
    try:
        launch(work, "training", [sys.executable, "-B", "-m", "experiments.p012.a11_addendum9",
                                  "_worker", str(work)], a.device, f"GPU-{a.device+1}")
        if reference:
            state = read(work / "trainer_state.json")
            losses(state, 128)
            if state["max_steps"] != 1024 or list(work.rglob("*.safetensors")):
                raise ValueError("Control must not export a model or use a shorter schedule")
        else:
            state = read(work / "checkpoint/trainer_state.json")
            values = losses(state, spec["dose"]["expected_updates"])
            save(work / "CHECKPOINT_FILES.json", inventory(work / "checkpoint"))
            for step in spec["intermediate_steps"]:
                sub = work.parent / f"{work.name}_step{step}"
                save(sub / "CHECKPOINT_FILES.json", inventory(sub / "checkpoint"))
                save(sub / "MANIFEST.json", dict(manifest, run_id=sub.name, source_run=work.name, step=step,
                                                 epoch=step//64, source_manifest_sha256=sha256_file(work / "MANIFEST.json")))
                save(sub / "STATUS.json", {"run_id": sub.name, "success": True})
            if control:
                baseline = losses(read(control / "trainer_state.json"), 128)
                comparison = compare_losses(baseline, values[:128])
                if not comparison["pass"] or read(work / "CONTROL_COMPARISON.json") != comparison:
                    raise ValueError("Control trajectory disagrees with the persisted trainer state")
                save(root / "CONTROL_PASS.json", dict(comparison, code_commit=commit, reference=control.name,
                     saved=work.name, reference_state_sha256=sha256_file(control / "trainer_state.json"),
                     saved_state_sha256=sha256_file(work / "checkpoint/trainer_state.json"),
                     data_sha256=spec["data"]["sha256"]))
        success = True
    finally:
        save(work / "STATUS.json", dict(run_id=work.name, success=success))
    return {"run_id": work.name, "success": success, "control": reference}


def main():
    os.umask(0o077)
    if len(sys.argv) == 3 and sys.argv[1] == "_worker":
        worker(Path(sys.argv[2]))
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("check", "reference", "train"))
    p.add_argument("--model", choices=FAMILIES)
    p.add_argument("--task", choices=RATES)
    p.add_argument("--draw", type=int, choices=DRAWS)
    p.add_argument("--cell", choices=SHAPES)
    p.add_argument("--lr", type=float)
    p.add_argument("--device", type=int, choices=(0, 1), default=0)
    p.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--boundary", type=Path)
    p.add_argument("--verify-recipes", action="store_true")
    a = p.parse_args()
    selection = (a.model, a.task, a.draw, a.cell, a.lr)
    if a.phase == "check" and not any(x is not None for x in selection):
        result = [describe(*s, a.root, a.verify_recipes) for s in registered()]
    elif None in selection:
        p.error("Specify all of --model --task --draw --cell --lr")
    elif a.phase == "check":
        result = describe(*selection, a.root, a.verify_recipes)
    else:
        result = start(a, selection)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
