"""Run the remaining seven A11 endpoints on a restarted single-A800 instance."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


SCIENCE = "5fd386d49beb7afde4c0bb89070299dd575e6000"
TRANSPORT = "5fee21ccdc7652337747c4c150dbecd5d26e34a6"
TRANSPORT_FILE = Path("/p012/transport-5fee21cc/operations/p012/a11_gpu_exec.py")
TRANSPORT_SHA = "9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc"
D0_SHA = "b1ea23741eb7c8e9382e2bb12f13d9eaf0fa866216cc380a96fe2bd6255d5e75"
SEEDS = {
    **{f"d_m2_llama_instruct_math_p{p}_k1_e2": 17 for p in (512, 4096, 16384, 65536)},
    **{f"d_g1_llama_base_gsm8k_p{p}_k1_e2": 29 for p in (512, 4096, 16384)},
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("check", "train", "eval"))
    parser.add_argument("arm", choices=SEEDS)
    parser.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    parser.add_argument("--eval-attempt", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()

    if hashlib.sha256(TRANSPORT_FILE.read_bytes()).hexdigest() != TRANSPORT_SHA:
        raise RuntimeError("Evaluation transport differs from the approved source")
    sys.path.insert(0, str(TRANSPORT_FILE.parent))
    import a11_gpu_exec as transport

    source = Path(__file__).resolve()
    routing = transport.checkout(source.parent, "P012_ROUTING_COMMIT")
    science = transport.checkout(Path.cwd(), "P012_CODE_COMMIT")
    handoff = transport.checkout(TRANSPORT_FILE.parent, "P012_TRANSPORT_COMMIT")
    if science != SCIENCE or handoff != TRANSPORT or Path(transport.__file__).resolve() != TRANSPORT_FILE:
        raise RuntimeError("Unexpected scientific or evaluation transport checkout")
    info = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,uuid,name", "--format=csv,noheader"], text=True
    ).strip().splitlines()
    if len(info) != 1:
        raise RuntimeError("Expected exactly one allocated A800")
    index, uuid, name = (s.strip() for s in info[0].split(","))
    if index != "0" or "A800" not in name or "80GB" not in name:
        raise RuntimeError("Expected the 80 GB A800 at ordinal zero")

    sys.path.insert(0, str(Path.cwd()))
    from experiments.p012 import a11_grid, local_b0

    if a11_grid.arms()[args.arm].device != 1:
        raise RuntimeError("Expected the registered second-device D lane")
    a11_grid.Arm.device = property(lambda self: 0)
    seed = SEEDS[args.arm]
    argv = [args.phase, args.arm, "--seed", str(seed), "--private", "/p012/private",
            "--references", "/p012/src/reports/p012_20261111", "--d0-stats-sha", D0_SHA,
            "--attempt", str(args.attempt), "--eval-attempt", str(args.eval_attempt)]
    receipt = dict(phase=args.phase, arm=args.arm, seed=seed, attempt=args.attempt,
                   eval_attempt=args.eval_attempt, routing_head=routing, scientific_head=science,
                   transport_head=handoff, routing_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                   transport_sha256=TRANSPORT_SHA, registered_ordinal=1, physical_index=0,
                   gpu_uuid=uuid, model=name)
    print(json.dumps(receipt, sort_keys=True), file=sys.stderr, flush=True)
    if args.phase == "eval":
        # The grid was imported above. Resolve its launch alias after the
        # approved transport installs its generation wrapper in local_b0.
        def launch(*positional, **keywords):
            return local_b0.launch(*positional, **keywords)

        a11_grid.launch = launch
        sys.argv = [str(TRANSPORT_FILE), "a11_grid", *argv]
        transport.main()
    else:
        sys.argv = [a11_grid.__file__, *argv]
        a11_grid.main()


if __name__ == "__main__":
    os.umask(0o077)
    main()
