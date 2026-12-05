"""Verify the seven registered GSM8K inputs and materialize the A8 two-solution prefix on CPU."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

PROTOCOL = "37a07dde"
C6 = "c9e9916f23164e6977959c0686ca51389863ac651ed10e22eabc55533ab9e8a9"
HASHES = {
    (512, 1): "929ded680eef7305c0c0cce4f06b0843ae2b2420103ff2357c0b64b271ac8c2a",
    (1024, 1): "b25e4be82c21bfa206fde1b18e7747c0333df913139d489e4b9a58885d747b8d",
    (2048, 1): "7414d474563fca7e8b431d07219e4f5f8a2e6895d1c5a1c1363e9f15d1c3b9ed",
    (4096, 1): "3be09142476d2a07aef9a5f98e4bfa0236056e81540728a0f09aaad8063ee377",
    (512, 8): "b1aab92b26e9b6b2906192458fcd052d940198fb3f875edea8cf4f5933e90a00",
    (1024, 4): "64d6e6efddcd754bd3c7711175cb7b7cea2a2238083d9e1a59ff24065dcb7765",
    (2048, 2): "87463ef6a4328bc1e57c78ac32c4db31d41543a5c6d0245091133f561277e495",
}
ARCHIVES = {
    (1024, 4): ("tier1_llama_instruct_gsm8k_s17_v1/K4_evidence.zip",
                "c65f2a0420da3c5bfddf3bf1a94852fdda1c4cbd6ed6a373eaf305a9b3277c2b"),
    (2048, 2): ("a8_b03_llama_instruct_gsm8k_p2048_k2_e2_s17_20261114_v1_results/evidence.zip",
                "9eeb92c7e5bce816a2a91f5ae1a83382c46a328a03c883440d4453e8cf451539"),
}


def relative_source(p, k):
    if (p, k) not in HASHES:
        raise ValueError("Unregistered GSM8K data shape")
    if k in (4, 8):
        return Path("c6_frozen_v1/gsm8k") / f"K{k}.jsonl"
    folder = "a11_addendum6" if k == 2 else "a11_grid_data"
    return Path(folder) / "gsm8k" / f"p{p}_k{k}.jsonl"


def verify(blob, expected, name):
    if sha256(blob).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {name}")


def file_spec(blob, p, k):
    digest = HASHES[p, k]
    verify(blob, digest, f"({p},{k})")
    lines = blob.splitlines()
    parents = Counter(json.loads(line)["parent_id"] for line in lines)
    if len(lines) != p * k or len(parents) != p or set(parents.values()) != {k}:
        raise ValueError("Parent and solution counts disagree with the registered shape")
    return {"sha256": digest, "bytes": len(blob), "rows": len(lines), "parents": p, "paths_per_parent": k}


def bound_data(private, p, k):
    path = private / relative_source(p, k)
    return path, file_spec(path.read_bytes(), p, k)


def write_once(path, blob):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent) as temp:
        temp.write(blob)
        temp.flush()
        try:
            os.link(temp.name, path)
        except FileExistsError:
            if path.read_bytes() != blob:
                raise ValueError(f"Existing file differs: {path.name}")


def freeze(private):
    frozen = private / "c6_frozen_v1"
    manifest = (frozen / "MANIFEST.json").read_bytes()
    verify(manifest, C6, "C6 manifest")
    task = json.loads(manifest)["tasks"]["gsm8k"]
    order = (frozen / "gsm8k/PARENT_ORDER.json").read_bytes()
    selected = (frozen / "gsm8k/selected8.jsonl").read_bytes()
    verify(order, task["parent_order_sha256"], "C6 parent order")
    verify(selected, task["files"]["selected8.jsonl"]["sha256"], "C6 selected8")
    parents = json.loads(order)
    train = parents["training4096"]
    by_parent = defaultdict(list)
    for line in selected.splitlines(keepends=True):
        by_parent[json.loads(line)["parent_id"]].append(line)
    if (len(train) != len(set(train)) or len(train) != 4096 or
            list(by_parent) != parents["holdout500"] + train or any(len(v) != 8 for v in by_parent.values())):
        raise ValueError("C6 parent or solution order differs")

    records = {}
    for p, k in HASHES:
        source = relative_source(p, k)
        expected = b"".join(line for parent in train[:p] for line in by_parent[parent][:k])
        spec = file_spec(expected, p, k)
        if (p, k) != (2048, 2):
            if (private / source).read_bytes() != expected:
                raise ValueError(f"Frozen prefix differs for ({p},{k})")
        else:
            two_solution_prefix = expected
        if (p, k) in ARCHIVES:
            archive, digest = ARCHIVES[p, k]
            spec.update(reference_archive=archive, reference_archive_sha256=digest,
                        reference_member="training/inputs/examples.jsonl")
        records[f"p{p}_k{k}"] = {**spec, "source_relative_to_private": source.as_posix()}
    write_once(private / relative_source(2048, 2), two_solution_prefix)
    for p, k in HASHES:
        bound_data(private, p, k)
    return {"protocol": PROTOCOL, "cpu_only": True, "c6_manifest_sha256": C6,
            "parent_order_sha256": task["parent_order_sha256"],
            "selected8_sha256": task["files"]["selected8.jsonl"]["sha256"],
            "derivation": "C6 training4096[:P], first K original selected8 lines per parent, byte-preserving.",
            "files": records, "verifier_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    receipt = freeze(args.private)
    write_once(args.receipt, (json.dumps(receipt, indent=2) + "\n").encode())
    print("Verified seven registered training files.")
