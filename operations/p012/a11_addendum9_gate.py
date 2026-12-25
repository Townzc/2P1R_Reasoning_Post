"""Preflight and launch the one-card Addendum 9 control on isolated storage."""
from pathlib import Path
import datetime as dt
import fcntl
import json
import os
import shutil
import subprocess
import sys
from zoneinfo import ZoneInfo

from experiments.p012 import a11_addendum9 as tr, a11_addendum9_eval as ev
from experiments.p012.evaluation import execution_commit, sha256_file
from operations.p012.a11_gpu_exec import device_uuid

ROOT = tr.ROOT
PY = {phase: f"/root/p012-a11-envs/{phase}/bin/python" for phase in ("train", "eval")}
DEADLINE = dt.datetime(2027, 1, 4, tzinfo=ZoneInfo("America/Los_Angeles"))
TRAIN_VOLUME = Path("/root/autodl-fs/.p012-a11-c1-20261225/training")


def lock():
    f = (ROOT / "gpu0.lock").open("a+")
    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return f


def admit(required):
    if dt.datetime.now(dt.timezone.utc) >= DEADLINE or (ROOT / "HOLD").exists():
        raise RuntimeError("C1 admission closed")
    if (ROOT / "training").resolve() != TRAIN_VOLUME.resolve() or TRAIN_VOLUME.is_symlink():
        raise ValueError("Unexpected training mount")
    if shutil.disk_usage(ROOT / "training").free < required * 2**30 or shutil.disk_usage(ROOT).free < 4 * 2**30:
        raise RuntimeError("Insufficient storage")
    if (ROOT / "device").read_text().strip() != device_uuid(0):
        raise ValueError("Wrong physical device")


def environment(phase):
    tmp = ROOT / "tmp"
    return dict(HOME="/root", USER="root", LANG="C.UTF-8",
                PATH=str(Path(PY[phase]).parent)+":/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin",
                LD_LIBRARY_PATH=os.environ.get("LD_LIBRARY_PATH", ""), TMPDIR=str(tmp),
                XDG_CACHE_HOME=str(ROOT / "cache"), HF_HOME=str(ROOT / "cache/hf"), HF_HUB_CACHE="/p012/hf",
                PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                HF_HUB_DISABLE_TELEMETRY="1", P012_CODE_COMMIT=execution_commit(), VLLM_NO_USAGE_STATS="1",
                **(tr.DETERMINISTIC_ENV if phase == "train" else {}))


def command(item, attempt=1, reference=False, boundary=None):
    model, task, draw, arm, lr = item
    cmd = [PY["train"], "-B", "-m", "experiments.p012.a11_addendum9", "reference" if reference else "train",
           "--model", model, "--task", task, "--draw", str(draw), "--cell", arm, "--lr", str(lr),
           "--device", "0", "--attempt", str(attempt)]
    if boundary:
        cmd.extend(["--boundary", str(boundary)])
    return cmd


def check(only_first=False):
    if Path.cwd().resolve() != (ROOT / "code").resolve():
        raise ValueError("Run from the deployed commit")
    proof = tr.read(ev.REVIEW / "BINDINGS.json")
    for name, digest in proof["source_sha256"].items():
        if sha256_file(Path(name)) != digest:
            raise ValueError("Source drift: " + name)
    for key, digest in proof["input_sha256"].items():
        if sha256_file(Path(key)) != digest:
            raise ValueError("Input manifest drift")
    cases = tr.read(ev.REVIEW / "CHECKS.json")
    if len(cases) != 240 or sum(s["disposition"] == "train" for s in cases) != 144:
        raise ValueError("Incomplete grid")
    verified = []
    for item, spec in zip(tr.registered(), cases, strict=True):
        if only_first and item != tr.FIRST:
            continue
        spec.pop("historical_manifest_sha256")
        if tr.describe(*item) != spec:
            raise ValueError("Native check differs from reviewed training request")
        verified.append(spec["run_id"])
    if not verified:
        raise ValueError("Control absent")
    for model in ev.MODELS:
        for task in ev.COUNTS:
            ev.inputs(model, task, ROOT)
    print("Verified native requests", len(verified), execution_commit(), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["check"]:
        check()
    elif sys.argv[1:] == ["control"]:
        with lock():
            check(only_first=True)
            admit(32)
            if subprocess.check_output(["nvidia-smi","--query-compute-apps=pid","--format=csv,noheader"]).strip():
                raise ValueError("GPU busy")
            for ref in (True, False):
                print(dt.datetime.now(dt.timezone.utc).isoformat(), "reference" if ref else "train", flush=True)
                subprocess.run(command(tr.FIRST, reference=ref), check=True, env=environment("train"))
            print("Control passed", flush=True)
    else:
        raise SystemExit("Choose check or control")
