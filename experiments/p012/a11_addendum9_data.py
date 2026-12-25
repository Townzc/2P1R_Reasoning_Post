"""Build the Addendum 9 C1 redraws from the frozen C5 databases, CPU only."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import random
import sqlite3

from .a11_grid_data import C6_SHA, REDRAWS, checked, read, write_rows
from .evaluation import prompt_text, sha256_file

PROTOCOL = "29c90cacc67c09bf7a72e7457857d9a206b43e03"
REPORT = Path("reports/p012_20261111")
S1 = REPORT / "amendment11_grid_review_v1/MAIN_DATA.json"
REVIEW = REPORT / "amendment11_addendum9_review_a_v1"
SHAPES = ((512, 1), (4096, 1), (512, 8))
ELIGIBLE = {"gsm8k": 6897, "math": 6123}


def check_order(task, order):
    full = order["full_eligible_order"]
    held = order["holdout500"]
    demos = order["demonstrations"]
    if (len(full) != len(set(full)) or len(held) != 500 or full[:500] != held
            or full[500:4596] != order["training4096"] or len(full) - 500 != ELIGIBLE[task]
            or len(demos) != len(set(demos)) or len(demos) != 4 or set(demos).intersection(full)):
        raise ValueError("Unexpected C6 parent inventory or split")
    return set(full) - set(held)


def choose(db, parent):
    """Use the C6 seed per problem. Do not replace an ineligible parent."""
    pid = parent["id"]
    choices = db.execute(
        "SELECT s.hash,s.rowid FROM solutions s JOIN lens.lengths l ON s.rowid=l.source_rowid "
        "WHERE s.parent=? AND l.qwen_tokens<=4096 AND l.llama_tokens<=4096 ORDER BY s.hash",
        (pid,),
    ).fetchall()
    if len(choices) < 8:
        raise ValueError("Fewer than eight usable solutions")
    salt = int.from_bytes(sha256((parent["key"] + "p012").encode()).digest(), "big")
    random.Random(salt).shuffle(choices)
    rows = []
    for digest, rid in choices[:8]:
        sol, gold, shard, source_row, qwen, llama = db.execute(
            "SELECT s.solution,s.expected_answer,s.shard,s.source_row,l.qwen_tokens,l.llama_tokens "
            "FROM solutions s JOIN lens.lengths l ON s.rowid=l.source_rowid WHERE s.rowid=?",
            (rid,),
        ).fetchone()
        rows.append({
            "parent_id": pid, "solution_hash": digest, "task": parent["task"],
            "raw_problem": parent["problem"], "problem": prompt_text(parent["problem"], "omi2"),
            "solution": sol, "gold": gold, "level": parent["level"],
            "provenance": {"collection_rowid": rid, "shard": shard, "source_row": source_row},
            "training_tokens": {"qwen": qwen, "llama3": llama},
        })
    return rows


def distribution(rows, family):
    """Nearest-rank quantiles over serialized training lengths, before any truncation."""
    values = sorted(r["training_tokens"][family] for r in rows)
    if values[0] < 1 or values[-1] > 4096:
        raise ValueError("Training length outside [1,4096]")
    return {
        "min": values[0], "max": values[-1], "total": sum(values),
        "mean": sum(values) / len(values),
        **{f"p{q}": values[(q * len(values) - 1) // 100] for q in (25, 50, 75, 90, 95, 99)},
    }


def validate_rows(rows, task, ids, k, excluded):
    parents = [r["parent_id"] for r in rows]
    counts = Counter(parents)
    if (parents != [pid for pid in ids for _ in range(k)] or set(counts.values()) != {k}
            or set(parents).intersection(excluded) or any(r["task"] != task for r in rows)
            or len({(r["parent_id"], r["solution_hash"]) for r in rows}) != len(rows)):
        raise ValueError("Wrong dose, order, task, duplicate solution or holdout contamination")
    return {
        "parents": len(ids), "paths_per_parent": k, "holdout_overlap": 0, "demonstration_overlap": 0,
        "training_tokens": {family: distribution(rows, family) for family in ("llama3", "qwen")},
    }


def check_nesting(short, wide, many):
    if short != wide[:512] or short != many[::8]:
        raise ValueError("L, P and K8 do not share their first solutions in order")


def freeze_task(db, private, task, spec, out):
    src = private / "c6_frozen_v1" / task
    order = read(checked(src / "PARENT_ORDER.json", spec["parent_order_sha256"]))
    eligible = check_order(task, order)
    excluded = set(order["holdout500"] + order["demonstrations"])
    parents = {
        pid: json.loads(payload) for pid, payload in db.execute(
            "SELECT id,payload FROM parents WHERE task=?", (task,)
        ) if pid in eligible or pid in order["holdout500"]
    }
    if (set(parents) != set(order["full_eligible_order"])
            or any(p["task"] != task or p["id"] != i for i, p in parents.items())
            or len({p["key"] for p in parents.values()}) != len(parents)):
        raise ValueError("Missing, ambiguous or incorrect C5 parent")
    candidates = sorted(eligible, key=lambda i: parents[i]["key"])
    # Reconstruct from the databases even for known parents, then compare all C6 rows.
    selected = {i: choose(db, p) for i, p in parents.items()}
    prior = checked(src / "selected8.jsonl", spec["files"]["selected8.jsonl"]["sha256"])
    encoded = (
        (json.dumps(row, ensure_ascii=False) + "\n").encode()
        for i in order["holdout500"] + order["training4096"] for row in selected[i]
    )
    with prior.open("rb") as original:
        if any(lhs != rhs for lhs, rhs in zip(encoded, original, strict=True)):
            raise ValueError("C5 replay differs from the C6 selection")
    out.mkdir()
    held = checked(src / "holdout500.jsonl", spec["files"]["holdout500.jsonl"]["sha256"])
    validation = [json.loads(line) for line in held.read_bytes().splitlines()]
    for row, pid in zip(validation, order["holdout500"], strict=True):
        first = selected[pid][0]
        if (row != dict(id=pid, problem=first["raw_problem"], gold=first["gold"], task=task)
                or prompt_text(row["problem"], "omi2") != first["problem"]):
            raise ValueError("Holdout prompt, gold or ordering mismatch")
    val_spec = write_rows(out / held.name, validation)
    if val_spec != spec["files"][held.name] or (out / held.name).read_bytes() != held.read_bytes():
        raise ValueError("C6 holdout serialization changed")
    draws, prefixes = {}, {}
    for d in REDRAWS:
        shuffled = candidates.copy()
        random.Random(d).shuffle(shuffled)
        prefixes[d] = shuffled[:4096]
        folder = out / str(d)
        folder.mkdir()
        files, raw = {}, {}
        for p, k in SHAPES:
            rows = [row for i in shuffled[:p] for row in selected[i][:k]]
            info = validate_rows(rows, task, shuffled[:p], k, excluded)
            name = f"p{p}_k{k}.jsonl"
            files[name] = write_rows(folder / name, rows) | info
            raw[p, k] = (folder / name).read_bytes().splitlines(keepends=True)
        check_nesting(raw[512, 1], raw[4096, 1], raw[512, 8])
        result = {"files": files, "L_equals_P_prefix": True, "L_equals_first_K8_solutions": True}
        if task == "gsm8k":
            name = f"s1_{d}.jsonl"
            digest = read(S1)["tasks"][task][name]["sha256"]
            reference = checked(private / "a11/grid_data_v1/gsm8k" / name, digest)
            if reference.read_bytes() != b"".join(raw[512, 1]):
                raise ValueError("S1 byte replay failed")
            result.update(s1_sha256=digest, s1_byte_identical=True)
        draws[str(d)] = result
    return {
        "parent_order_sha256": spec["parent_order_sha256"], "selected8_sha256": sha256_file(prior),
        "eligible_excluding_holdout": len(candidates), "reconstructed_c6_rows": (4096 + 500) * 8,
        "holdout500": val_spec, "holdout_gold_and_prompt_matches": len(validation), "draws": draws,
        "pairwise_shared_parents": {
            f"{a}_{b}": {
                str(p): len(set(prefixes[a][:p]).intersection(prefixes[b][:p])) for p in (512, 4096)
            } for a, b in combinations(REDRAWS, 2)
        },
    }


def freeze(private, out):
    c6 = read(checked(private / "c6_frozen_v1/MANIFEST.json", C6_SHA))
    pool = checked(private / "c5_collect_v2/pool.sqlite", c6["collection_database_sha256"])
    lengths = checked(private / "c5_lengths_v1/lengths.sqlite", c6["length_database_sha256"])
    length_spec = read(checked(lengths.parent / "MANIFEST.json", c6["length_manifest_sha256"]))
    for family, proof in length_spec["family_equivalence"].items():
        checked(Path(__file__).parent / "templates" / f"{family}.jinja", proof["template_sha256"])
    out.mkdir(parents=True, exist_ok=False)
    with closing(sqlite3.connect(pool.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS lens", (lengths.resolve().as_uri() + "?mode=ro",))
        db.execute("PRAGMA query_only=ON")
        tasks = {t: freeze_task(db, private, t, c6["tasks"][t], out / t) for t in ELIGIBLE}
    return {
        "protocol": PROTOCOL, "cpu_only": True, "c6_manifest_sha256": C6_SHA,
        "collection_database_sha256": c6["collection_database_sha256"],
        "length_database_sha256": c6["length_database_sha256"],
        "length_manifest_sha256": c6["length_manifest_sha256"],
        "length_method": length_spec["method"], "tokenizers": length_spec["family_equivalence"],
        "tasks": tasks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path, help="Root containing frozen C5, C6 and S1 data")
    parser.add_argument("out", type=Path, help="New directory for private JSONL")
    parser.add_argument("manifest", type=Path, help="New output file for public hashes and checks")
    args = parser.parse_args()
    os.umask(0o077)
    if args.manifest.exists():
        parser.error("Refusing to overwrite a prior receipt")
    report = freeze(args.private, args.out)
    args.manifest.parent.mkdir(exist_ok=True, parents=True)
    with args.manifest.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
