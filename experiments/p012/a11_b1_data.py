"""Freeze A11 B1's two nested subsets from the pinned G0-T short-CoT rows."""
import argparse
import json
from pathlib import Path
import random

import pyarrow.parquet as pq

from .data_pool import normalized
from .evaluation import sha256_file
from .freeze_grid import write_rows


def freeze(source, destination):
    spec = json.loads(Path("reports/p012_20261111/c1/UWNSL__MATH_training_split_short_cot_FILES.json").read_text())
    item, = (row for row in spec["files"] if row["path"].endswith(".parquet"))
    if sha256_file(source) != item["sha256"]:
        raise ValueError("UWNSL source differs from C1")
    rows = pq.read_table(source, columns=["problem", "solution"]).to_pylist()
    rows.sort(key=lambda row: normalized(row["problem"]))
    if len({normalized(row["problem"]) for row in rows}) != len(rows) or len(rows) < 4096:
        raise ValueError("Source keys are duplicated or the pool is too small")
    random.Random(20261202).shuffle(rows)
    destination.mkdir(parents=True, exist_ok=False)
    files = {str(n): write_rows(destination / f"p{n}_k1.jsonl", rows[:n]) for n in (512, 4096)}
    result = {"source": spec["repo"], "revision": spec["revision"], "parquet_sha256": item["sha256"],
              "rows": len(rows), "unique_normalized_keys": len(rows), "seed": 20261202, "nested": True, "files": files}
    (destination / "MANIFEST.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(freeze(args.source, args.destination)))
