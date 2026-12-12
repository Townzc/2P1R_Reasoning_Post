"""Launch one B4 cell on a verified A800 with the original B3 memory and generation adapters."""
import argparse
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import subprocess
import sys

from experiments.p012 import a11_b4 as b4, a11_l2 as l2, a11_logiqa as b3, local_b0
from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_b3_adam_transport as adam
from operations.p012.a11_addendum7_exec import TRANSPORT, TRANSPORT_SHA, verify_device
from operations.p012.a11_gpu_exec import checkout

MODULE = "operations.p012.a11_addendum7_b4_exec"
ALLOCATOR = "expandable_segments:True"
PROBE = b3.REPORT / "amendment11_b3_memory_review_v1/probe.py"


def ram():
    host = next(int(line.split()[1])*1024 for line in Path("/proc/meminfo").read_text().splitlines()
                if line.startswith("MemAvailable:"))
    candidates = [host]
    for folder, limit, usage in [("/sys/fs/cgroup", "memory.max", "memory.current"),
                                 ("/sys/fs/cgroup/memory", "memory.limit_in_bytes", "memory.usage_in_bytes")]:
        path = Path(folder) / limit
        if path.exists() and path.read_text().strip() != "max":
            candidates.append(int(path.read_text()) - int((Path(folder) / usage).read_text()))
    if min(candidates) < 32 * 2**30:
        raise RuntimeError("B3 CPU offload requires 32 GiB available RAM")
    return {"effective_available_bytes": min(candidates), "required_bytes": 32 * 2**30}


def probe(uuid):
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": uuid, "PYTHONPATH": str(Path.cwd())}
    result = json.loads(subprocess.check_output([sys.executable, "-B", str(PROBE), "cuda"], env=env))
    if (result["bitwise_matches"], result["device"], result["optimizer_steps"]) != (66, "cuda", 6):
        raise ValueError("B3 CUDA parity probe failed")
    return result


def adapter(c, science):
    trainer = str(Path(sys.executable).with_name("llamafactory-cli"))
    original = local_b0.launch
    os.environ.update(PYTORCH_CUDA_ALLOC_CONF=ALLOCATOR, P012_B4_ADAPTER=b4.ADAPTER)

    def launch(work, phase, command, device, role):
        if (phase != "training" or work != c.train_dir or device != c.device
                or command != [trainer, "train", str(work / "config.yaml")]):
            raise ValueError("Unregistered AdamW training route")
        c.verify_training(science)
        cmd = [sys.executable, "-B", "-m", MODULE, "worker", *cell_args(c)]
        original(work, phase, cmd, device, role)

    local_b0.launch = launch
    try:
        sys.argv = [b3.__file__, "train", c.family, *cell_args(c)]
        b3.main()
    finally:
        local_b0.launch = original


def worker(c, science, uuid):
    import yaml
    run = c.train_dir
    cfg = run / "config.yaml"
    c.verify_training(science)
    expected = b3.read(run / "MANIFEST.json")["effective_config"]
    if (yaml.safe_load(cfg.read_text()) != expected or os.environ["CUDA_VISIBLE_DEVICES"] != uuid
            or os.environ["PYTORCH_CUDA_ALLOC_CONF"] != ALLOCATOR or os.environ["P012_B4_ADAPTER"] != b4.ADAPTER):
        raise ValueError("B4 worker lost device, allocator, adapter or configuration binding")
    steps = c.check()["dose"]["expected_updates"]
    entry, = [e for e in distribution("llamafactory").entry_points
              if e.group == "console_scripts" and e.name == "llamafactory-cli"]
    stats = {}
    try:
        with adam.park_adam_moments("cuda", steps) as stats:
            sys.argv = [str(Path(sys.executable).with_name("llamafactory-cli")), "train", str(cfg)]
            try:
                result = entry.load()()
            except SystemExit as stop:
                result = stop.code
            if result not in (None, 0):
                raise RuntimeError(f"Trainer returned {result}")
    finally:
        local_b0.save(run / "ADAM_STATE_TRANSPORT.json",
                      dict(stats, science_commit=science, adapter_sha256=b4.ADAPTER, allocator=ALLOCATOR,
                           entry_sha256=sha256_file(Path(__file__)), physical_index=c.device, gpu_uuid=uuid))


def cell_args(c):
    prefix = ["--addendum8"] if isinstance(c, l2.Cell) else []
    return prefix + ["--arm", c.arm, "--learning-rate", str(c.rate), "--training-seed", str(c.seed),
            "--device", str(c.device), "--attempt", str(c.attempt), "--eval-attempt", str(c.eval_attempt),
            "--private", str(local_b0.ROOT / "private"), "--assets", str(local_b0.ROOT / "assets")]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("check", "train", "greedy", "worker"))
    p.add_argument("--addendum8", action="store_true")
    p.add_argument("--arm", required=True)
    p.add_argument("--training-seed", type=int, required=True)
    p.add_argument("--learning-rate", type=float, required=True)
    p.add_argument("--device", type=int, required=True)
    p.add_argument("--attempt", type=int, default=1)
    p.add_argument("--eval-attempt", type=int, default=1)
    p.add_argument("--private", type=Path, choices=(local_b0.ROOT / "private",))
    p.add_argument("--assets", type=Path, choices=(local_b0.ROOT / "assets",))
    args = p.parse_args()
    registry = l2 if args.addendum8 else b4
    c = registry.Cell(args.arm, args.learning_rate, args.training_seed, args.device, args.attempt, args.eval_attempt)
    os.umask(0o077)
    if sha256_file(adam.SCRIPT) != b4.ADAPTER or sha256_file(TRANSPORT) != TRANSPORT_SHA:
        raise ValueError("B3 training or generation transport changed")
    if args.phase == "check":
        sys.argv = [b3.__file__, "check", c.family, *cell_args(c)]
        return b3.main()
    science = checkout(Path.cwd(), "P012_CODE_COMMIT")
    uuid = verify_device(c.device)
    if args.phase == "worker":
        return worker(c, science, uuid)
    registry.trigger(c, local_b0.ROOT / "private", science)
    record = {**c.binding, "git_head": science, "expected_gpu_uuid": uuid, "phase": args.phase,
              "entry_sha256": sha256_file(Path(__file__)), "attempt": c.attempt, "eval_attempt": c.eval_attempt,
              "generation_transport_sha256": TRANSPORT_SHA if args.phase == "greedy" else None}
    if args.phase == "train":
        student = "qwen_instruct" if c.family == "qwen" else "llama_instruct"
        record["storage"] = b4.check_space(student, c.train_dir.parent, c.result_dir.parent)
        record.update(host_ram=ram(), adam_adapter_sha256=b4.ADAPTER, parity=probe(uuid))
    dest = local_b0.ROOT / "routes" / f"{c.train_dir.name[4:]}_{args.phase}_v{c.eval_attempt}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    local_b0.save(dest, record)
    print(json.dumps(record, sort_keys=True), file=sys.stderr, flush=True)
    if args.phase == "train":
        return adapter(c, science)
    os.environ["P012_TRANSPORT_COMMIT"] = science
    cmd = [sys.executable, str(TRANSPORT), "a11_logiqa", "infer", c.family, *cell_args(c)]
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main())
