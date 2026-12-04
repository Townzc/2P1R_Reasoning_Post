"""Confirm public Git blobs before admitting completed P1 and H2 checkpoints to the retention policy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

if __package__:
    from . import a11_checkpoint_storage as storage
else:
    import a11_checkpoint_storage as storage

REPOSITORY = "Townzc/2P1R_Reasoning_Post"
BRANCH = "codex/icml-acl-2027"
API = "https://api.github.com/repos/" + REPOSITORY
PUBLIC = "reports/p012_20261111"
GROUPS = {"p1": 15, "h2": 8}


def github(path):
    req = Request(API + path, headers={"User-Agent": "P012-evidence-verification", "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=12) as reply:
        return json.load(reply)


def published_files(folder, revision):
    try:
        entries = github(f"/contents/{PUBLIC}/{folder}?ref={revision}")
    except HTTPError as error:
        if error.code == 404:
            return {}
        raise
    return {e["name"]: e for e in entries if e["type"] == "file"}


def git_blob(path):
    h = hashlib.sha1()
    h.update(f"blob {path.stat().st_size}".encode() + bytes([0]))
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024**2), b""):
            h.update(block)
    return h.hexdigest()


def matches(rows, path):
    entry = rows.get(path.name)
    return bool(entry and entry["size"] == path.stat().st_size and entry["sha"] == git_blob(path))


def evidence_matches(folder, stem, metadata, files, routes):
    if metadata["science_commit"] != storage.SCIENCE or metadata["review"] != storage.REVIEW:
        raise ValueError("Unexpected scientific revision or code review")
    native_routes = {phase: folder / "routing" / f"{stem}_{phase}.json" for phase in ("train", "eval")}
    return (matches(files, folder / (stem + ".json")) and matches(files, folder / (stem + ".zip"))
            and set(metadata["phase_route_sha256"]) == {"train", "eval"}
            and all(matches(routes, path) and storage.digest(path) == metadata["phase_route_sha256"][phase]
                    for phase, path in native_routes.items()))


def pending_runs(group):
    folder = storage.DURABLE / "public" / group
    pattern = storage.P1 if group == "p1" else storage.H2
    for meta in sorted(folder.glob("*.json")):
        run = meta.stem.removesuffix("_greedy_v1")
        if not pattern.fullmatch(run):
            continue
        ack = storage.OPS / "published" / (meta.stem + "_PUBLISHED.json")
        retired = storage.DURABLE / "retirement" / (run + "_RETIRED.json")
        if not ack.is_file() or (group == "p1" and not retired.is_file()):
            yield run, meta, ack


def process(command, argument):
    tool = storage.OPS / "a11_checkpoint_storage.py"
    subprocess.run([sys.executable, "-B", str(tool), command, str(argument)], check=True)


def confirm_group(group, pending, revision):
    remote = f"amendment11_{group}_s17_v1"
    files = published_files(remote, revision)
    routes = published_files(remote + "/routing", revision) if files else {}
    for run, path, ack in pending:
        if not ack.exists():
            metadata = storage.read(path)
            if not evidence_matches(path.parent, path.stem, metadata, files, routes):
                continue
            payload = {"arm": metadata["arm"], "release_commit": revision, "evidence_sha256": metadata["evidence_sha256"],
                       "checkpoint_manifest_sha256": metadata["checkpoint_manifest_sha256"]}
            # A separate guard checks the SHA-256 evidence, training manifest and result from the native run.
            confirmed = storage.RETURN / ("github-" + revision[:8]) / ack.name
            storage.save(confirmed, payload)
            process("ack", confirmed)
        if group == "p1":
            process("published", run)


def finished():
    base = storage.DURABLE / "retirement"
    return (len(list(base.glob("a11_p1_*_RETIRED.json"))) == GROUPS["p1"]
            and len(list((storage.OPS / "published").glob("a11_h2_*_PUBLISHED.json"))) == GROUPS["h2"])


def monitor():
    last = {}
    while not finished():
        pending = {g: list(pending_runs(g)) for g in GROUPS}
        for run, _, ack in pending["p1"]:
            if ack.is_file():
                process("published", run)
        pending["p1"] = [entry for entry in pending["p1"] if not entry[2].is_file()]
        if any(pending.values()):
            try:
                revision = github("/git/ref/heads/" + BRANCH)["object"]["sha"]
                if not re.fullmatch("[0-9a-f]{40}", revision):
                    raise ValueError("Invalid public branch revision")
                for group, items in pending.items():
                    observation = (revision, tuple(run for run, _, _ in items))
                    if items and observation != last.get(group):
                        confirm_group(group, items, revision)
                        last[group] = observation
            except (HTTPError, URLError, TimeoutError) as error:
                print("Public Git lookup deferred", type(error).__name__, getattr(error, "code", None), flush=True)
                if isinstance(error, HTTPError) and error.code in (403, 429):
                    time.sleep(240)
        time.sleep(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--monitor", action="store_true", required=True)
    parser.parse_args()
    os.umask(0o077)
    storage.authorize()
    monitor()
