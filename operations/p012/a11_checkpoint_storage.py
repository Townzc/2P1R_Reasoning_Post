"""Apply the owner's Addendum 4 checkpoint retention order on the training host."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from zipfile import ZipFile

OPS = Path("/p012/stage/addendum4-ops")
TRAINING = Path("/p012/training")
RUNS = Path("/p012/runs")
LEGACY = Path("/root/autodl-tmp/p012-a11/training-original-retained")
DURABLE = Path("/root/autodl-fs/.p012-a11-retained/addendum4-20261203")
RETURN = Path("/root/autodl-tmp/a11-return-20261203")
REVIEW = "75b14bb61c8a34124b4f7b069d46b3e53b9710ea"
SCIENCE = "7351c9bbe051ab61687efa10514bc371eab16404"
P1 = re.compile(r"a11_p1_(qwen_instruct_math|llama_instruct_math|llama_base_gsm8k)_p(16|32|64|128|256)_k1_e2_s17_v1")
H2 = re.compile(r"a11_h2_llama_instruct_gsm8k_(p512_k1_e2|p512_k8_e2)(_lr3em0[56])?_s17_v1|a11_h2_llama_instruct_gsm8k_(p4096_k1_e2|p512_k1_e16)_s17_v1")
D_LADDER = re.compile(r"a11_d_[gm][12]_")
GIB = 2**30


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024**2), b""):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(obj, indent=2) + "\n").encode()
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing checkpoint record differs: {path.name}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        tmp = Path(f.name)
    tmp.replace(path)


def tier(run, parents, updates, protected):
    if (run in protected or run.startswith(("a11_b3_", "a11_h1_"))
            or D_LADDER.match(run) and parents >= 16384):
        return "protected"
    if P1.fullmatch(run):
        return "published_p1"
    expensive_gsm8k_pair = (run.startswith(("a11_d_g1_", "a11_d_g2_")) and
                            run.endswith("_p8192_k2_e2_s17_v1") and (parents, updates) == (8192, 4096))
    if H2.fullmatch(run) or run.startswith("a11_g1_") or expensive_gsm8k_pair:
        return "last_resort"
    short_group = run.startswith(("a11_b1_", "a11_e1_", "a11_s1_llama_base_", "a11_b0_math_"))
    short_ladder = D_LADDER.match(run) and parents in (512, 4096)
    if (short_group or short_ladder) and 0 < updates <= 1024:
        return "old_short"
    return "retain"


def authorize():
    owner = read(OPS / "OWNER_RETENTION.json")
    registry = OPS / "STORAGE_REGISTRY.json"
    v1 = OPS / "V1_CHECKPOINTS.json"
    if (owner["review_commit"] != REVIEW or owner["authorized"] is not True
            or owner["storage_runner_sha256"] != digest(Path(__file__).resolve())
            or owner["registry_sha256"] != digest(registry) or owner["v1_registry_sha256"] != digest(v1)):
        raise ValueError("Retention instructions or source registry changed")
    protected = {s["training_run_id"] for s in read(v1).values()}
    records = read(registry)
    if len(protected) != 13 or sorted(protected) != records["protected_v1"]:
        raise ValueError("V1 protection list differs from the frozen 13")
    return records["historical"], protected


def published_new(run, ack=None):
    arm = run.removeprefix("a11_").removesuffix("_s17_v1")
    group = arm.split("_")[0]
    stem = run + "_greedy_v1"
    if ack is None:
        ack = read(OPS / "published" / (stem + "_PUBLISHED.json"))
    folder = DURABLE / "public" / group
    meta = read(folder / (stem + ".json"))
    archive = folder / (stem + ".zip")
    if (ack["arm"] != arm or meta["arm"] != arm or meta["science_commit"] != SCIENCE
            or not re.fullmatch("[0-9a-f]{40}", ack["release_commit"])
            or ack["checkpoint_manifest_sha256"] != meta["checkpoint_manifest_sha256"]
            or ack["evidence_sha256"] != meta["evidence_sha256"] or digest(archive) != ack["evidence_sha256"]):
        raise ValueError("Published archive or endpoint ACK differs")
    with ZipFile(archive) as z:
        if (z.testzip() is not None or read(RUNS / stem / "RESULTS.json") != meta["result"]
                or meta["result"] != json.loads(z.read("RESULTS.json"))
                or z.read("training/CHECKPOINT_FILES.json") != (TRAINING / run / "CHECKPOINT_FILES.json").read_bytes()):
            raise ValueError("Published endpoint and its native run disagree")
        native = z.read("training/MANIFEST.json")
        t = json.loads(native)
    return dict(ack, training_manifest_sha256=hashlib.sha256(native).hexdigest(),
                parents=t["dose"]["parents"], updates=t["dose"]["expected_updates"])


def run_directory(run):
    if not re.fullmatch(r"a11_[a-z0-9_]+", run):
        raise ValueError("Invalid training run name")
    directory = TRAINING / run
    if directory.is_symlink() and directory.resolve(strict=True) != LEGACY.resolve(strict=True) / run:
        raise ValueError("Unexpected checkpoint directory alias")
    if (directory / "checkpoint").is_symlink():
        raise ValueError("Unexpected final checkpoint alias")
    return directory


def placement(run, spec):
    directory = run_directory(run)
    manifest = directory / "CHECKPOINT_FILES.json"
    if digest(manifest) != spec["checkpoint_manifest_sha256"]:
        raise ValueError(f"Candidate manifest changed for {run}")
    device = (directory / "checkpoint").stat().st_dev
    allocated = 0
    for shard in (s for s in read(manifest) if s["path"].endswith(".safetensors")):
        name = shard["path"]
        path = directory / "checkpoint" / name
        if Path(name).name != name or path.is_symlink() or not path.is_file():
            raise ValueError(f"Unbound or missing shard in {run}")
        st = path.stat()
        if st.st_dev != device or st.st_size != shard["bytes"]:
            raise ValueError(f"Shard device or size changed for {run}")
        if st.st_nlink == 1:
            allocated += st.st_blocks * 512
    return device, allocated


def acquire_candidate(run, spec, protected, allowed, reason, required_device=None):
    if not re.fullmatch(r"a11_[a-z0-9_]+", run):
        raise ValueError("Invalid training run name")
    group = tier(run, spec["parents"], spec["updates"], protected)
    if group not in {"published_p1", "old_short", "last_resort"} or group not in allowed:
        raise ValueError(f"Checkpoint {run} is outside this deletion tier")
    directory, ledger = run_directory(run), DURABLE / "retirement"
    manifest, checkpoint = directory / "CHECKPOINT_FILES.json", directory / "checkpoint"
    if required_device is not None and checkpoint.stat().st_dev != required_device:
        raise ValueError(f"Checkpoint moved to another volume during admission: {run}")
    if digest(manifest) != spec["checkpoint_manifest_sha256"]:
        raise ValueError(f"Checkpoint directory or manifest changed for {run}")
    if digest(directory / "MANIFEST.json") != spec["training_manifest_sha256"]:
        raise ValueError(f"Training manifest changed for {run}")
    t = read(directory / "MANIFEST.json")
    if (read(directory / "STATUS.json") != {"run_id": run, "success": True}
            or t["run_id"] != run or (t["dose"]["parents"], t["dose"]["expected_updates"]) != (spec["parents"], spec["updates"])):
        raise ValueError(f"Training is incomplete or belongs to another run: {run}")
    weights = [f for f in read(manifest) if f["path"].endswith(".safetensors")]
    if not weights or len({f["path"] for f in weights}) != len(weights):
        raise ValueError("Invalid weight shard manifest")
    declared = ledger / (run + "_DECLARED.json")
    finished = ledger / (run + "_RETIRED.json")
    for f in weights:
        p = checkpoint / f["path"]
        if Path(f["path"]).name != f["path"] or p.is_symlink():
            raise ValueError("Unexpected weight shard path")
    if finished.exists():
        result = read(finished)
        if result["checkpoint_manifest_sha256"] != spec["checkpoint_manifest_sha256"] or any((checkpoint / f["path"]).exists() for f in weights):
            raise ValueError("Previously retired weights changed")
        return result
    if declared.exists():
        intent = read(declared)
        if (intent["weights"] != weights or intent["checkpoint_manifest_sha256"] != spec["checkpoint_manifest_sha256"]
                or intent["run_name"] != run or intent["tier"] != group or intent["release_commit"] != spec["release_commit"]):
            raise ValueError("Incomplete retirement record differs from the checkpoint")
    else:
        intent = {"run_name": run, "checkpoint_manifest_sha256": spec["checkpoint_manifest_sha256"],
                  "tier": group, "reason": reason, "release_commit": spec["release_commit"], "evidence_sha256": spec["evidence_sha256"],
                  "volume_device": checkpoint.stat().st_dev, "weights": weights, "started_utc": now()}
    for f in weights:
        p = checkpoint / f["path"]
        if p.exists():
            if not p.is_file() or p.stat().st_size != f["bytes"] or digest(p) != f["sha256"]:
                raise ValueError(f"Weight shard hash differs for {run}")
        elif not declared.exists():
            raise ValueError(f"Weight shard already missing without a retirement record: {run}")
    save(declared, intent)
    for f in weights:
        (checkpoint / f["path"]).unlink(missing_ok=True)
    result = {**intent, "completed_utc": now(), "weight_bytes": sum(f["bytes"] for f in weights)}
    save(finished, result)
    return result


def release_p1(run, protected):
    if not P1.fullmatch(run):
        raise ValueError("Release a trained P1 checkpoint")
    return acquire_candidate(run, published_new(run), protected, {"published_p1"}, "P1 evidence verified and published")


def space():
    return {"training": shutil.disk_usage(TRAINING).free, "evaluation": shutil.disk_usage(RUNS).free}


def volume_devices():
    return {"training": TRAINING.stat().st_dev, "evaluation": RUNS.stat().st_dev}


def admissions(run, family, historical, protected, inspect_only=False):
    if not re.fullmatch(r"a11_[a-z0-9_]+", run) or family not in {"qwen", "llama"}:
        raise ValueError("Invalid requested training run")
    required = {"training": (7 * GIB if family == "qwen" else 11 * GIB // 2), "evaluation": 2 * GIB}
    devices = volume_devices()
    targets = {}
    for name, device in devices.items():
        targets[device] = targets.get(device, 0) + required[name]
    def by_device(measured):
        return {device: measured[name] for name, device in devices.items()}
    initial = space()
    retired = []
    waiting_for_publication = []
    decisions = DURABLE / "space-checks"
    def candidate_order(item):
        name, spec = item
        return (name.endswith("_p8192_k2_e2_s17_v1"), spec["updates"], name)
    # Always recover a previously interrupted, fully declared retirement first.
    ledger = DURABLE / "retirement"
    candidates = dict(historical)
    if not inspect_only:
        for ack in sorted((OPS / "published").glob("*_PUBLISHED.json")):
            arm = read(ack)["arm"]
            candidate = "a11_" + arm + "_s17_v1"
            if P1.fullmatch(candidate) or H2.fullmatch(candidate):
                if not (ledger / (candidate + "_RETIRED.json")).exists():
                    candidates[candidate] = None
        for intent_path in sorted(ledger.glob("*_DECLARED.json")):
            intent = read(intent_path)
            name = intent["run_name"]
            if not (ledger / (name + "_RETIRED.json")).exists():
                if name not in candidates:
                    raise ValueError(f"Unbound pending retirement: {name}")
                spec = candidates[name] or published_new(name)
                retired.append(acquire_candidate(name, spec, protected, {intent["tier"]}, intent["reason"])["run_name"])
        # Every acknowledged P1 is due for retirement whether or not another run needs space.
        for name in sorted(candidates):
            if P1.fullmatch(name) and not (ledger / (name + "_RETIRED.json")).exists():
                retired.append(release_p1(name, protected)["run_name"])
        measured = by_device(space())
        short_devices = {dev for dev in targets if measured[dev] < targets[dev]}
        if short_devices:
            # An already-scored P1 can release its weights as soon as its public Git ACK arrives.
            for meta_path in (DURABLE / "public/p1").glob("*.json"):
                meta = read(meta_path)
                name = "a11_" + meta["arm"] + "_s17_v1"
                ack = OPS / "published" / (meta_path.stem + "_PUBLISHED.json")
                if (P1.fullmatch(name) and not ack.exists() and not (ledger / (name + "_RETIRED.json")).exists()
                        and (TRAINING / name / "CHECKPOINT_FILES.json").is_file()):
                    dev, allocated = placement(name, meta)
                    if dev in short_devices and allocated > 0:
                        waiting_for_publication.append(name)
        if not waiting_for_publication and short_devices:
            available = {"old_short": [], "last_resort": []}
            for name, spec in candidates.items():
                if (name == run or name in protected or P1.fullmatch(name) or not (TRAINING / name / "CHECKPOINT_FILES.json").is_file()
                        or (ledger / (name + "_RETIRED.json")).exists()):
                    continue
                if spec is None:
                    if not H2.fullmatch(name):
                        continue
                    spec = published_new(name)
                group = tier(name, spec["parents"], spec["updates"], protected)
                if group in available:
                    available[group].append((name, spec))
            planned = []
            projected = dict(measured)
            for wanted, options in available.items():
                for name, spec in sorted(options, key=candidate_order):
                    if all(projected[d] >= needed for d, needed in targets.items()):
                        break
                    device, allocated = placement(name, spec)
                    if device not in targets or projected[device] >= targets[device] or not allocated:
                        continue
                    projected[device] += allocated
                    planned.append((wanted, name, spec, device))
            # Do not retire an optional checkpoint unless the whole plan fits both volumes.
            # Actual free bytes are authoritative when quota updates lag behind an unlink.
            if all(projected[d] >= needed for d, needed in targets.items()):
                for wanted, name, spec, device in planned:
                    if by_device(space())[device] >= targets[device]:
                        continue
                    result = acquire_candidate(name, spec, protected, {wanted}, f"Space before {run}", required_device=device)
                    retired.append(result["run_name"])
    final = space()
    ok = all(by_device(final)[d] >= needed for d, needed in targets.items())
    output = {"run_name": run, "family": family, "checked_utc": now(), "inspect_only": inspect_only,
              "distinct_volumes": len(targets) == 2, "required_bytes": required, "free_before_bytes": initial,
              "free_after_bytes": final, "retired_during_check": retired, "awaiting_p1_publication": sorted(waiting_for_publication),
              "admitted": ok}
    name = run + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
    save(decisions / name, output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inspect", "before", "ack", "published"))
    parser.add_argument("run")
    parser.add_argument("--family", choices=("qwen", "llama"))
    a = parser.parse_args()
    os.umask(0o077)
    with (OPS / "storage.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        registry, protected = authorize()
        if a.action == "ack":
            path = Path(a.run)
            ack = read(path)
            run = "a11_" + ack["arm"] + "_s17_v1"
            expected = run + "_greedy_v1_PUBLISHED.json"
            if not (P1.fullmatch(run) or H2.fullmatch(run)) or path.name != expected:
                raise ValueError("Expected a named P1 or H2 training release")
            published_new(run, ack)
            save(OPS / "published" / expected, ack)
            result = {"recorded_release": ack}
        elif a.action == "published":
            result = release_p1(a.run, protected)
        else:
            result = admissions(a.run, a.family, registry, protected, inspect_only=a.action == "inspect")
        deleted = result.get("retired_during_check", [])
        if a.action == "published":
            deleted = [result["run_name"]]
        for run in deleted:
            name = run + "_RETIRED.json"
            save(RETURN / name, read(DURABLE / "retirement" / name))
        print(json.dumps(result), flush=True)
        if result.get("admitted") is False:
            sys.exit(3)


if __name__ == "__main__":
    main()
