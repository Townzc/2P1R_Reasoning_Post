"""Detached single-invocation host worker. No polling, network requests or retries."""

from __future__ import annotations

import json
import os
import subprocess as sp
import sys
import time
from decimal import Decimal
from pathlib import Path

from . import core as c
from . import gate as g
from . import quality

MODULE = "operations.p012.a11_gsm4b_local.phase"


def child_command(root, arm, phase, fd):
    py = (
        Path("/root/p012-a11-envs/eval/bin/python")
        if phase == "train"
        else g.STAGE / "infer" / "bin" / "python"
    )
    code = Path(__file__).resolve().parents[3]
    search = [str(code)]
    if phase == "train":
        search.insert(0, str(g.STAGE / "trainlib"))
    tmp = root / "cache" / phase
    tmp.mkdir(exist_ok=True, mode=0o700, parents=True)
    env = {
        "PATH": str(py.parent) + ":/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin",
        "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", ""),
        "LANG": "C.UTF-8",
        "HOME": str(tmp),
        "USER": "root",
        "TMPDIR": str(tmp),
        "XDG_CACHE_HOME": str(tmp / "xdg"),
        "TRITON_CACHE_DIR": str(tmp / "triton"),
        "TORCHINDUCTOR_CACHE_DIR": str(tmp / "inductor"),
        "HF_HOME": str(tmp / "hf"),
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "VLLM_NO_USAGE_STATS": "1",
        "VLLM_WORKER_MULTIPROC_METHOD": "spawn",
        "TOKENIZERS_PARALLELISM": "false",
        "OMP_NUM_THREADS": "4",
        "MKL_NUM_THREADS": "4",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": os.pathsep.join(search),
        "CUDA_VISIBLE_DEVICES": "0",
    }
    cmd = [str(py), "-B", "-m", MODULE, str(root / arm), arm, phase, str(fd)]
    return cmd, env, code


def run_child(root, arm, phase, fd):
    cmd, env, code = child_command(root, arm, phase, fd)
    with (root / arm / f"{phase}.log").open("xb") as log:
        sp.run(
            cmd, env=env, cwd=code, check=True, stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT, pass_fds=(fd,)
        )


def verify_phase(work, arm, phase, x):
    obj = c.read(work / f"{phase}.json")
    c.need((obj["arm"], obj["phase"], obj["environment"]) == (arm, phase, g.ENV[phase]), "Wrong phase result")
    if phase == "train":
        quality.validate(work, obj, arm)
        trace = work / "train.jsonl"
        c.need(
            obj["counts"] == c.ADAPTER
            and obj["fused_delta"] is True
            and c.digest(trace) == obj["trace_sha256"],
            "Unbound training",
        )
        c.check_training(list(map(json.loads, trace.read_bytes().splitlines())), x, arm)
        c.need([j["step"] for j in obj["states"]] == list(range(64, c.STEPS[arm] + 1, 64)), "Checkpoint gap")
        for r in obj["states"][-2:]:
            state = work / f"state-{r['step']}.pt"
            c.need(
                c.digest(state) == r["sha256"] and state.stat().st_size == r["bytes"], "Checkpoint binding"
            )
    else:
        path = work / "answers.jsonl"
        c.need(obj["questions"] == c.N and obj["answers_sha256"] == c.digest(path), "Response digest")
        rows = list(map(json.loads, path.read_bytes().splitlines()))
        c.need(len(rows) == c.N, "Missing answers")
        for i, row in enumerate(rows):
            c.check_output(row, i, x["prompts"][i])


def run(root, proof, fd, child=run_child, verify=verify_phase, clock=time.monotonic_ns):
    """Sequential R train, R evaluation, L train, L evaluation. Never branch on quality."""
    g.verify_start(proof)
    x = c.read(root.parent / "private" / "local4_private.json")
    c.verify_input(x, c.BOUND)
    root.mkdir(mode=0o700)
    c.write(root / "START.json", proof)
    events = []
    for arm, phase in g.PHASES:
        work = root / arm
        if phase == "train":
            work.mkdir(mode=0o700)
        active = root / "active.json"
        c.write(active, {"arm": arm, "phase": phase, "parent": os.getpid(), "proof": c.sha(c.enc(proof))})
        started = g.now()
        begin = clock()
        ok = False
        try:
            child(root, arm, phase, fd)
            ok = True
        finally:
            duration = clock() - begin
            c.need(type(duration) is int and duration > 0, "Invalid process clock")
            event = {
                "arm": arm,
                "phase": phase,
                "started_utc": started,
                "finished_utc": g.now(),
                "duration_ns": duration,
                "success": ok,
                "device_index": 0,
            }
            c.write(work / f"{phase}_timing.json", event)
            events.append(event)
        verify(work, arm, phase, x)
        active.unlink()
    return events


def timings(root):
    events = []
    for arm, phase in g.PHASES:
        f = root / arm / f"{phase}_timing.json"
        if f.exists():
            events.append(c.read(f))
    return events


def accounting(proof, events, success):
    g.verify_start(proof)
    c.need(
        [(j["arm"], j["phase"]) for j in events] == g.PHASES[: len(events)]
        and all(e["success"] is True for e in events[:-1]),
        "Invalid phase order",
    )
    c.need(
        not success or (len(events) == 4 and all(e["success"] is True for e in events)),
        "Missing successful phase",
    )
    c.need(
        all(
            e["device_index"] == 0
            and type(e["success"]) is bool
            and type(e["duration_ns"]) is int
            and e["duration_ns"] > 0
            for e in events
        ),
        "Timing integrity",
    )
    duration = Decimal(sum(j["duration_ns"] for j in events)) / 10**9
    used = g.seconds(proof["prior"]["used_seconds"])
    after = duration + used
    return {
        "prior_seconds": str(used),
        "local_seconds": str(duration),
        "used_seconds": str(after),
        "local_hours": float(duration / 3600),
        "cumulative_hours": float(after / 3600),
        "succeeded": success,
        "timings": events,
        "failed_processes": sum(not j["success"] for j in events),
        "cap_hours": 62,
        "exceeded_after_admission": after > c.CAP_SECONDS,
        "tinker_cost_usd": "0",
    }


def main():
    from operations.p012 import a11_addendum9_gate as old
    from operations.p012 import a11_addendum10_uptime as clock

    os.umask(0o077)
    c.need(
        __debug__ and "TINKER_API_KEY" not in os.environ and len(sys.argv) == 1,
        "Use the reviewed host entry point",
    )
    ticket = c.read(g.STAGE / "ticket.json")
    root = g.STAGE / c.FAMILY
    with old.lock() as lock:
        proof = g.admit(ticket)
        g.verify_start(proof)
        g.SCRATCH.mkdir(mode=0o700)
        try:
            events = run(root, proof, lock.fileno())
            data = accounting(proof, events, True)
            uptime = clock._interval(g.A9, previous=proof["decision"]["admitted_utc"])
            c.write(root / "DONE.json", {"accounting": data, "uptime": uptime})
        except BaseException as exc:
            if root.is_dir() and not (root / "DONE.json").exists():
                record = accounting(proof, timings(root), False)
                c.write(
                    root / "FAILED.json",
                    {
                        "error": type(exc).__name__,
                        "accounting": record,
                        "uptime": clock._interval(g.A9, previous=proof["decision"]["admitted_utc"]),
                    },
                )
            raise


if __name__ == "__main__":
    main()
