"""Rebuild Addendum 6 CPU preflight from published training and evaluation evidence."""
import argparse
import ast
from collections import Counter
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from experiments.p012 import a11_grid as grid, a11_addendum6 as reg, a11_v1 as v1
from experiments.p012.a11_grid_data import read
from experiments.p012.evaluation import sha256_file
from operations.p012.a11_b1_replication import archive


@lru_cache(None)
def record(path, reports):
    return {"archive": path.relative_to(reports).as_posix(), "sha256": sha256_file(path)}


def sources(reports, private):
    greedy, recipes = {}, {}
    for name, shape in reg.SHAPES.items():
        for rate in (3e-6, 1e-5, 3e-5):
            arm = grid.Arm("h3", reg.ANCHOR, "gsm8k", *shape, lr=rate)
            group = "h1" if rate != 1e-5 and name in ("P", "R") else "h2"
            suffix = arm.name.split("_gsm8k_")[1]
            greedy[reg.key(arm, 17)] = record(archive(reports, group, arm.model, arm.task, suffix, 17), reports)
        for model in (reg.ANCHOR, *reg.OTHERS):
            arm = grid.Arm("h4", model, "gsm8k", *shape)
            recipes[reg.recipe_key(arm)] = reports / f"tier1_{model}_gsm8k_s17_v1/{name}_evidence.zip"
            if model == "qwen_instruct" and name in ("L", "P"):
                greedy[reg.key(arm, 17)] = record(reports / f"amendment11_b0_results_v1/gsm8k_{name}_evidence.zip", reports)
    for shape in (*reg.SOLUTIONS, *reg.EPOCHS):
        arm = grid.Arm("t1", reg.ANCHOR, "gsm8k", *shape)
        if shape in reg.EPOCHS:
            path = archive(reports, "e1", arm.model, arm.task, arm.name.split("_gsm8k_")[1], 17)
            greedy[reg.key(arm, 17)] = record(path, reports)
        else:
            name, digest = reg.data.ARCHIVES[arm.p, arm.k]
            path = reports / name
            if record(path, reports)["sha256"] != digest:
                raise ValueError("K4 or A8 archive hash differs")
        recipes[reg.recipe_key(arm)] = path
    indexed = {}
    for key, path in recipes.items():
        with ZipFile(path) as z:
            t = json.loads(z.read("training/MANIFEST.json"))
            p, k = t["dose"]["parents"], t["dose"]["paths_per_parent"]
            blob = z.read("training/inputs/examples.jsonl")
            spec = reg.data.file_spec(blob, p, k)
            if spec["sha256"] != t["dataset"]["sha256"]:
                raise ValueError("Reference training data does not match its manifest")
            reg.data.write_once(private / reg.data.relative_source(p, k), blob)
            indexed[key] = {**record(path, reports), "dataset_name": t["config"]["dataset"],
                            "training_manifest_sha256": hashlib.sha256(z.read("training/MANIFEST.json")).hexdigest()}
    native = read(reg.REVIEW / "DATA.json")
    for p, k in reg.data.HASHES:
        _, verified = reg.data.bound_data(private, p, k)
        if not verified.items() <= native["files"][f"p{p}_k{k}"].items():
            raise ValueError("Local published data differs from native A800 CPU receipt")
    if native["verifier_sha256"] != sha256_file(Path(reg.data.__file__)):
        raise ValueError("A800 used a different data verifier")
    return {"protocol": reg.data.PROTOCOL, "greedy": greedy, "training_recipes": indexed}


def write(name, value):
    (reg.REVIEW / name).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def v1_source_comparison():
    ref = "7351c9bb"
    member = "experiments/p012/a11_v1.py"
    original = subprocess.check_output(["git", "show", f"{ref}:{member}"], text=True)
    current = Path(v1.__file__).read_text()
    def functions(source):
        return {f.name: f for f in ast.parse(source).body if isinstance(f, ast.FunctionDef)}
    before, after = functions(original), functions(current)
    unchanged = {}
    for name in ("sampled_config", "sample_seed", "generate_draws", "question_scores"):
        old, new = ast.get_source_segment(original, before[name]), ast.get_source_segment(current, after[name])
        if old != new:
            raise ValueError(f"Registered V1 function changed: {name}")
        unchanged[name] = hashlib.sha256(new.encode()).hexdigest()
    def call_arguments(body, target):
        node, = [n for n in ast.walk(body) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == target]
        return {kw.arg: ast.unparse(kw.value) for kw in node.keywords}
    engine_before = call_arguments(before["run_worker"], "LLM")
    engine_after = call_arguments(after["run_worker"], "LLM")
    changed = {k for k in engine_before if engine_before[k] != engine_after[k]}
    if set(engine_before) != set(engine_after) or changed != {"model"}:
        raise ValueError("Additional vLLM engine arguments changed")
    return {"v1_science": ref, "identical_source_sha256": unchanged,
            "per_request_sampling_params_in_both": call_arguments(after["generate_draws"], "make_params"),
            "engine_arguments": {k: {"v1": engine_before[k], "addendum6": v} for k, v in engine_after.items()}}


def checks(reports, private):
    from experiments.p012.a11_addendum6_run import public_config
    from operations.p012.a11_addendum6_exec import route

    specs = read(grid.add4.REVIEW / "V1_CHECKPOINTS.json")
    all_rows, comparison = [], {}
    for arm in reg.registered(grid.Arm):
        for seed in ((17, 29) if reg.secondary_seed(arm) else (17,)):
            command = route("check", arm, seed, 1, 1)
            row = json.loads(subprocess.check_output([*command, "--references", str(reports), "--private", str(private)]))
            if (row["arm"], row["seed"]) != (arm.name, seed):
                raise ValueError("CPU check returned a different arm or seed")
            all_rows.append(row)
            if not reg.samples(arm):
                continue
            key = reg.key(arm, seed)
            ref_name = "b0_l" if arm.family == "qwen" else "d_g1_512_s17"
            _, raw = grid.eval_request(replace(arm, p=0), None, reports)
            original = v1.sampled_config(specs[ref_name], raw)
            reference = public_config(original)
            request = row["sampling_configuration"]
            fields = {k: {"v1": reference[k], "addendum6": request[k], "equal": reference[k] == request[k]}
                      for k in reference}
            changed = {k for k, v in fields.items() if not v["equal"]}
            if changed - {"model", "revision", "training_run_id", "checkpoint_manifest_sha256"} or set(request) != set(reference):
                raise ValueError("Addendum 6 changed a V1 decoding field")
            comparison[key] = {"v1_reference": ref_name, "fields": fields}
    counts = Counter(r["disposition"] for r in all_rows)
    if counts != {"train": 52, "conditional": 24, "untuned": 2, "retained_h1_h2": 8, "reuse_b0": 2}:
        raise AssertionError(counts)
    seeds = [v1.sample_seed(i, 8, j) for i in range(1319) for j in range(8)]
    if seeds != list(range(20261203, 20261203 + len(seeds))) or len(comparison) != 38:
        raise AssertionError("Sampling scope or per-request seed changed")
    write("CHECKS.json", {"counts": dict(counts), "checks": all_rows})
    write("SAMPLING.json", {"implementation": v1_source_comparison(), "seed_rule": v1.SEED_RULE, "question_draw_seeds": len(seeds),
          "ordered_seed_sha256": hashlib.sha256(json.dumps(seeds, separators=(",", ":")).encode()).hexdigest(),
          "sampler": "experiments.p012.a11_v1.generate_draws", "requests": comparison})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--references", type=Path, default=grid.REPORT)
    p.add_argument("--private", type=Path, required=True)
    args = p.parse_args()
    write("SOURCES.json", sources(args.references, args.private))
    checks(args.references, args.private)
