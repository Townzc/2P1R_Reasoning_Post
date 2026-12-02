"""Freeze the A11 main-pool prefixes and the three S1 redraws on CPU."""

from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random
import sqlite3

from .evaluation import prompt_text, sha256_file
from .freeze_grid import write_rows

C6_SHA = "c9e9916f23164e6977959c0686ca51389863ac651ed10e22eabc55533ab9e8a9"
REDRAWS = (20261203, 20261204, 20261205)


def checked(path, digest):
    if sha256_file(path) != digest:
        raise ValueError("Unexpected source SHA-256 for " + path.name)
    return path


def read(path):
    return json.loads(path.read_text())


def redraws(pool, lengths, manifest, order, selected, out):
    index = read(checked(order, manifest["tasks"]["gsm8k"]["parent_order_sha256"]))
    eligible = set(index["full_eligible_order"]) - set(index["holdout500"])
    original = set(index["training4096"][:512])
    checked(pool, manifest["collection_database_sha256"])
    checked(lengths, manifest["length_database_sha256"])
    info = {}
    with sqlite3.connect(pool.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("ATTACH DATABASE ? AS lens", (lengths.resolve().as_uri() + "?mode=ro",))
        parents = sorted(
            (
                json.loads(payload)
                for pid, payload in db.execute("SELECT id,payload FROM parents")
                if pid in eligible
            ),
            key=lambda p: p["key"],
        )
        if len(parents) != len(eligible):
            raise ValueError("C5 inventory disagrees with C6 eligible IDs")
        for seed in REDRAWS:
            shuffled = parents.copy()
            random.Random(seed).shuffle(shuffled)
            rows = []
            for parent in shuffled[:512]:
                pid = parent["id"]
                if pid in selected:
                    rows.append(selected[pid][0])
                    continue
                choices = list(
                    db.execute(
                        "SELECT s.hash,s.rowid FROM solutions s JOIN lens.lengths l "
                        "ON s.rowid=l.source_rowid WHERE s.parent=? AND l.qwen_tokens<=4096 "
                        "AND l.llama_tokens<=4096 ORDER BY s.hash",
                        (pid,),
                    )
                )
                if len(choices) < 8:
                    raise ValueError("C6 parent lost its eight solutions")
                salt = int.from_bytes(hashlib.sha256((parent["key"] + "p012").encode()).digest(), "big")
                random.Random(salt).shuffle(choices)
                sol_hash, rid = choices[0]
                sol, gold, shard, source_row, qwen, llama = db.execute(
                    "SELECT s.solution,s.expected_answer,s.shard,s.source_row,l.qwen_tokens,l.llama_tokens "
                    "FROM solutions s JOIN lens.lengths l ON s.rowid=l.source_rowid WHERE s.rowid=?",
                    (rid,),
                ).fetchone()
                rows.append(
                    {
                        "parent_id": pid,
                        "solution_hash": sol_hash,
                        "task": "gsm8k",
                        "raw_problem": parent["problem"],
                        "problem": prompt_text(parent["problem"], "omi2"),
                        "solution": sol,
                        "gold": gold,
                        "level": parent["level"],
                        "provenance": {"collection_rowid": rid, "shard": shard, "source_row": source_row},
                        "training_tokens": {"qwen": qwen, "llama3": llama},
                    }
                )
            name = f"s1_{seed}.jsonl"
            info[name] = write_rows(out / name, rows) | {
                "original_L_overlap": len(original & {r["parent_id"] for r in rows})
            }
    return info


def freeze(frozen, pool, lengths, output):
    manifest = read(checked(frozen / "MANIFEST.json", C6_SHA))
    output.mkdir(parents=True, exist_ok=False)
    summary = {"c6_sha256": C6_SHA, "tasks": {}}
    for task in ("gsm8k", "math"):
        src, out = frozen / task, output / task
        out.mkdir()
        spec = manifest["tasks"][task]
        order = read(checked(src / "PARENT_ORDER.json", spec["parent_order_sha256"]))
        inventory = checked(src / "selected8.jsonl", spec["files"]["selected8.jsonl"]["sha256"])
        selected = defaultdict(list)
        with inventory.open() as source:
            for line in source:
                row = json.loads(line)
                selected[row["parent_id"]].append(row)
        train, held = order["training4096"], order["holdout500"]
        if (len(train), len(held), list(selected)) != (4096, 500, held + train) or any(
            len(rs) != 8 for rs in selected.values()
        ):
            raise ValueError("C6 selection changed")
        shapes = [(512, 1), (1024, 1), (2048, 1), (4096, 1)]
        if task == "gsm8k":
            shapes += [(1024, 2), (1024, 8), (2048, 4), (2048, 8)]
        entries = {}
        for n, k in shapes:
            name = f"p{n}_k{k}.jsonl"
            entries[name] = write_rows(out / name, [row for p in train[:n] for row in selected[p][:k]])
        for file, original in (("p512_k1.jsonl", "L.jsonl"), ("p4096_k1.jsonl", "P.jsonl")):
            if entries[file]["sha256"] != spec["files"][original]["sha256"]:
                raise ValueError("C6 first-solution order changed")
        entries["holdout500_k1.jsonl"] = write_rows(
            out / "holdout500_k1.jsonl", [selected[p][0] for p in held]
        )
        if task == "gsm8k":
            entries.update(redraws(pool, lengths, manifest, src / "PARENT_ORDER.json", selected, out))
        summary["tasks"][task] = entries
    (output / "MANIFEST.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("frozen", "pool", "lengths", "output"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    freeze(args.frozen, args.pool, args.lengths, args.output)
