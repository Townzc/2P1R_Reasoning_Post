"""Exercise the reviewed S1 database lookup on every C6 GSM8K training parent."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.p012.a11_grid_data import C6_SHA, REDRAWS, checked, read, redraws
from experiments.p012.evaluation import sha256_file


def verify(frozen, pool, lengths):
    manifest = read(checked(frozen / "MANIFEST.json", C6_SHA))
    spec = manifest["tasks"]["gsm8k"]
    folder = frozen / "gsm8k"
    order = read(checked(folder / "PARENT_ORDER.json", spec["parent_order_sha256"]))
    ids = order["training4096"]
    pfile = checked(folder / "P.jsonl", spec["files"]["P.jsonl"]["sha256"])
    with pfile.open() as stream:
        expected = {row["parent_id"]: row for row in map(json.loads, stream)}
    if list(expected) != ids or len(ids) != 4096 or set(ids) & set(order["holdout500"]):
        raise ValueError("C6 P file does not match its 4,096 training parents")

    selected8 = checked(folder / "selected8.jsonl", spec["files"]["selected8.jsonl"]["sha256"])
    first = {}
    training = set(ids)
    with selected8.open() as stream:
        for row in map(json.loads, stream):
            pid = row["parent_id"]
            if pid in training and pid not in first:
                first[pid] = row
    if first != expected:
        raise ValueError("C6 selected8 first solutions and P rows differ")

    counts = []
    binding = hashlib.sha256()
    with TemporaryDirectory() as tmp:
        for start in range(0, 4096, 512):
            chunk = ids[start : start + 512]
            work = Path(tmp) / str(start)
            work.mkdir()
            # Every 512-element draw covers this whole test block. The empty
            # selected dict forces the reviewed database branch for every ID.
            audit_order = work / "order.json"
            audit_order.write_text(
                json.dumps({"training4096": chunk, "full_eligible_order": chunk, "holdout500": []})
            )
            scoped_manifest = {
                "collection_database_sha256": manifest["collection_database_sha256"],
                "length_database_sha256": manifest["length_database_sha256"],
                "tasks": {"gsm8k": {"parent_order_sha256": sha256_file(audit_order)}},
            }
            redraws(pool, lengths, scoped_manifest, audit_order, {}, work)
            for seed in REDRAWS:
                with (work / f"s1_{seed}.jsonl").open() as stream:
                    actual = list(map(json.loads, stream))
                if {r["parent_id"] for r in actual} != set(chunk) or len(actual) != 512:
                    raise ValueError("Incomplete database verification block")
                if any(r != first[r["parent_id"]] for r in actual):
                    raise ValueError("Database first solution differs from the original C6 selection")
            for pid in chunk:
                binding.update((pid + "\t" + expected[pid]["solution_hash"] + "\n").encode())
            counts.append(len(chunk))
    return {
        "task": "gsm8k",
        "c6_manifest_sha256": C6_SHA,
        "c6_p_sha256": sha256_file(pfile),
        "c6_selected8_sha256": sha256_file(selected8),
        "pool_sha256": manifest["collection_database_sha256"],
        "lengths_sha256": manifest["length_database_sha256"],
        "database_path_forced": True,
        "verified_parents": sum(counts),
        "mismatches": 0,
        "verified_per_block": counts,
        "shuffle_seeds_per_block": list(REDRAWS),
        "ordered_id_and_first_solution_sha256": binding.hexdigest(),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("frozen", "pool", "lengths", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    result = verify(args.frozen, args.pool, args.lengths)
    with args.output.open("x") as out:
        json.dump(result, out, indent=2)
        out.write("\n")
