"""Finite C1 worker. Run with one physical device and a separate publication consumer."""
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import traceback

from experiments.p012 import a11_addendum9 as tr
from experiments.p012.local_b0 import launch
from experiments.p012.evaluation import execution_commit, sha256_file
from operations.p012 import a11_addendum9_gate as gate
from operations.p012 import a11_addendum9_evidence as ev, a11_note1_queue as note
from operations.p012.a11_addendum9_analysis import outer_rate

ROOT = tr.ROOT
QI, LI = tr.FAMILIES
ORDER = (("gsm8k", QI), ("gsm8k", LI), ("math", LI), ("math", QI))
ARMS = ("L", "P", "K8", "R")
EVAL = "experiments.p012.a11_addendum9_eval"
INFRA = ("cuda driver error", "cuda error: out of memory", "cuda out of memory",
         "no space left on device", "stale file handle", "input/output error",
         "nccl system error", "connection reset by peer", "transport endpoint is not connected")


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def announce(event, **fields):
    item = dict(time=now(), event=event, **fields)
    print(json.dumps(item), flush=True)
    with (ROOT / "events.jsonl").open("a") as f:
        print(json.dumps(item), file=f)


def base_grid(task, model, draw):
    items = [(model, task, draw, a, r) for r in reversed(tr.RATES[task]) for a in ARMS]
    if tr.FIRST in items:
        items.remove(tr.FIRST)
        items.insert(0, tr.FIRST)
    return items


def boundary(task, model, arm, rows):
    counts = {float(row["lr"]):row["val_correct"] for row in rows
              if row["draw"] == tr.DRAWS[0] and row["arm"] == arm and row["task"] == task
              and row["model"] == model and row["epoch"] == (16 if arm == "R" else 2)}
    extra = outer_rate(task, counts)
    if extra != tr.extension(task, counts):
        raise ValueError("Independent boundary selectors disagree")
    return dict(draw=tr.DRAWS[0], model=model, task=task, cell=arm, extra_lr=extra,
                validation_correct={str(k):v for k,v in counts.items()})


def forecast(seconds):
    # Preserve the protocol's relative costs for unobserved student-task pairs.
    # Add the upper estimate of five extra hours for first-draw boundary extensions.
    ratio = seconds / (3.2 * 3600)
    estimate = ratio * (3*(3.2 + 2.3 + 4.7 + 4.1) + 5)
    return dict(first_group_gpu_seconds=seconds, fits=12, snapshots=21, reference_hours=3.2,
                expected_expansion_hours_before_scaling=5, multiplier=ratio,
                projected_gpu_hours=estimate, prior_advisory_hours=60, above_prior_threshold=estimate > 60,
                scope="C1 original work including expected extensions, excluding Note 1 and reconstruction",
                limit=None, stop=False)


def retryable(directory, logfile):
    if (directory / "SCIENTIFIC_FAILURE.json").exists():
        raise RuntimeError("Scientific check failed. No replay.")
    text = logfile.read_text(errors="replace")[-8192:].lower() if logfile.exists() else ""
    return next((x for x in INFRA if x in text), None)


def hold_for_space(gib):
    waiting = False
    while shutil.disk_usage(ROOT / "training").free < gib * 2**30:
        if not waiting:
            announce("waiting_for_publication", required_gib=gib)
            waiting = True
        if dt.datetime.now(dt.timezone.utc) >= gate.DEADLINE or (ROOT / "HOLD").exists():
            raise RuntimeError("Admission closed")
        time.sleep(10)
    gate.admit(gib)


def train(item, trigger):
    for attempt in (1, 2):
        run = tr.run_id(*item, attempt=attempt)
        work = ROOT / "training" / run
        if not work.exists():
            if item == tr.FIRST:
                raise RuntimeError("The control belongs to the separate paired launcher")
            hold_for_space(32 if item[3] == "R" else 10)
            announce("training", run=run)
            log = ROOT / "logs" / (run + ".log")
            with log.open("x") as f:
                subprocess.run(gate.command(item, attempt, boundary=trigger), env=gate.environment("train"),
                               stdout=f, stderr=subprocess.STDOUT)
        if not (work / "STATUS.json").is_file():
            raise RuntimeError("Training interrupted before status. Inspect the existing attempt.")
        if tr.read(work / "STATUS.json")["success"]:
            m = tr.read(work / "MANIFEST.json")
            if m["code_commit"] != execution_commit() or m["c1"] != tr.describe(*item):
                raise RuntimeError("Cannot adopt unbound training")
            return run, attempt, tr.read(work / "TIMING.json")["wall_seconds"]
        reason = retryable(work, work / "training.log")
        if attempt == 2 or not reason or item == tr.FIRST:
            raise RuntimeError("Unresolved training failure " + run)
        announce("infrastructure_retry", phase="train", run=run, reason=reason)


def generate(out):
    python = gate.PY["eval"]
    device = gate.device_uuid(0)
    worker = [python, "-B", "-m", "operations.p012.a11_gpu_exec", "--worker", "0", device,
              python, "-B", "-m", EVAL, "generate", str(out)]
    # local_b0.launch always binds a single UUID. The adapter verifies CUDA/NVML identity.
    saved = os.environ.copy()
    environment = gate.environment("eval")
    try:
        os.environ.clear()
        os.environ.update(environment)
        launch(out, "generation", worker, 0, "GPU-1")
    finally:
        os.environ.clear()
        os.environ.update(saved)


def evaluate(req, run=None, retry_used=False):
    base = run or f"base_{req['model']}_{req['task']}"
    for attempt in (1, 2):
        name = base + ("" if attempt == 1 else "_retry")
        out = ROOT / "evaluations" / name
        if not out.exists():
            if not run:
                gate.admit(0)
            out.mkdir()
            tr.save(out / "REQUEST.json", req)
            announce("generating", endpoint=name)
            try:
                generate(out)
            except subprocess.CalledProcessError:
                pass
        if tr.read(out / "REQUEST.json") != req:
            raise RuntimeError("Cannot adopt mismatched evaluation")
        timing = tr.read(out / "TIMING.json")
        if not timing["success"]:
            reason = retryable(out, out / "generation.log")
            if attempt == 2 or retry_used or not reason:
                raise RuntimeError("Unresolved generation failure " + name)
            announce("infrastructure_retry", phase="eval", run=name, reason=reason)
            continue
        path = out / ("row.json" if run else "baseline.json")
        if not path.exists():
            announce("scoring", endpoint=name)
            with (out / "scoring.log").open("a") as f:
                subprocess.run([gate.PY["eval"], "-B", "-m", EVAL, "score", str(out)],
                               env=gate.environment("eval"), check=True, stdout=f, stderr=subprocess.STDOUT)
        signal = ROOT / "completed" / (name + ".json")
        if not signal.exists():
            ev.package(ROOT, out, run)
            announce("evidence_ready", endpoint=name)
        if tr.read(signal)["row_sha256"] != sha256_file(path):
            raise RuntimeError("Score changed after evidence capture")
        if (ROOT/"note1/REQUIRED").exists():
            note.measure(name, announce)
        return tr.read(path), timing["wall_seconds"], attempt == 2


def fit(item, trigger=None):
    run, attempt, seconds = train(item, trigger)
    model, task, draw, arm, lr = item
    retried = attempt == 2
    for epoch in ((2, 4, 8, 16) if arm == "R" else (2,)):
        snap = run + (f"_step{epoch*64}" if arm == "R" and epoch != 16 else "")
        req = dict(task=task, model=model, draw=draw, arm=arm, lr=lr, epoch=epoch, attempt=attempt)
        row, duration, repeated = evaluate(req, snap, retried)
        seconds += duration
        retried |= repeated
    return row, seconds


def run_queue():
    gate.check()
    if ROOT == tr.ROOT or (ROOT/"note1/REQUIRED").exists():
        note.check()
    proof = tr.read(ROOT / "CONTROL_PASS.json")
    if not proof["pass"] or proof["code_commit"] != execution_commit():
        raise RuntimeError("No valid paired control")
    for task, model in ORDER:
        if (ROOT / f"ASSIGNED_ELSEWHERE_{task}_{model}").exists():
            announce("delegated_block", task=task, model=model)
            continue
        decisions = {}
        for draw in tr.DRAWS:
            rows, seconds = [], 0.
            for item in base_grid(task, model, draw):
                row, cost = fit(item)
                rows.append(row)
                seconds += cost
            if draw == tr.DRAWS[0]:
                for arm in ARMS:
                    decision = boundary(task, model, arm, rows)
                    dest = ROOT / "decisions" / f"{task}_{model}_{arm}.json"
                    ev.publish(dest, ev.encode(decision))
                    decisions[arm] = (decision["extra_lr"], dest)
                if (task, model) == ORDER[0]:
                    f = forecast(seconds)
                    ev.publish(ROOT / "decisions/FIRST_FORECAST.json", ev.encode(f))
                    announce("forecast", **f)
                evaluate(dict(model=model, task=task, epoch=0))
                if (task,model) == ORDER[0] and (ROOT/"note1/REQUIRED").exists():
                    note.recover(announce,hold_for_space)
            for arm, (rate, trigger) in decisions.items():
                if rate is not None:
                    fit((model, task, draw, arm, rate), trigger)
            announce("draw_complete", task=task, model=model, draw=draw)
        announce("block_complete", task=task, model=model)
    announce("finished")


if __name__ == "__main__":
    os.umask(0o077)
    (ROOT / "decisions").mkdir(exist_ok=True)
    with (ROOT / "gpu0.lock").open("a+") as lock:
        # The first paired launcher holds this same lock across both trajectories.
        announce("waiting_for_control")
        fcntl.flock(lock, fcntl.LOCK_EX)
        announce("checking_admission")
        try:
            run_queue()
        except BaseException:
            announce("stopped", detail=traceback.format_exc()[-1700:])
            raise
