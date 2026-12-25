"""Verify Note 1 M1 public evidence without importing Torch or loading private data."""
from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
import re
import stat

DRAWS = (20261203, 20261204, 20261205)
# These frozen preflight summaries also commit to the full check manifests.
CHECK_SHA = {
    "qwen": "d662c8f4648f55f02e73783935ade88e63eb5f6e2862558412544b0745c4b0de",
    "llama3": "23576d98d12c88ff3a1ca3935a2bd4907f5e1ac13dde69eafc9ce6774c3c5dd0",
}
# LF writes its own config.json. The original Tier 1 and C1 training packets
# bind this byte representation separately from the untuned HF config.json.
TRAINED_CONFIG_SHA = {
    "qwen": "a829008fb4fdc61d44d2816062ce39307dc2c2fcf66f334d23d126f11f1a98c5",
    "llama3": "55a3754225a27634a0909d53fbff42c83a0d2b81ac0dc2e4024dd43d8f6977f4",
}
ROW_HASHES = {"row_sha256", "input_ids_sha256", "labels_sha256"}
ROW_KEYS = ROW_HASHES | {"index", "prompt_tokens", "target_tokens", "correct", "loss_sum"}
TIMES = {"check_seconds", "load_seconds", "wall_seconds"}
SUMMARY_KEYS = TIMES | {"mode", "family", "groups", "manifest_sha256", "peak_allocated_bytes"}


def require(condition, error):
    if not condition:
        raise ValueError(error)


def digest(blob):
    return sha256(blob).hexdigest()


def line(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def parse(blob, *, compact=False):
    """Require the producer's exact encoding, including one terminal newline.

    Re-encoding also rejects duplicate keys that could conceal private strings.
    """
    require(type(blob) is bytes, "M1 evidence must be bytes")
    obj = json.loads(blob)
    require(type(obj) is dict, "Expected an M1 object")
    encoded = line(obj) if compact else (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode()
    require(encoded == blob, "Noncanonical M1 evidence")
    return obj


def selection(family, task, draws):
    require(family in CHECK_SHA and task in ("gsm8k", "math"), "Unknown M1 family or task")
    require(len(draws) in (1, 3) and len(set(draws)) == len(draws)
            and all(type(d) is int and d in DRAWS for d in draws), "Invalid M1 draws")
    names = {f"{task}_{draw}" for draw in draws} | {f"{task}_held"}
    members = {"m1/MANIFEST.json", "m1/SUMMARY.json"} | {f"m1/{n}.jsonl" for n in names}
    return names, members


def preflight(reference, family):
    check = (reference / f"MASK_{family}_SUMMARY.json").read_bytes()
    require(digest(check) == CHECK_SHA[family], "M1 preflight summary changed")
    summary = parse(check)
    spec = (reference / f"MASK_{family}_MANIFEST.json").read_bytes()
    require(digest(spec) == summary["manifest_sha256"], "M1 preflight manifest changed")
    manifest = parse(spec)
    require(manifest["mode"] == summary["mode"] == "check" and manifest["family"] == summary["family"] == family
            and manifest["groups"] == list(summary["groups"]), "M1 preflight identity mismatch")
    return manifest, summary["groups"]


def check_group(blob, reported, frozen, expected_rows):
    require(type(blob) is bytes and type(reported) is dict, "Invalid M1 group")
    require(frozen["output_sha256"] == frozen["mask_sha256"] and frozen["rows"] == expected_rows,
            "M1 preflight group mismatch")
    require(digest(blob) == reported.get("output_sha256"), "M1 output hash mismatch")
    records = blob.splitlines(keepends=True)
    require(len(records) == expected_rows, "M1 row count mismatch")
    mask = sha256()
    prompts = tokens = hits = 0
    losses = []
    for i, raw in enumerate(records):
        row = parse(raw, compact=True)
        require(set(row) == ROW_KEYS, "Unexpected M1 row fields")
        require(all(type(row[k]) is str and re.fullmatch("[a-f0-9]{64}", row[k]) for k in ROW_HASHES),
                "Malformed M1 row hash")
        require(type(row["index"]) is int and row["index"] == i, "M1 order mismatch")
        p, n = row["prompt_tokens"], row["target_tokens"]
        correct, loss = row.pop("correct"), row.pop("loss_sum")
        require(type(p) is int and type(n) is int and min(p, n) > 0 and p + n <= 4096
                and type(correct) is int and 0 <= correct <= n, "Invalid M1 counts")
        require(type(loss) is float and math.isfinite(loss) and loss >= 0, "Invalid M1 loss")
        # Reconstruct the exact JSONL from the preflight, including row order,
        # input ID and label digests and the SHA of each private training line.
        mask.update(line(row))
        prompts += p
        tokens += n
        hits += correct
        losses.append(loss)
    require(mask.hexdigest() == frozen["mask_sha256"] and prompts == frozen["prompt_tokens"]
            and tokens == frozen["target_tokens"], "M1 row or mask mismatch")
    totals = dict(target_tokens=tokens, correct=hits, loss_sum=math.fsum(losses))
    expected = dict(frozen, output_sha256=digest(blob), correct=hits, loss_sum=totals["loss_sum"],
                    accuracy=hits / tokens, mean_loss=totals["loss_sum"] / tokens)
    require(line(reported) == line(expected), "M1 input hash or summary mismatch")
    return totals


def verify_m1_files(files: dict, reference: Path, family: str, task: str, draws: tuple[int, ...]) -> dict:
    """Check all m1/ members of a public packet and return pooled split totals."""
    names, members = selection(family, task, draws)
    require({k for k in files if k.startswith("m1/")} == members, "Missing or unexpected M1 evidence")
    base, prechecked = preflight(reference, family)
    spec = files["m1/MANIFEST.json"]
    manifest = parse(spec)
    groups = manifest.get("groups")
    require(type(groups) is list and all(type(g) is str for g in groups)
            and set(groups) == names and len(groups) == len(names), "M1 manifest group mismatch")
    config = base["config_sha256"] if len(draws) == 3 else TRAINED_CONFIG_SHA[family]
    expected = dict(base, mode="forward", config_sha256=config, groups=groups)
    require(line(manifest) == line(expected), "M1 configuration, versions or provenance changed")
    summary = parse(files["m1/SUMMARY.json"])
    require(set(summary) == SUMMARY_KEYS and summary["mode"] == "forward" and summary["family"] == family
            and summary["manifest_sha256"] == digest(spec) and type(summary["groups"]) is dict
            and list(summary["groups"]) == groups, "M1 summary identity mismatch")
    require(all(type(summary[t]) is float and math.isfinite(summary[t]) and summary[t] >= 0 for t in TIMES)
            and summary["wall_seconds"] >= summary["check_seconds"] + summary["load_seconds"]
            and type(summary["peak_allocated_bytes"]) is int and summary["peak_allocated_bytes"] > 0,
            "Invalid M1 timing or memory")
    totals = {g: check_group(files[f"m1/{g}.jsonl"], summary["groups"][g], prechecked[g],
                             500 if g.endswith("_held") else 512) for g in groups}
    return {d: dict(train=totals[f"{task}_{d}"], held=totals[f"{task}_held"].copy()) for d in draws}


def verify_m1(folder: Path, reference: Path, family: str, task: str, draws: tuple[int, ...], files: dict) -> dict:
    """Publish only a complete validated snapshot, preserving other packet members."""
    _, members = selection(family, task, draws)
    require(stat.S_ISDIR(folder.lstat().st_mode), "Expected a regular M1 output directory")
    paths = {f"m1/{p.name}": p for p in folder.iterdir()}
    require(set(paths) == members and all(stat.S_ISREG(p.lstat().st_mode) for p in paths.values()),
            "Missing, unexpected or aliased M1 output")
    pending = {k: p.read_bytes() for k, p in paths.items()}
    require(all(pending.get(k) == v and k in pending for k, v in files.items() if k.startswith("m1/")),
            "Conflicting M1 packet members")
    totals = verify_m1_files(pending, reference, family, task, draws)
    files.update(pending)
    return totals
