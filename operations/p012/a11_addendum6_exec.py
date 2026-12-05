"""Single-device entry for the reviewed Addendum 6 phases and their route receipts."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from experiments.p012 import a11_grid as grid, a11_addendum6 as reg

TRANSPORT = Path(__file__).with_name("a11_gpu_exec.py")
TRANSPORT_SHA = "9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc"


def route(phase, arm, seed, attempt, eval_attempt):
    if seed != 17 and (seed != 29 or not reg.secondary_seed(arm)):
        raise ValueError("Training seed outside the registered scope")
    if arm.group not in reg.GROUPS or arm.device != 0:
        raise ValueError("Only registered Addendum 6 cells on device 0")
    mode = reg.disposition(arm, seed)
    if phase == "train" and mode not in ("train", "conditional"):
        raise ValueError("No training for this endpoint")
    if phase == "greedy" and mode in ("retained_h1_h2", "reuse_b0"):
        raise ValueError("Use the released greedy evidence")
    ev = phase in ("greedy", "sampled")
    if phase == "sampled" and not reg.samples(arm):
        raise ValueError("No registered sampling for this endpoint")
    argv = ([sys.executable, str(TRANSPORT), "a11_grid", "eval"] if ev else
            [sys.executable, "-m", "experiments.p012.a11_grid", phase])
    argv.extend([arm.name, "--seed", str(seed), "--attempt", str(attempt), "--eval-attempt", str(eval_attempt)])
    if phase == "sampled":
        argv.append("--sampled")
    return argv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("check", "train", "greedy", "sampled"))
    cells = {a.name: a for a in reg.registered(grid.Arm)}
    parser.add_argument("arm", choices=cells)
    parser.add_argument("--seed", type=int, choices=(17, 29), default=17)
    parser.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    parser.add_argument("--eval-attempt", type=int, choices=(1, 2), default=1)
    parser.add_argument("--references", type=Path, default=grid.REPORT)
    parser.add_argument("--private", type=Path, default=grid.ROOT / "private")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    arm = cells[args.arm]
    command = route(args.phase, arm, args.seed, args.attempt, args.eval_attempt)
    command.extend(["--references", str(args.references), "--private", str(args.private)])
    if args.phase != "check":
        science = grid.provenance()["git_head"]
        if hashlib.sha256(TRANSPORT.read_bytes()).hexdigest() != TRANSPORT_SHA:
            raise ValueError("Generation transport changed")
        # Both the checked transport and the science entry reside in this reviewed checkout.
        os.environ["P012_TRANSPORT_COMMIT"] = science
        key = f"{reg.key(arm, args.seed)}_v{args.attempt}_{args.phase}_v{args.eval_attempt}"
        receipt = args.receipt or grid.ROOT / "routes" / (key + ".json")
        receipt.parent.mkdir(parents=True, exist_ok=True)
        record = {"phase": args.phase, "arm": args.arm, "seed": args.seed, "physical_index": 0,
                  "attempt": args.attempt, "eval_attempt": args.eval_attempt, "git_head": science,
                  "entry_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  "generation_transport_sha256": TRANSPORT_SHA if args.phase != "train" else None}
        line = json.dumps(record, sort_keys=True)
        with receipt.open("x") as stream:
            print(line, file=stream)
        print(line, file=sys.stderr, flush=True)
    return subprocess.run(command).returncode


if __name__ == "__main__":
    sys.exit(main())
