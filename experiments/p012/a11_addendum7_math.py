"""Bind the three M1 training files already present in the private grid and C6 stores."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from .a11_addendum7_data import PROTOCOL

HASHES = {
    (512, 1): "591cdb97282af217573aa21a912b41bf4e380ca6378db6d87129e0a4f0c01cf3",
    (4096, 1): "06767f89c8393e7c167e42b04987273f21711e5fe5f14977516f55d12077ffac",
    (512, 8): "f28e7560bae02c7055619941b0e9a757bfc3f8402ddb62af316e079587386a77",
}


def relative_source(task, p, k):
    if task != "math" or (p, k) not in HASHES:
        raise ValueError("Unregistered M1 training file")
    return Path("c6_frozen_v1/math/K8.jsonl") if k == 8 else Path("a11_grid_data/math") / f"p{p}_k1.jsonl"


def file_spec(blob, task, p, k):
    if task != "math" or sha256(blob).hexdigest() != HASHES[p, k]:
        raise ValueError(f"SHA-256 mismatch for M1 ({p},{k})")
    rows = blob.splitlines()
    counts = Counter(json.loads(row)["parent_id"] for row in rows)
    if len(rows) != p*k or len(counts) != p or set(counts.values()) != {k}:
        raise ValueError("M1 parent or solution counts differ")
    return {"sha256": HASHES[p, k], "bytes": len(blob), "rows": len(rows), "parents": p, "paths_per_parent": k}


def bound_data(private, a):
    path = private / relative_source(a.task, a.p, a.k)
    return path, file_spec(path.read_bytes(), a.task, a.p, a.k)


if __name__ == "__main__":
    private = Path(sys.argv[1])
    files = {f"p{p}_k{k}": file_spec((private / relative_source("math", p, k)).read_bytes(), "math", p, k)
             for p, k in HASHES}
    print(json.dumps({"protocol": PROTOCOL, "task": "math", "cpu_only": True, "files": files,
                      "verifier_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}, indent=2))
