"""Reproduce the Addendum 7 CPU checks from published evidence and the native data receipt."""
import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from experiments.p012 import a11_addendum7 as reg, a11_grid as grid, a11_v1 as v1
from experiments.p012.a11_addendum6_run import public_config
from experiments.p012.a11_grid_data import read
from operations.p012.a11_addendum6_review import record, v1_source_comparison


def recipe_path(a, reports):
    shape = (a.p, a.k, a.e)
    if shape in reg.SHAPES.values() or shape == reg.T2["S4"]:
        name = {**{v: k for k, v in reg.SHAPES.items()}, reg.T2["S4"]: "K4"}[shape]
        return reports / f"tier1_{a.model}_{a.task}_s17_v1/{name}_evidence.zip"
    path, = reports.glob(f"a8_???_{a.model}_{a.task}_p{a.p}_k{a.k}_e{a.e}_s17_20261114_v1_results/evidence.zip")
    return path


def sources(cells, reports, private, native):
    data = reg.m1 if native["task"] == "math" else reg.data
    recipes = {}
    files = {}
    for a in cells:
        key = reg.recipe_key(a)
        if key in recipes:
            continue
        path = recipe_path(a, reports)
        with ZipFile(path) as z:
            raw = z.read("training/MANIFEST.json")
            t = json.loads(raw)
            blob = z.read("training/inputs/examples.jsonl")
            spec = data.file_spec(blob, a.task, a.p, a.k)
            if (spec["sha256"], grid.MODEL_IDS[a.model], grid.model_spec(a)["revision"]) != (
                    t["dataset"]["sha256"], t["model"]["repo"], t["model"]["revision"]):
                raise ValueError("Main-grid or A8 file, model or revision differs")
            reg.data.previous.write_once(private / data.relative_source(a.task, a.p, a.k), blob)
            files[f"p{a.p}_k{a.k}"] = spec
            recipes[key] = {**record(path, reports), "dataset_name": t["config"]["dataset"],
                            "training_manifest_sha256": sha256(raw).hexdigest()}
    expected = {f"p{p}_k{k}": digest for (p, k), digest in (reg.m1.HASHES if native["task"] == "math" else reg.data.HASHES["gsm8k"]).items()}
    if (native["protocol"] != reg.data.PROTOCOL or not files.items() <= native["files"].items()
            or {name: row["sha256"] for name, row in native["files"].items()} != expected
            or native["verifier_sha256"] != grid.sha256_file(Path(data.__file__))):
        raise ValueError("Native CPU receipt and released training members differ")
    return {"protocol": reg.data.PROTOCOL, "training_recipes": recipes}


def write(root, name, value):
    (root / name).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def check(a, s, reports, private):
    cmd = [sys.executable, "-m", "operations.p012.a11_addendum7_exec", "check", a.name, "--seed", str(s),
           "--references", str(reports), "--private", str(private)]
    row = json.loads(subprocess.check_output(cmd))
    if (row["arm"], row["seed"], row["training"]["dose"]["expected_updates"]) != (a.name, s, a.p*a.k*a.e//8):
        raise ValueError("Returned a different arm, seed or dose")
    if set(row["training"]["actual_differences"]) - {"learning_rate", "seed", "data_seed"}:
        raise ValueError("Unexpected difference from the original recipe")
    return row


def packet_a(reports, private):
    root = reg.REVIEW_A
    cells = [a for a in reg.registered(grid.Arm) if a.task == "gsm8k"]
    write(root, "SOURCES.json", sources(cells, reports, private, read(root / "DATA.json")))
    specs = read(grid.add4.REVIEW / "V1_CHECKPOINTS.json")
    rows, comparison = [], {}
    for a in cells:
        s = 29 if a.group == "h5" else 17
        row = check(a, s, reports, private)
        rows.append(row)
        if ("sampling_configuration" in row) != (a.group in {"h5", "f1"}):
            raise ValueError("Unexpected sampling scope")
        if not reg.samples(a):
            continue
        ref = "b0_l" if a.family == "qwen" else "d_g1_512_s17"
        _, raw = grid.eval_request(replace(a, p=0), None, reports)
        original = public_config(v1.sampled_config(specs[ref], raw))
        request = row["sampling_configuration"]
        diff = {k for k in original if original[k] != request[k]}
        if set(original) != set(request) or diff - {"model", "revision", "training_run_id", "checkpoint_manifest_sha256"}:
            raise ValueError("V1 decoding differs")
        comparison[reg.key(a, s)] = {"reference": ref, "v1": original, "requested": request, "identity_changes": sorted(diff)}
    counts = Counter(a.group for a in cells)
    seeds = [v1.sample_seed(i, 8, j) for i in range(1319) for j in range(8)]
    if (counts != {"h5": 24, "f1": 6, "t2": 8} or len(comparison) != 30
            or seeds != list(range(20261203, 20261203 + 10552))):
        raise ValueError("Grid count, sampled endpoints or seed rule differs")
    write(root, "CHECKS.json", {"counts": dict(counts), "checks": rows})
    write(root, "SAMPLING.json", {"implementation": v1_source_comparison(), "seed_rule": v1.SEED_RULE,
          "question_draw_seeds": len(seeds), "ordered_seed_sha256": sha256(json.dumps(seeds, separators=(",", ":")).encode()).hexdigest(),
          "requests": comparison})


def packet_b(reports, private):
    root = reg.REVIEW_B
    cells = [a for a in reg.registered(grid.Arm) if a.group == "m1"]
    src = sources(cells, reports, private, read(root / "DATA.json"))
    src["greedy"] = {}
    for a in cells:
        if reg.disposition(a, 17) == "reuse_b0":
            label = "L" if a.p == 512 else "P"
            path = reports / "amendment11_b0_results_v1" / f"math_{label}_evidence.zip"
            src["greedy"][reg.key(a, 17)] = record(path, reports)
    write(root, "SOURCES.json", src)
    rows = [check(a, 17, reports, private) for a in cells]
    counts = Counter(r["disposition"] for r in rows)
    if counts != {"train": 22, "conditional": 8, "reuse_b0": 2} or any(
            r["questions"] != 5000 or "sampling_configuration" in r for r in rows):
        raise ValueError("M1 dose or scope differs")
    write(root, "CHECKS.json", {"counts": dict(counts), "checks": rows})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--references", type=Path, default=grid.REPORT)
    p.add_argument("--private", type=Path, required=True)
    p.add_argument("--packet", choices=("a", "b"), default="a")
    args = p.parse_args()
    (packet_a if args.packet == "a" else packet_b)(args.references, args.private)
