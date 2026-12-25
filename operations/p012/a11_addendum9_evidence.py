"""P012 C1 public evidence and publication-acknowledged model shard retirement.

Only package() emits completed/<name>.json. The publisher checks the pushed
branch and calls verify_public() before sending a retire ACK to this host.
Paths under evaluations/ and training/ are private, including after retirement.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

from experiments.p012 import a11_addendum9 as train
from experiments.p012.evaluation import sha256_file

TRAINING_TARGET = Path("/root/autodl-fs/.p012-a11-c1-20261225/training")
SHARD = re.compile(r"model(?:-\d{5}-of-\d{5})?\.safetensors")
SENSITIVE = re.compile(rb"(?<![a-zA-Z0-9_])/(?:Users|root|home|p012|private/var|mnt)/|seetacloud\.com|GPU-[\da-f]{8}-"
                       rb"|(?:ghp_|github_pat_|hf_|sk-)[a-zA-Z0-9_-]{20,}|BEGIN [A-Z ]*PRIVATE KEY"
                       rb"|(?:password|api_key|access_token|authorization)[\"']?\s*[:=]", re.I)


def require(value, reason):
    if not value:
        raise ValueError(reason)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n").encode()


def safe_name(name):
    require(re.fullmatch("[a-z0-9_]+", name), "Unsafe name")
    return name


def directory(root, *parts, create=False):
    path = root
    for part in parts:
        path = path / part
        if create:
            path.mkdir(exist_ok=True)
        if path.is_symlink():
            require(path == train.ROOT / "training" and not TRAINING_TARGET.is_symlink()
                    and path.resolve(strict=True) == TRAINING_TARGET.resolve(strict=True),
                    "Unexpected directory alias")
            path = TRAINING_TARGET.resolve(strict=True)
        require(path.is_dir(), "Missing directory")
    return path


def blob(path):
    require(stat.S_ISREG(path.lstat().st_mode), "Not a regular evidence file")
    return path.read_bytes()


def syncdir(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(path, data):
    """Atomic, no overwrite. A repeated identical publication is idempotent."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        try:
            os.link(tmp, path)
        except FileExistsError:
            require(blob(path) == data, "Existing immutable record differs")
        syncdir(path.parent)
    finally:
        tmp.unlink()


def identity(req, name, run):
    m, task, epoch = req["model"], req["task"], req["epoch"]
    require(m in train.FAMILIES and task in train.RATES and type(epoch) is int, "C1 only")
    if run is None:
        require(epoch == 0 and set(req) == {"model", "task", "epoch"}, "Unexpected baseline")
        expected, source = f"base_{m}_{task}", None
    else:
        require(set(req) == {"model", "task", "epoch", "draw", "arm", "lr", "attempt"}, "Unexpected request")
        arm = req["arm"]
        source = train.run_id(m, task, req["draw"], arm, req["lr"], req["attempt"])
        require(epoch in ((2, 4, 8, 16) if arm == "R" else (2,)), "Unknown snapshot")
        expected = source + (f"_step{epoch*64}" if arm == "R" and epoch < 16 else "")
        require(run == expected, "Wrong training run")
    require(name in (expected, expected+"_retry"), "Wrong evidence directory")
    return source


def training_files(root, run, source, request, files):
    work = directory(root, "training", run)
    src = directory(root, "training", source)
    state_dir = directory(src, "checkpoint")
    raw = blob(work / "MANIFEST.json")
    man = json.loads(raw)
    status = blob(work / "STATUS.json")
    require(json.loads(status) == {"run_id": run, "success": True} and man["run_id"] == run
            and man["protocol"] == train.PROTOCOL and man["package_a_sha256"] == train.DATA_SHA
            and not man["control_only"], "Unverified training")
    spec = man["c1"]
    require((spec["model"], spec["task"], spec["draw"], spec["cell"], spec["lr"], spec["seed"]) ==
            (request["model"], request["task"], request["draw"], request["arm"], request["lr"], 17),
            "Request and training disagree")
    if run != source:
        require(man["source_run"] == source and man["step"] == request["epoch"]*64 and
                man["source_manifest_sha256"] == sha(blob(src / "MANIFEST.json")), "Wrong R source")
    checkpoint = blob(work / "CHECKPOINT_FILES.json")
    require(sha(blob(directory(src, "inputs") / "examples.jsonl")) == spec["data"]["sha256"],
            "Training bytes changed")
    state = blob(state_dir / "trainer_state.json")
    curve = train.losses(json.loads(state), train.grid_dose(request["arm"])["expected_updates"])
    first = blob(src / "SMOKE.json")
    require(json.loads(first)["observed"] == curve[0] and json.loads(first)["passed"] is not False,
            "Training first-step check failed")
    timing = json.loads(blob(src / "TIMING.json"))
    require(timing["success"] and timing["code_commit"] == man["code_commit"], "Unsuccessful trainer")
    public = {k: v for k, v in man.items() if k not in ("effective_config", "device_index")}
    files.update({"training/MANIFEST.json": encode(dict(public, native_manifest_sha256=sha(raw))),
                  "training/STATUS.json": status, "training/CHECKPOINT_FILES.json": checkpoint,
                  "training/SMOKE.json": first, "training/checkpoint/trainer_state.json": state,
                  "training/TIMING.json": encode({k: timing[k] for k in
                     ("wall_seconds", "peak_gpu_memory_MiB_sampled", "code_commit", "success")})})
    if spec["is_control_pair"]:
        proof = blob(root / "CONTROL_PASS.json")
        require(json.loads(proof)["pass"] is True and json.loads(proof)["saved"] == source, "Unpassed control")
        files["training/CONTROL_PASS.json"] = proof
    return sha(raw), sha(checkpoint), man["code_commit"]


def native_raw(gen):
    """Return the exact native bytes, including after a published run is compressed."""
    path = gen / "raw.jsonl"
    if path.exists() or path.is_symlink():
        return blob(path)
    return gzip.decompress(blob(gen / "raw.jsonl.gz"))


def retain_streams(root, name, stages):
    """Called under the retirement lock after binding the public release to the host."""
    kept = []
    for stage in stages:
        require(stage in ("validation", "greedy", "sampled"), "Unknown generation stream")
        gen = directory(root, "evaluations", safe_name(name), stage, "generation")
        original, packed = gen / "raw.jsonl", gen / "raw.jsonl.gz"
        data = native_raw(gen)
        digest = json.loads(blob(gen / "GENERATION_COMPLETE.json"))["raw_sha256"]
        require(sha(data) == digest, "Native stream changed before compression")
        if not packed.exists():
            publish(packed, gzip.compress(data, compresslevel=5, mtime=0))
        content = blob(packed)
        require(gzip.decompress(content) == data and packed.stat().st_nlink == 1, "Bad compressed stream")
        if original.exists():
            require(blob(original) == data and original.stat().st_nlink == 1, "Native stream changed")
            original.unlink()
            syncdir(gen)
        kept.append(dict(endpoint=stage, raw_sha256=digest, raw_bytes=len(data),
                         gzip_sha256=sha(content), gzip_bytes=len(content)))
    return kept


def endpoint(folder, stage, req, run, training_sha, checkpoint_sha, files):
    gen, scores = directory(folder, "generation"), directory(folder, "scores")
    inputs = blob(folder / "inputs.jsonl")
    order = [json.loads(line)["id"] for line in inputs.splitlines()]
    n = 8 if stage == "sampled" else 1
    count = 500 if stage == "validation" else (1319 if req["task"] == "gsm8k" else 5000)
    require(len(order) == len(set(order)) == count, "Unexpected endpoint size")
    native = blob(gen / "MANIFEST.json")
    m = json.loads(native)
    done = json.loads(blob(gen / "GENERATION_COMPLETE.json"))
    score = json.loads(blob(scores / "MANIFEST.json"))
    summary = blob(scores / "SUMMARY.json")
    labels = blob(scores / "labels.jsonl")
    raw = native_raw(gen)
    cfg = m["config"]
    require((cfg["task"], cfg["n"], cfg["protocol"], cfg["max_tokens"], cfg["temperature"]) ==
            (req["task"], n, "omi2", 4096, .7 if n == 8 else 0)
            and cfg["training_run_id"] == run and cfg["checkpoint_manifest_sha256"] == checkpoint_sha,
            "Wrong evaluation endpoint")
    require(m["input_sha256"] == score["input_sha256"] == sha(inputs) and
            score["raw_sha256"] == done["raw_sha256"] == sha(raw) and score["labels_sha256"] == sha(labels)
            and score["generation_manifest_sha256"] == sha(native) and score["code_commit"] == m["code_commit"]
            and done["requests"] == count and done["draws"] == count*n, "Native score chain changed")
    if run:
        proof = m["checkpoint_verification"]
        require(proof["training_run_id"] == run and proof["training_manifest_sha256"] == training_sha
                and proof["checkpoint_manifest_sha256"] == checkpoint_sha, "Generation cites different weights")
        cfg["model"] = "checkpoint:" + run
    # Retain generated text, output tokens and sampling seeds. Replace private
    # prompt token sequences by their digests and lengths.
    stream = BytesIO()
    totals = dict.fromkeys(order, 0)
    seen = 0
    for i, (raw_line, label) in enumerate(zip(BytesIO(raw), BytesIO(labels), strict=True)):
        output, verdict = json.loads(raw_line), json.loads(label)
        key = order[i % count], i // count
        require((output["id"], output["draw"]) == (verdict["id"], verdict["draw"]) == key
                and type(verdict["correct"]) is bool, "Raw/label order or response mismatch")
        if n > 1:
            require(output["sampling_seed"] == 20261203 + (i % count)*n + i//count, "V1 seed changed")
        prompt = output.pop("prompt_token_ids")
        output.update(prompt_length=len(prompt), prompt_sha256=sha(encode(prompt)))
        stream.write(encode(output))
        totals[key[0]] += verdict["correct"]
        seen += 1
    require(seen == count*n and json.loads(summary)["accuracy"] == sum(totals.values())/seen,
            "Incorrect scored endpoint size or accuracy")
    public_raw = stream.getvalue()
    public_manifest = encode(dict(m, native_manifest_sha256=sha(native)))
    done.update(native_raw_sha256=done["raw_sha256"], raw_sha256=sha(public_raw))
    score.update(native_raw_sha256=score["raw_sha256"], raw_sha256=sha(public_raw),
                 generation_manifest_sha256=sha(public_manifest))
    files.update({f"{stage}/generation/raw.jsonl": public_raw,
                  f"{stage}/generation/MANIFEST.json": public_manifest,
                  f"{stage}/generation/GENERATION_COMPLETE.json": encode(done),
                  f"{stage}/generation/timing.jsonl": blob(gen / "timing.jsonl"),
                  f"{stage}/scores/labels.jsonl": labels, f"{stage}/scores/MANIFEST.json": encode(score),
                  f"{stage}/scores/SUMMARY.json": summary})
    return totals, m["code_commit"]


def members(root, name, run):
    out = directory(root, "evaluations", safe_name(name))
    row_file = "row.json" if run else "baseline.json"
    files = {p: blob(out / p) for p in ("REQUEST.json", row_file)}
    req = json.loads(files["REQUEST.json"])
    source = identity(req, name, run)
    train_sha, ck_sha, code = training_files(root, run, source, req, files) if run else (None, None, None)
    stages = ["validation"]
    if run:
        stages.append("greedy")
        if req["task"] == "gsm8k" and run == source:
            stages.append("sampled")
    expected = dict(req)
    for stage in stages:
        scores, commit = endpoint(directory(out, stage), stage, req, run, train_sha, ck_sha, files)
        require(re.fullmatch("[0-9a-f]{40}", commit) and code in (None, commit), "Inconsistent source revisions")
        code = commit
        if stage == "validation":
            expected["val_correct"] = sum(scores.values())
        else:
            expected[stage] = scores
    require(json.loads(files[row_file]) == expected, "Scored row differs from native labels")
    timing = json.loads(blob(out / "TIMING.json"))
    require(timing["success"] and timing["code_commit"] == code, "Unsuccessful generation")
    files["TIMING.json"] = encode({k: timing[k] for k in
                                  ("wall_seconds", "peak_gpu_memory_MiB_sampled", "code_commit", "success")})
    for data in files.values():
        require(not SENSITIVE.search(data), "Potential private material in numeric evidence")
    signal = dict(name=name, run=run, row_file=row_file, row_sha256=sha(files[row_file]),
                  checkpoint_manifest_sha256=ck_sha, training_manifest_sha256=train_sha,
                  code_commit=code, protocol=train.PROTOCOL, endpoints=stages,
                  members_sha256={k: sha(v) for k, v in files.items()})
    return files, signal


def check_zip(archive, signal):
    require(len(archive) == signal["zip_bytes"] and sha(archive) == signal["zip_sha256"], "Wrong archive")
    with ZipFile(BytesIO(archive)) as z:
        require(sorted(z.namelist()) == sorted(signal["members_sha256"]), "Archive membership changed")
        for k, digest in signal["members_sha256"].items():
            require(sha(z.read(k)) == digest, "Archive member changed")
    require(signal["members_sha256"][signal["row_file"]] == signal["row_sha256"], "Wrong archive row")


def package(root: Path, out: Path, run: str | None):
    require(out.parent == root/"evaluations", "Expected evaluations/<name>")
    files, signal = members(root, out.name, run)
    data = BytesIO()
    with ZipFile(data, "w") as z:
        for name, body in sorted(files.items()):
            z.writestr(ZipInfo(name), body, compress_type=ZIP_DEFLATED, compresslevel=4)
    archive = data.getvalue()
    signal.update(zip_sha256=sha(archive), zip_bytes=len(archive))
    check_zip(archive, signal)
    publish(directory(root, "archive", create=True) / (out.name+".zip"), archive)
    publish(directory(root, "completed", create=True) / (out.name+".json"), encode(signal))
    return signal


def verify_public(repo: Path, commit: str, archive_path: str, row_path: str, signal: dict):
    """Verify Git blobs at the publisher's confirmed remote commit before ACK."""
    require(re.fullmatch("[0-9a-f]{40}", commit), "Full Git commit required")

    def git_blob(path):
        path = Path(path)
        require(not path.is_absolute() and ".." not in path.parts, "Use repository-relative paths")
        return subprocess.check_output(["git", "-C", str(repo), "cat-file", "blob", f"{commit}:{path}"])

    check_zip(git_blob(archive_path), signal)
    require(sha(git_blob(row_path)) == signal["row_sha256"], "Git row does not match the host")
    return dict(name=signal["name"], commit=commit, zip_sha256=signal["zip_sha256"], row_sha256=signal["row_sha256"])


def validate_shards(folder, entries, pending):
    """Verify every file and every shard before the first unlink."""
    require(all(Path(e["path"]).name == e["path"] for e in entries), "Nested or absolute checkpoint path")
    expected = {e["path"]: e for e in entries}
    shards = [e for e in entries if SHARD.fullmatch(e["path"])]
    require(shards and len(entries) == len(expected), "No unique model shards")
    actual = {p.name for p in folder.iterdir()}
    absent = set(expected)-actual
    acknowledged = {e["path"] for e in shards} | {"tokenizer.json", "tokenizer_config.json", "merges.txt",
                                                    "vocab.json", "added_tokens.json"}
    require(not actual-set(expected) and (not absent or pending and absent <= acknowledged),
            "Checkpoint inventory changed")
    identities = {}
    for name in sorted(actual):
        path = folder / name
        s = path.lstat()
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_size == expected[name]["bytes"]
                and sha256_file(path) == expected[name]["sha256"], "Checkpoint file no longer matches")
        identities[name] = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
    return shards, identities


def pool_tokenizers(root, work, entries):
    """After publication only, retain one byte-identical copy per tokenizer digest."""
    pool = directory(root, "retired_tokenizer_blobs", create=True)
    folder = directory(work, "checkpoint")
    selected = [e for e in entries if e["path"] in
                {"tokenizer.json", "tokenizer_config.json", "merges.txt", "vocab.json", "added_tokens.json"}]
    for item in selected:
        digest = item["sha256"]
        require(re.fullmatch(r"[a-f0-9]{64}",digest), "Unexpected tokenizer hash")
        source, target = folder/item["path"], pool/digest
        if source.exists():
            raw = blob(source)
            require(sha(raw)==digest and len(raw)==item["bytes"], "Tokenizer changed")
            if not target.exists():
                publish(target,raw)
        require(sha(blob(target))==digest and target.stat().st_size==item["bytes"], "Missing tokenizer backup")
        if source.exists():
            require(sha(blob(source))==digest and source.stat().st_nlink==1, "Unexpected tokenizer alias")
            source.unlink()
    syncdir(folder)
    return selected


def retire(root, name, commit, zip_sha256, row_sha256):
    safe_name(name)
    require(re.fullmatch("[a-f0-9]{40}", commit), "Invalid release commit")
    signal = json.loads(blob(directory(root, "completed") / (name+".json")))
    run = signal["run"]
    require(signal["name"] == name and run and signal["zip_sha256"] == zip_sha256
            and signal["row_sha256"] == row_sha256, "No matching training publication")
    safe_name(run)
    dest = directory(root, "receipts", create=True)
    receipt = dest / (name+".json")
    ack = dict(name=name, run=run, commit=commit, zip_sha256=zip_sha256, row_sha256=row_sha256)
    intent = dest / (name+".intent")
    with (dest / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if receipt.exists():
            prior = json.loads(blob(receipt))
            require(all(prior[k] == v for k, v in ack.items()), "Different ACK already recorded")
            return prior
        if root == train.ROOT or (root/"note1"/"REQUIRED").exists():
            from operations.p012.a11_note1_evidence import verify_ack
            ack["note1"] = verify_ack(root, name, signal)
        _, current = members(root, name, run)
        require(current == {k: v for k, v in signal.items() if k not in ("zip_sha256", "zip_bytes")},
                "Host no longer matches the completion signal")
        check_zip(blob(directory(root, "archive") / (name+".zip")), signal)
        work = directory(root, "training", run)
        ckpt = directory(work, "checkpoint")
        manifest = blob(work / "CHECKPOINT_FILES.json")
        require(sha(manifest) == signal["checkpoint_manifest_sha256"], "Wrong checkpoint manifest")
        shards, identities = validate_shards(ckpt, json.loads(manifest), intent.exists())
        plan = dict(ack, checkpoint_manifest_sha256=sha(manifest),
                    training_manifest_sha256=signal["training_manifest_sha256"], shards=shards)
        publish(intent, encode(plan))
        streams = retain_streams(root, name, signal["endpoints"])
        fd = os.open(ckpt, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for item in shards:
                filename = item["path"]
                if filename not in identities:
                    continue
                s = os.stat(filename, dir_fd=fd, follow_symlinks=False)
                require((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) == identities[filename] and
                        s.st_nlink == 1 and stat.S_ISREG(s.st_mode), "Shard identity changed")
                os.unlink(filename, dir_fd=fd)
            os.fsync(fd)
        finally:
            os.close(fd)
        copied = pool_tokenizers(root, work, json.loads(manifest))
        result = dict(plan, native_streams=streams, tokenizers_kept_by_digest=copied,
                      retired_utc=datetime.now(timezone.utc).isoformat(),
                      retired_bytes=sum(s["bytes"] for s in shards))
        publish(receipt, encode(result))
        return result


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["retire"])
    for key in ("name", "commit", "zip_sha256", "row_sha256"):
        p.add_argument(key)
    p.add_argument("--root", type=Path, default=train.ROOT)
    a = p.parse_args()
    print(json.dumps(retire(a.root, a.name, a.commit, a.zip_sha256, a.row_sha256)))
