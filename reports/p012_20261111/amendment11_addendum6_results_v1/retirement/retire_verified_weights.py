"""Retire weight shards after verifying one published Addendum 6 endpoint on its training host."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

SCIENCE = "0b780449f8b186b219151d4c3ec4c64dadb51067"
REPORT = "reports/p012_20261111/amendment11_addendum6_results_v1"
PUBLIC = "https://raw.githubusercontent.com/Townzc/2P1R_Reasoning_Post"
ROOT = Path("/p012")


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def immutable(path, data):
    if path.exists():
        if read(path) != data:
            raise ValueError("Existing deletion record differs")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        output.write((json.dumps(data, indent=2) + "\n").encode())
        output.flush()
        os.fsync(output.fileno())
    os.replace(output.name, path)


def now():
    return datetime.now(timezone.utc).isoformat()


def free():
    return {k: shutil.disk_usage(ROOT / k).free for k in ("training", "runs")}


def release_entry(ack):
    commit = ack["release_commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Use an immutable public release commit")
    url = f"{PUBLIC}/{commit}/{REPORT}/INDEX.json"
    data = subprocess.check_output(["curl", "-q", "-fsSL", "--retry", "3", "--connect-timeout", "12",
                                    "--max-time", "90", url])
    index = json.loads(data)
    if index["science_commit"] != SCIENCE:
        raise ValueError("Unexpected public scientific commit")
    return index["endpoints"][ack["key"]]


def run(ack, checkout, reference_dir):
    from experiments.p012 import a11_addendum6 as registry, a11_grid as grid
    if ack["science_commit"] != SCIENCE:
        raise ValueError("Unexpected scientific commit")
    key = ack["key"]
    inventory = {registry.key(arm, seed): (arm, seed) for arm in registry.registered(grid.Arm)
                 for seed in (17, 29) if seed == 17 or registry.secondary_seed(arm)}
    arm, seed = inventory[key]
    mode = registry.disposition(arm, seed)
    if mode not in {"retained_h1_h2", "train", "conditional"}:
        raise ValueError("Only an eligible trained checkpoint can be retired")
    published = release_entry(ack)
    wanted = {"sampled"} if mode == "retained_h1_h2" else {"greedy"}
    if registry.samples(arm):
        wanted.add("sampled")
    if set(ack["archives"]) != wanted or set(published) != wanted:
        raise ValueError("The endpoint lacks a required published phase")
    run_name = ack["run_name"]
    if not re.fullmatch(r"a11_[a-z0-9_]+", run_name):
        raise ValueError("Invalid run name")
    directory = ROOT / "training" / run_name
    if directory.is_symlink():
        expected = (ROOT / "training-original-retained" / run_name).resolve(strict=True)
        if directory.resolve(strict=True) != expected:
            raise ValueError("Unexpected training directory alias")
    if (directory / "checkpoint").is_symlink():
        raise ValueError("Unexpected final checkpoint alias")
    original = None
    if mode == "retained_h1_h2":
        record = registry.historical(arm, seed)
        original = reference_dir / record["archive"]
        if digest(original) != record["sha256"] or record["sha256"] != ack["reviewed_original_greedy_sha256"]:
            raise ValueError("Historical greedy evidence differs")
    elif run_name not in {f"a11_{key}_v1", f"a11_{key}_v2"}:
        raise ValueError("The fresh checkpoint belongs to a different endpoint")
    for phase in sorted(wanted):
        name = ack["archives"][phase]["name"]
        if not re.fullmatch(re.escape("a11_" + key) + r"_v[12]_" + phase + r"_v[12]", name):
            raise ValueError("Invalid native phase directory")
        entry = published[phase]
        native = ROOT / "runs" / name / "evidence.zip"
        if (Path(entry["archive"]).stem != name or digest(native) != entry["sha256"]
                or entry["sha256"] != ack["archives"][phase]["sha256"]):
            raise ValueError("Published evidence differs from the native archive")
        with ZipFile(native) as archive:
            if archive.testzip() is not None:
                raise ValueError("Native archive failed integrity check")
            generation = json.loads(archive.read("evaluation/generation/MANIFEST.json"))
            config = generation["config"]
            if (generation["code_commit"] != SCIENCE or config["training_run_id"] != run_name
                    or config["checkpoint_manifest_sha256"] != ack["checkpoint_manifest_sha256"]):
                raise ValueError("Native generation used a different checkpoint")
        if phase == "greedy":
            original = native
    manifest = directory / "CHECKPOINT_FILES.json"
    if digest(manifest) != ack["checkpoint_manifest_sha256"]:
        raise ValueError("Native checkpoint manifest differs")
    train = directory / "MANIFEST.json"
    with ZipFile(original) as archive:
        if (archive.read("training/CHECKPOINT_FILES.json") != manifest.read_bytes()
                or archive.read("training/MANIFEST.json") != train.read_bytes()
                or read(train)["run_id"] != run_name):
            raise ValueError("Original training identity differs")
    weights = [r for r in read(manifest) if r["path"].endswith(".safetensors")]
    if not weights or len({r["path"] for r in weights}) != len(weights):
        raise ValueError("Expected unique weight shards")
    protected_file = checkout / "reports/p012_20261111/amendment11_addendum4_review_v1/V1_CHECKPOINTS.json"
    protected = {x["training_run_id"] for x in read(protected_file).values()}
    if len(protected) != 13 or run_name in protected:
        raise ValueError("The checkpoint is protected by V1")
    ledger = (ROOT / "training").resolve().parent / "addendum6-checkpoint-retirement"
    ledger.mkdir(mode=0o700, exist_ok=True)
    intent_path = ledger / (run_name + "_DECLARED.json")
    finished_path = ledger / (run_name + "_RETIRED.json")
    identity = {"run_name": run_name, "endpoint": key, "science_commit": SCIENCE, "release_commit": ack["release_commit"],
                "checkpoint_manifest_sha256": ack["checkpoint_manifest_sha256"], "training_manifest_sha256": digest(train),
                "published_archives": {p: v["sha256"] for p, v in published.items()}, "weights": weights}
    if intent_path.exists():
        intent = read(intent_path)
        if any(intent.get(k) != v for k, v in identity.items()):
            raise ValueError("Pending retirement identity differs")
    else:
        intent = dict(identity, started_utc=now(), free_before_bytes=free())
    remaining = []
    for weight in weights:
        name = weight["path"]
        if Path(name).name != name:
            raise ValueError("Invalid weight filename")
        p = directory / "checkpoint" / name
        if p.is_symlink():
            raise ValueError("Unexpected weight alias")
        if not p.exists() and intent_path.exists():
            continue
        if (not p.is_file() or p.stat().st_size != weight["bytes"] or digest(p) != weight["sha256"]):
            raise ValueError("A native weight differs from the checkpoint manifest")
        remaining.append(p)
    if finished_path.exists():
        if remaining:
            raise ValueError("Retirement already completed but weights are present")
        return read(finished_path)
    immutable(intent_path, intent)
    for path in remaining:
        path.unlink()
    result = dict(intent, completed_utc=now(), weight_bytes=sum(w["bytes"] for w in weights), free_after_bytes=free())
    immutable(finished_path, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--phase-lock", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    checkout = args.checkout.resolve(strict=True)
    os.chdir(checkout)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"])
    if head != SCIENCE or status:
        raise ValueError("Expected the clean approved checkout")
    sys.path.insert(0, str(checkout))
    with args.phase_lock.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(json.load(sys.stdin), checkout, args.references), indent=2))
