"""Read-only Addendum 9 host checks. Only counts, sizes and hashes leave the host."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

from operations.p012 import a11_addendum9_evidence as ev
from experiments.p012.evaluation import sha256_file

PRIOR = "0f0e93cc7a2679b0871ce12385fbbb8465beb19687e7a809c87ae9bc26e659bc"
GROUPS = ("checkpoints", "private_logiqa", "numeric_generation_files")


def fingerprint(rows):
    return ev.sha(ev.encode(sorted((r["run"], r["manifest_sha256"], r["bytes"], r["volume"]) for r in rows)))


def protected(home):
    path = home / "stage/addendum8-ops/PROTECTED_FULL.json"
    ev.require(sha256_file(path) == PRIOR, "Wrong protection ledger")
    groups = {k: [] for k in GROUPS}
    for key, item in sorted(json.loads(path.read_bytes()).items()):
        if not key.startswith("training/") or not item["shards"]:
            continue
        work = home/key
        digest = sha256_file(work / "CHECKPOINT_FILES.json")
        ev.require(digest == item["files"]["CHECKPOINT_FILES.json"], "Prior checkpoint manifest changed")
        nbytes = 0
        for name, (size, _) in item["shards"].items():
            shard = work / "checkpoint" / name
            ev.require(shard.is_file() and shard.stat().st_size == size, "Missing or truncated prior shard")
            nbytes += size
        groups["checkpoints"].append(dict(run=work.name, manifest_sha256=digest, bytes=nbytes,
                                           volume="data" if work.is_symlink() else "shared"))
    for run in (home/"runs").iterdir():
        for path in run.rglob("raw.jsonl"):
            direct = path.parent == run
            manifest = path.parent / ("COMPLETE.json" if direct else "GENERATION_COMPLETE.json")
            ev.require(json.loads(manifest.read_bytes())["raw_sha256"] == sha256_file(path),
                       "Prior generation stream mismatch")
            groups["private_logiqa" if direct else "numeric_generation_files"].append(
                dict(run=run.name, manifest_sha256=sha256_file(manifest), bytes=path.stat().st_size, volume="data"))
    return {k: dict(count=len(v), fingerprint=fingerprint(v), bytes=sum(r["bytes"] for r in v))
            for k, v in groups.items()}


def digests(folder):
    return {p.stem: sha256_file(p) for p in sorted(folder.glob("*.json"))}


def verify_receipt(root, path):
    receipt = json.loads(ev.blob(path))
    name = ev.safe_name(receipt["name"])
    run = ev.safe_name(receipt["run"])
    ev.require(path.stem == name, "Retirement identity changed")
    signal = json.loads(ev.blob(root / "completed" / path.name))
    ev.require(signal["run"] == run and signal["zip_sha256"] == receipt["zip_sha256"] and
               signal["row_sha256"] == receipt["row_sha256"], "Receipt and endpoint differ")
    work = ev.directory(root, "training", run)
    ckpt = ev.directory(work, "checkpoint")
    ev.require(not list(ckpt.glob("*.safetensors")), "Published model shard still present")
    ev.require(sha256_file(work/"CHECKPOINT_FILES.json") == receipt["checkpoint_manifest_sha256"],
               "Changed checkpoint inventory")
    for item in receipt["tokenizers_kept_by_digest"]:
        digest = item["sha256"]
        ev.require(sha256_file(root / "retired_tokenizer_blobs" / digest) == digest, "Missing tokenizer blob")
    streams = receipt["native_streams"]
    ev.require([s["endpoint"] for s in streams] == signal["endpoints"], "Missing native streams")
    for item in streams:
        gen = ev.directory(root, "evaluations", name, item["endpoint"], "generation")
        digest = json.loads(ev.blob(gen / "GENERATION_COMPLETE.json"))["raw_sha256"]
        ev.require(sha256_file(gen / "raw.jsonl.gz") == item["gzip_sha256"] and
                   ev.sha(ev.native_raw(gen)) == digest == item["raw_sha256"], "Native bytes changed")
    return len(streams)


def snapshot(root):
    counts = Counter()
    for line in (root/"events.jsonl").read_text().splitlines():
        counts[json.loads(line)["event"]] += 1
    streams = sum(verify_receipt(root, p) for p in (root/"receipts").glob("*.json"))
    bindings = digests(root/"completed")
    for name in bindings:
        binding = json.loads(ev.blob(root/"completed"/(name+".json")))
        ev.require(sha256_file(root/"archive"/(name+".zip")) == binding["zip_sha256"], "Host archive changed")
        if not binding["run"]:
            gen = ev.directory(root, "evaluations", name, "validation", "generation")
            ev.require(ev.sha(ev.native_raw(gen)) == json.loads(ev.blob(gen/"GENERATION_COMPLETE.json"))["raw_sha256"],
                       "Baseline bytes changed")
            streams += 1
    return dict(utc=datetime.now(timezone.utc).isoformat(), protected=protected(root.parent),
                control_sha256=sha256_file(root/"CONTROL_PASS.json"), native_streams=streams,
                counts=dict(counts), bindings=bindings, retirements=digests(root/"receipts"),
                free_bytes=dict(data=shutil.disk_usage(root).free, shared=shutil.disk_usage(root/"training").free))


def match(base: Path, host: dict, final=True):
    opening = json.loads((base/"verification/HOST_AT_START.json").read_bytes())
    ev.require(opening["protected_inventory_sha256"] == PRIOR, "Opening ledger differs")
    for key in GROUPS:
        rows = opening[key]
        ev.require(host["protected"][key] == dict(count=len(rows), fingerprint=fingerprint(rows),
                                                 bytes=sum(x["bytes"] for x in rows)), "Opening inventory differs")
    ev.require(sha256_file(base/"verification/CONTROL_PASS.json") == host["control_sha256"], "Control changed")
    for key in ("bindings", "retirements"):
        ev.require(digests(base/key) == host[key], "Host and release disagree on " + key)
    if final:
        ev.require(host["counts"].get("finished") == 1 and host["counts"].get("block_complete", 0) >= 4,
                   "Queue still open")
        ev.require(len(host["bindings"]) == len(host["retirements"]) + 4, "Unreconciled endpoints")
    return {k: v for k, v in host.items() if k not in ("bindings", "retirements")} | {
        "host_bindings_matched": len(host["bindings"]), "host_receipts_matched": len(host["retirements"])}


if __name__ == "__main__":
    print(json.dumps(snapshot(ev.train.ROOT), sort_keys=True))
