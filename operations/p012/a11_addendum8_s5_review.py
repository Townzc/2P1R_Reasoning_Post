"""Verify the two pinned Qwen snapshots and compare the S5 requests with V1 and H5."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from experiments.p012 import a11_grid as grid, a11_s5 as reg, a11_v1 as v1, a11_addendum8 as numeric
from experiments.p012.a11_addendum6_run import public_config
from experiments.p012.a11_grid_data import read
from operations.p012.a11_addendum6_review import v1_source_comparison
from operations.p012.a11_addendum7_review import write
from operations.p012.a11_addendum8_review import check, sources, native_files

LICENSES = {reg.SMALL: "Apache License 2.0", reg.LARGE: "Qwen RESEARCH LICENSE AGREEMENT"}
TOKENIZER = ("tokenizer_config.json", "tokenizer.json", "merges.txt", "vocab.json")


def validate_models(native):
    receipts = read(reg.REVIEW / "MODEL_BINDINGS.json")
    prior = grid.model_spec(grid.Arm("h4", "qwen_instruct", "gsm8k"))
    original = {v["path"]: v["sha256"] for v in prior["files"]}
    for model, repo in reg.REPOS.items():
        spec = grid.model_spec(grid.Arm("s5", model, "gsm8k"))
        checked = native["models"][model]
        receipt = receipts[model]
        records = {v["path"]: v for v in spec["files"]}
        if (spec["repo"] != repo or spec["revision"] != reg.REVISIONS[model]
                or checked["repo"] != repo or checked["revision"] != spec["revision"]
                or len(records) != len(spec["files"]) or checked["files_checked"] != len(records)
                or receipt["revision"] != spec["revision"] or receipt["repo"] != repo
                or receipt["manifest_sha256"] != checked["manifest_sha256"]
                or receipt["license"] != LICENSES[model] or receipt["files"] != spec["files"]
                or not any(k.endswith(".safetensors") for k in records)
                or any(records[f]["sha256"] != original[f] for f in TOKENIZER)
                or receipt["license_sha256"] != records["LICENSE"]["sha256"]):
            raise ValueError("Unexpected S5 model, tokenizer, license or revision")


def sampling(rows, cells):
    old = read(numeric.prev.REVIEW_A / "SAMPLING.json")
    specs = read(grid.add4.REVIEW / "V1_CHECKPOINTS.json")
    implementation = v1_source_comparison()
    if implementation != old["implementation"]:
        raise ValueError("Sampling implementation differs from H5")
    seeds = [v1.sample_seed(i, 8, j) for i in range(1319) for j in range(8)]
    digest = sha256(json.dumps(seeds, separators=(",", ":")).encode()).hexdigest()
    if digest != old["ordered_seed_sha256"] or seeds != list(range(20261203, 20261203 + 10552)):
        raise ValueError("Draw seeds differ")
    diff = {}
    for a, row in zip(cells, rows, strict=True):
        if not a.p:
            if row["training"] is not None or "sampling_configuration" in row or row["model_identity"] != "pinned_hub":
                raise ValueError("Untuned student must use greedy evaluation only")
            continue
        _, raw = grid.eval_request(replace(a, p=0), None, grid.REPORT)
        ref = public_config(v1.sampled_config(specs["b0_l"], raw))
        h5 = grid.Arm("h5", "qwen_instruct", "gsm8k", a.p, a.k, a.e, lr=a.lr if a.lr in reg.RATES else 3e-6)
        prev = old["requests"][numeric.key(h5, 29)]["requested"]
        requested = row["sampling_configuration"]
        identity = {"model", "revision", "training_run_id", "checkpoint_manifest_sha256"}
        for other in (ref, prev):
            if other.keys() != requested.keys() or any(requested[k] != v for k, v in other.items() if k not in identity):
                raise ValueError("V1 or H5 sampling configuration differs")
        diff[numeric.key(a, 17)] = {"v1": ref, "h5": prev, "requested": requested,
                                     "changed_vs_h5": sorted(k for k, v in prev.items() if v != requested[k])}
    if len(diff) != 28:
        raise ValueError("Incomplete sampled grid")
    return {"implementation": implementation, "seed_rule": v1.SEED_RULE, "question_draw_seeds": len(seeds),
            "ordered_seed_sha256": digest, "requests": diff}


def packet_c(private):
    root = reg.REVIEW
    data = read(root / "DATA.json")
    validate_models(data)
    cells = list(reg.registered(grid.Arm))
    write(root, "SOURCES.json", sources([c for c in cells if c.p], private, data))
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda c: check(c, private), cells))
    counts = Counter(r["disposition"] for r in rows)
    if counts != {"train": 20, "conditional": 8, "untuned": 2}:
        raise ValueError("Unexpected S5 scope")
    write(root, "CHECKS.json", {"counts": dict(counts), "identical_device_checks": [0, 1], "checks": rows})
    write(root, "SAMPLING.json", sampling(rows, cells))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--native", action="store_true")
    p.add_argument("--private", type=Path, required=True)
    args = p.parse_args()
    if args.native:
        print(json.dumps(native_files(args.private, reg.REPOS), indent=2))
    else:
        packet_c(args.private)
