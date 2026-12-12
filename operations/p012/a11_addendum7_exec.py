"""Run one registered Addendum 7 phase with a clean commit and an explicit A800 route."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from experiments.p012 import a11_addendum7 as reg, a11_grid as grid
from operations.p012.a11_addendum6_exec import TRANSPORT, TRANSPORT_SHA
from operations.p012.a11_gpu_exec import device_uuid

DEVICES = {0: "GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb", 1: "GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08"}


def route(phase, a, seed, attempt, eval_attempt, device=0, reg=reg):
    mode = reg.disposition(a, seed)
    if device not in DEVICES:
        raise ValueError("Unknown physical device")
    if device == 1:
        grid.route_device(a, seed, device)
    if a.device != 0 or phase not in {"train", "greedy", "sampled", "check"}:
        raise ValueError("Invalid numeric grid route")
    if phase == "train" and mode == "untuned":
        raise ValueError("Untuned models receive greedy evaluation only")
    if phase != "check" and mode == "reuse_b0":
        raise ValueError("B0 endpoints cannot be rerun")
    if phase == "sampled" and not reg.samples(a):
        raise ValueError("Unregistered sampled evaluation")
    if phase in ("greedy", "sampled"):
        cmd = [sys.executable, str(TRANSPORT), "a11_grid", "eval"]
    else:
        cmd = [sys.executable, "-m", "experiments.p012.a11_grid", phase]
    cmd += [a.name, "--seed", str(seed), "--attempt", str(attempt), "--eval-attempt", str(eval_attempt)]
    if device == 1:
        cmd += ["--addendum7-device", "1"]
    return cmd + (["--sampled"] if phase == "sampled" else [])


def verify_device(index):
    if index not in DEVICES or device_uuid(index) != DEVICES[index]:
        raise ValueError("Device index and approved A800 UUID differ")
    return DEVICES[index]


def main(reg=reg, entry=Path(__file__)):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("check", "train", "greedy", "sampled"))
    cells = {a.name: a for a in reg.registered(grid.Arm)}
    parser.add_argument("arm", choices=cells)
    parser.add_argument("--seed", type=int, choices=(17, 29), required=True)
    parser.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    parser.add_argument("--eval-attempt", type=int, choices=(1, 2), default=1)
    parser.add_argument("--device", type=int, choices=(0, 1), default=0)
    parser.add_argument("--references", type=Path, default=grid.REPORT)
    parser.add_argument("--private", type=Path, default=grid.ROOT / "private")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    a = cells[args.arm]
    cmd = route(args.phase, a, args.seed, args.attempt, args.eval_attempt, args.device, reg)
    cmd += ["--references", str(args.references), "--private", str(args.private)]
    if args.phase != "check":
        science = grid.provenance()["git_head"]
        uuid = verify_device(args.device)
        if grid.sha256_file(TRANSPORT) != TRANSPORT_SHA:
            raise ValueError("The reviewed generation transport changed")
        os.environ["P012_TRANSPORT_COMMIT"] = science
        tag = f"{reg.key(a, args.seed)}_v{args.attempt}_{args.phase}_v{args.eval_attempt}"
        receipt = args.receipt or grid.ROOT / "routes" / (tag + ".json")
        receipt.parent.mkdir(parents=True, exist_ok=True)
        record = {"phase": args.phase, "arm": args.arm, "seed": args.seed, "physical_index": args.device,
                  "expected_gpu_uuid": uuid, "attempt": args.attempt, "eval_attempt": args.eval_attempt,
                  "git_head": science, "entry_sha256": grid.sha256_file(entry),
                  "generation_transport_sha256": TRANSPORT_SHA if args.phase != "train" else None}
        line = json.dumps(record, sort_keys=True)
        with receipt.open("x") as stream:
            print(line, file=stream)
        print(line, file=sys.stderr, flush=True)
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main())
