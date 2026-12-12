"""Check registered prefixes on the host and against the released training members."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from . import a11_addendum6_data as previous

PROTOCOL = "e1002b9213507349dcefb32b3912c4989b3212ef"
HASHES = {"gsm8k": {
    **previous.HASHES,
    (512, 4): "990754e7b8af728f2f044cbce4b3d5cde3064ddbcf7dcb75bad17f3e9111433f",
    (4096, 2): "76e0eab74daf74f32a0c74fb9aa9797fd6ecc486c0dae9c7a5e878b9649419b2",
    (4096, 4): "dbe2b845662b6ae8618d13069c55d9392f9f7b18fd3773a98a0404604e875c4f",
}}


def relative_source(task, p, k):
    if (p, k) not in HASHES[task]:
        raise ValueError("Unregistered training file")
    if task == "gsm8k" and (p, k) in previous.HASHES:
        return previous.relative_source(p, k)
    return Path("a11_addendum7") / task / f"p{p}_k{k}.jsonl"


def file_spec(blob, task, p, k):
    digest = HASHES[task][p, k]
    previous.verify(blob, digest, f"{task} ({p},{k})")
    lines = blob.splitlines()
    counts = Counter(json.loads(line)["parent_id"] for line in lines)
    if len(lines) != p * k or len(counts) != p or set(counts.values()) != {k}:
        raise ValueError("Unexpected parent or solution counts")
    return {"sha256": digest, "bytes": len(blob), "rows": len(lines), "parents": p, "paths_per_parent": k}


def bound_data(private, a):
    path = private / relative_source(a.task, a.p, a.k)
    return path, file_spec(path.read_bytes(), a.task, a.p, a.k)


def freeze(private, task):
    root = private / "c6_frozen_v1"
    manifest = (root / "MANIFEST.json").read_bytes()
    previous.verify(manifest, previous.C6, "C6 manifest")
    spec = json.loads(manifest)["tasks"][task]
    order = (root / task / "PARENT_ORDER.json").read_bytes()
    selected = (root / task / "selected8.jsonl").read_bytes()
    previous.verify(order, spec["parent_order_sha256"], "parent order")
    previous.verify(selected, spec["files"]["selected8.jsonl"]["sha256"], "selected8")
    ids = json.loads(order)
    train = ids["training4096"]
    grouped = defaultdict(list)
    for line in selected.splitlines(keepends=True):
        grouped[json.loads(line)["parent_id"]].append(line)
    if (len(set(train)) != len(train) or len(train) != 4096 or list(grouped) != ids["holdout500"] + train
            or any(len(v) != 8 for v in grouped.values())):
        raise ValueError("Unexpected C6 ordering or solution counts")
    files = {}
    for p, k in HASHES[task]:
        blob = b"".join(line for item in train[:p] for line in grouped[item][:k])
        meta = file_spec(blob, task, p, k)
        path = private / relative_source(task, p, k)
        if path.relative_to(private).parts[0] == "a11_addendum7":
            previous.write_once(path, blob)
        if path.read_bytes() != blob:
            raise ValueError(f"Native file differs for {task} ({p},{k})")
        files[f"p{p}_k{k}"] = meta
    return {"protocol": PROTOCOL, "task": task, "cpu_only": True, "files": files,
            "manifest_sha256": previous.C6, "parent_order_sha256": sha256(order).hexdigest(),
            "selected8_sha256": sha256(selected).hexdigest(), "verifier_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("task", choices=HASHES)
    args = parser.parse_args()
    print(json.dumps(freeze(args.private, args.task), indent=2))
