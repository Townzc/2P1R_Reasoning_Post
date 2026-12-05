"""Replay one frozen A11 B0 endpoint with the original trainer and scorer."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from .evaluation import EvalConfig, execution_commit, sha256_file
from .training_config import LI_COMMIT
from .training_inputs import validate_training_request

SOURCE = Path(__file__).resolve().parent
ROOT = Path("/p012")
PACKETS = {
    ("gsm8k", "L"): "82c2c44de2a8b5d30f438476f2281ca1468795ffc0cd604a6292b0626d1701d7",
    ("gsm8k", "P"): "8a756b77362de621c24075df419109108469521aab74b74a5915b0e483fc4cda",
    ("math", "L"): "5e3bb9dfac0acfaeb3f4ee63f7d50629f789c923c1e2fd35028e724623c52628",
    ("math", "P"): "2176dd04d1ff63e07eb9d959a26f435c7015ef891f70282bfb86a735b758c9b4",
}


def save(path, value):
    with path.open("x") as out:
        json.dump(value, out, indent=2)
        out.write("\n")


def frozen_inputs(packet, task, cell):
    if sha256_file(packet) != PACKETS[task, cell]:
        raise ValueError("Wrong registered seed-17 evidence archive")
    with zipfile.ZipFile(packet) as z:
        tr = json.loads(z.read("training/MANIFEST.json"))
        examples = z.read("training/inputs/examples.jsonl").decode()
        tr["dataset"]["jsonl"] = examples
        validate_training_request(tr)
        ev = json.loads(z.read("evaluation/REQUEST.json"))
        generation = json.loads(z.read("evaluation/generation/MANIFEST.json"))
        scorer = json.loads(z.read("scores/MANIFEST.json"))
        for name, digest in ev["source_sha256"].items():
            if sha256_file(SOURCE / name) != digest:
                raise ValueError("Frozen source mismatch: " + name)
        if sha256_file(SOURCE / "vendor/li_math.py") != scorer["li_normalization_sha256"]:
            raise ValueError("Li normalization source mismatch")
        if sha256_file(SOURCE / "templates/qwen.jinja") != generation["chat_template_sha256"]:
            raise ValueError("Frozen template mismatch")
        if hashlib.sha256(ev["input_jsonl"].encode()).hexdigest() != ev["input_sha256"]:
            raise ValueError("Frozen evaluation bytes mismatch")
        EvalConfig(**ev["config"]).validate()
        return tr, ev, z.read("training/inputs/dataset_info.json"), generation["versions"]


def verify_versions(expected):
    actual = {name: metadata.version(name) for name in expected}
    if actual != expected or sys.version_info[:2] != (3, 11):
        raise RuntimeError(f"Expected Python 3.11 and {expected}, obtained {sys.version} / {actual}")
    return actual


def launch(work, phase, command, device, gpu_name):
    info = subprocess.check_output(["nvidia-smi", "-i", str(device),
        "--query-gpu=uuid,name,memory.total,driver_version", "--format=csv,noheader"], text=True).strip()
    uuid, name, _, _ = [field.strip() for field in info.split(",")]
    if "A800" not in name or "80GB" not in name:
        raise RuntimeError(f"Unexpected device: {info}")
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=uuid, HF_HUB_CACHE="/p012/hf",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    # Offline workers have no use for authentication or download credentials.
    for key in list(env):
        if any(part in key.upper() for part in ("PASSWORD", "TOKEN", "ASKPASS", "SECRET", "API_KEY")):
            env.pop(key)
    timing = {"phase": phase, "gpu": gpu_name, "device_index": device, "hardware": info,
              "python": sys.version, "code_commit": execution_commit(), "success": False}
    samples = work / "GPU_MEMORY.csv"
    with samples.open("x") as out, (work / (phase + ".log")).open("x") as log:
        monitor = subprocess.Popen(["nvidia-smi", "-i", uuid, "--query-gpu=timestamp,memory.used",
            "--format=csv,noheader,nounits", "--loop-ms=200"], stdout=out)
        start = time.monotonic()
        try:
            subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            timing["success"] = True
        finally:
            timing["wall_seconds"] = time.monotonic() - start
            monitor.terminate()
            monitor.wait()
            out.flush()
            with samples.open() as stream:
                values = [int(row[1]) for row in csv.reader(stream) if len(row) == 2 and row[1].strip().isdigit()]
            timing.update(peak_gpu_memory_MiB_sampled=max(values, default=None), sample_interval_ms=200,
                          samples=len(values))
            save(work / "TIMING.json", timing)
    if not values:
        raise RuntimeError("No GPU memory sample was captured")


def train(work, tr, dataset_info, device, role, packet_hash, *, watch_nonfinite=False):
    import yaml
    from huggingface_hub import snapshot_download

    versions = verify_versions(tr["versions"])
    origin = json.loads(metadata.distribution("llamafactory").read_text("direct_url.json"))
    if origin.get("vcs_info", {}).get("commit_id") != LI_COMMIT:
        raise RuntimeError("LLaMA-Factory checkout differs from the frozen release")
    model = tr["model"]
    snapshot = Path(snapshot_download(model["repo"], revision=model["revision"],
                                      cache_dir="/p012/hf", local_files_only=True))
    for entry in model["files"]:
        f = snapshot / entry["path"]
        if f.stat().st_size != entry["bytes"] or sha256_file(f) != entry["sha256"]:
            raise ValueError("Snapshot mismatch: " + entry["path"])
    work.mkdir(parents=True, exist_ok=False)
    inputs = work / "inputs"
    inputs.mkdir()
    (inputs / "examples.jsonl").write_bytes(tr["dataset"]["jsonl"].encode())
    (inputs / "dataset_info.json").write_bytes(dataset_info)
    config = dict(tr["config"], dataset_dir=str(inputs), output_dir=str(work / "checkpoint"))
    (work / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
    save(work / "MANIFEST.json", {"run_id": work.name, "code_commit": execution_commit(),
         "model": model, "cell": tr["cell"], "config": tr["config"], "effective_config": config,
         "dataset": {k: v for k, v in tr["dataset"].items() if k != "jsonl"},
         "dose": tr["dose"], "length_report": tr["length_report"], "original_packet_sha256": packet_hash,
         "versions": versions, "llamafactory_commit": LI_COMMIT, "launcher_sha256": sha256_file(Path(__file__))})
    success = False
    try:
        command = [str(Path(sys.executable).with_name("llamafactory-cli")), "train"]
        if watch_nonfinite:
            command = [sys.executable, "-m", "experiments.p012.a11_addendum6_loss"]
        launch(work, "training", [*command, str(work / "config.yaml")], device, role)
        checkpoint = work / "checkpoint"
        state = json.loads((checkpoint / "trainer_state.json").read_text())
        if state["global_step"] != tr["dose"]["expected_updates"] or not list(checkpoint.glob("*.safetensors")):
            raise RuntimeError("Incomplete training dose or final weights")
        save(work / "CHECKPOINT_FILES.json", [
            {"path": str(f.relative_to(checkpoint)), "bytes": f.stat().st_size, "sha256": sha256_file(f)}
            for f in sorted(checkpoint.rglob("*")) if f.is_file()])
        success = True
    finally:
        save(work / "STATUS.json", {"run_id": work.name, "success": success})


def evaluate(training, ev, versions, eval_attempt, device, role, packet_hash):
    from .scoring import score_generation
    from .termination_summary import summarize
    verify_versions(dict(versions, **{"math-verify": "0.8.0"}))
    if json.loads((training / "MANIFEST.json").read_text())["original_packet_sha256"] != packet_hash:
        raise ValueError("Checkpoint does not belong to this B0 reference cell")
    cfg = dict(ev["config"], model=str(training / "checkpoint"), training_run_id=training.name,
               checkpoint_manifest_sha256=sha256_file(training / "CHECKPOINT_FILES.json"),
               chat_template_file=str(SOURCE / "templates/qwen.jinja"))
    EvalConfig(**cfg).validate()
    work = ROOT / "runs" / (training.name + f"_greedy_v{eval_attempt}")
    work.mkdir(parents=True, exist_ok=False)
    save(work / "config.json", cfg)
    save(work / "REQUEST.json", {"run_id": work.name, "config": cfg, "code_commit": execution_commit(),
         "input_sha256": ev["input_sha256"], "original_packet_sha256": packet_hash,
         "launcher_sha256": sha256_file(Path(__file__)), "source_sha256": ev["source_sha256"]})
    inputs = work / "inputs.jsonl"
    inputs.write_bytes(ev["input_jsonl"].encode())
    start = time.monotonic()
    success = False
    try:
        launch(work, "generation", [sys.executable, "-m", "experiments.p012.evaluation", "--config",
            str(work / "config.json"), "--inputs", str(inputs), "--output", str(work / "generation")], device, role)
        summary = score_generation(inputs, work / "generation", work / "scores")
        termination = summarize(inputs, work / "generation", work / "scores")
        elapsed = time.monotonic() - start
        save(work / "TERMINATION.json", termination)
        train_time = json.loads((training / "TIMING.json").read_text())
        generation_time = json.loads((work / "TIMING.json").read_text())
        save(work / "RESULTS.json", {"run_id": training.name, "gpu": role, "accuracy": summary["accuracy"],
             "all": termination["all"], "math500": termination["math500"],
             "train_wall_seconds": train_time["wall_seconds"], "evaluation_wall_seconds_including_scoring": elapsed,
             "train": train_time, "generation": generation_time, "original_packet_sha256": packet_hash})
        success = True
    finally:
        save(work / "STATUS.json", {"run_id": work.name, "success": success})
    # The same compact endpoint evidence as the grid, omitting weight blobs.
    with zipfile.ZipFile(work / "evidence.zip", "x", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(training.rglob("*")):
            relative = f.relative_to(training)
            if f.is_file() and (relative.parts[0] != "checkpoint" or
                    f.name in {"train_results.json", "all_results.json", "trainer_state.json"}):
                z.write(f, str(Path("training") / relative))
        for f in sorted(work.rglob("*")):
            if f.is_file() and f != work / "evidence.zip":
                relative = f.relative_to(work)
                z.write(f, str(relative if relative.parts[0] in {"scores", "TERMINATION.json", "RESULTS.json"}
                               else Path("evaluation") / relative))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("check", "train", "eval"))
    p.add_argument("task", choices=("gsm8k", "math"))
    p.add_argument("cell", choices=("L", "P"))
    p.add_argument("packet", type=Path)
    p.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    p.add_argument("--eval-attempt", type=int, choices=(1, 2), default=1)
    a = p.parse_args()
    tr, ev, info, versions = frozen_inputs(a.packet, a.task, a.cell)
    if a.phase == "check":
        print(json.dumps({"task": a.task, "cell": a.cell, "rows": tr["dataset"]["rows"],
                          "train_sha256": tr["dataset"]["sha256"], "evaluation_sha256": ev["input_sha256"],
                          "updates": tr["dose"]["expected_updates"], "questions": ev["config"]["batch_size"]}))
        return
    os.umask(0o077)
    work = ROOT / "training" / f"a11_b0_{a.task}_{a.cell.lower()}_s17_v{a.attempt}"
    device = 0 if a.task == "gsm8k" else 1
    args = (device, f"GPU-{device + 1}", PACKETS[a.task, a.cell])
    if a.phase == "train":
        train(work, tr, info, *args)
    else:
        evaluate(work, ev, versions, a.eval_attempt, *args)


if __name__ == "__main__":
    main()
