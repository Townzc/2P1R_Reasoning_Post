"""A single MATH validation item can have a combinatorics heading.

The same read-only decision is used at C1 packaging, release and retirement.
Held rows, checkpoints, labels and validation decisions are never edited.
"""
from __future__ import annotations

from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shlex
import sys
from zipfile import ZipFile

from operations.p012 import a11_addendum9_evidence as ev

REVIEW = "8fcb88d99dda8eaf47487b313ba0c974b9836323"
SCANNER = "6f95a3e058dd59210a5f921db40c0e78328fe1ab09d1d5a0f1a2f7d35aa54156"
UID = "math/df9d11570aed022fd2baba1755edd9fd1710a5c09506763079760f76be341893"
MEMBER = "validation/generation/raw.jsonl"
MODULE = "operations.p012.a11_addendum9_heading_policy"
INDEX = 130
ORIGINAL = ev.SENSITIVE
WORD = re.compile(r"(?<![a-z0-9_])password *:", re.IGNORECASE | re.ASCII)
C1 = re.compile(r"(?:base_(?:llama|qwen)_instruct_math|a11_c1_det_(?:llama|qwen)_instruct_math_"
                r"2026120[345]_(?:k8|r|l|p)_lr(?:1em05|[13]em0[67])_s17_v[12](?:_step(?:128|256|512))?)(?:_retry)?")
S2 = re.compile(r"a11_a10_s2_llama_instruct_math_2026120[345]_main_(?:p32_e(?:2|16)|p256_e2)_"
                r"lr(?:1em05|[13]em06)_s17_v1")
REJECT = "Unresolved privacy finding in evidence"


def _unique(pairs):
    result = dict(pairs)
    ev.require(len(result) == len(pairs), REJECT)
    return result


def _mixed(window):
    """Use a conservative non-whitespace token including punctuation and Unicode."""
    for token in window.split():
        if len(token) >= 12 and any(c.isalpha() for c in token) and any(c.isnumeric() for c in token):
            return True
    return False


def inspect(name, files):
    """Return no entry for clean files. Raise on every unmatched scanner finding."""
    hits = []
    for member, data in files.items():
        if member != MEMBER:
            ev.require(ORIGINAL.search(data) is None, REJECT)
        else:
            hits = list(ORIGINAL.finditer(data))
    if not hits:
        return None
    ev.require((C1.fullmatch(name) or S2.fullmatch(name)) and ev.sha(Path(ev.__file__).read_bytes()) == SCANNER, REJECT)
    raw = files[MEMBER]
    lines = raw.splitlines(keepends=True)
    ev.require(len(lines) == 500 and raw.count(b"\n") == 500 and raw.endswith(b"\n"), REJECT)
    line = lines[INDEX]
    row = json.loads(line, object_pairs_hook=_unique)
    ev.require(isinstance(row, dict) and row.get("id") == UID and type(row.get("draw")) is int
               and row["draw"] == 0 and type(row.get("text")) is str and line == ev.encode(row), REJECT)
    text = row["text"]
    # Map each decoded match back to its absolute byte span inside the top-level text value.
    before = {k: v for k, v in row.items() if k < "text"}
    prefix = (ev.encode(before)[:-2] + b"," if before else b"{") + b'"text":"'
    ev.require(line.startswith(prefix + ev.encode(text)[1:-2] + b'"'), REJECT)
    start = sum(map(len, lines[:INDEX])) + len(prefix)
    matches = list(WORD.finditer(text))
    ev.require(len(matches) == len(hits), REJECT)
    contexts = []
    for i, (match, hit) in enumerate(zip(matches, hits, strict=True)):
        offset = start + len(ev.encode(text[:match.start()])[1:-2])
        ev.require(hit.start() == offset and hit.group() == match.group().encode(), REJECT)
        # Also check the entire token when the 60th character splits a word.
        end = min(len(text), match.end()+60)
        while end < len(text) and not text[end].isspace() and not text[end-1].isspace():
            end += 1
        ev.require(not _mixed(text[match.end():end]), REJECT)
        left = max(match.start()-32, matches[i-1].end() if i else 0)
        right = min(match.end()+60,matches[i+1].start() if i+1 < len(matches) else len(text))
        contexts.append(dict(span=[match.start(),match.end()], word=match.group()[:8],
                             spaces=len(match.group())-9, before=text[left:match.start()],
                             after=text[match.end():right]))
    record = dict(name=name, member=MEMBER, index=INDEX, uid=UID, draw=0,
                  stream_sha256=ev.sha(raw), row_sha256=ev.sha(line[:-1]),
                  text_sha256=ev.sha(text.encode()), contexts=contexts,
                  scanner_sha256=SCANNER, policy_sha256=ev.sha(Path(__file__).read_bytes()), review=REVIEW)
    ev.require(ORIGINAL.search(ev.encode(record)) is None, REJECT)
    return record


def verify_archive(data, signal):
    ev.check_zip(data, signal)
    with ZipFile(BytesIO(data)) as z:
        files = {k:z.read(k) for k in z.namelist()}
    return inspect(signal["name"], files), files[MEMBER]


class _VerifiedBytes:
    """Scoped to the exact validation bytes already checked by inspect()."""
    def __init__(self, raw):
        self.raw = raw
        self.count = 0

    def search(self, data):
        hit = ORIGINAL.search(data)
        if hit and data == self.raw:
            self.count += 1
            return None
        return hit


@contextmanager
def _binding(obj, key, change):
    old = getattr(obj,key)
    setattr(obj,key,change)
    try:
        yield
    finally:
        setattr(obj,key,old)


@contextmanager
def _decision(raw, record):
    ev.require(ev.SENSITIVE is ORIGINAL and record is not None and ev.sha(raw) == record["stream_sha256"]
               and ev.sha(Path(ev.__file__).read_bytes()) == SCANNER, REJECT)
    checked = _VerifiedBytes(raw)
    with _binding(ev, "SENSITIVE", checked):
        yield checked


def _frame(exc, fn):
    tb = exc.__traceback__
    while tb:
        if tb.tb_frame.f_code is fn.__code__:
            return tb.tb_frame.f_locals
        tb = tb.tb_next
    return None


def _checked_members(root, name, run, original):
    """Use the original final projection, including its input and score-chain checks."""
    try:
        return original(root,name,run)
    except ValueError as exc:
        if str(exc) != "Potential private material in numeric evidence" or not C1.fullmatch(name):
            raise
        state = _frame(exc,original)
        if state is None or state["name"] != name:
            raise
        files = state["files"]
        try:
            record = inspect(name,files)
        except (ValueError,TypeError,KeyError,UnicodeError):
            record = None
        if record is None:
            raise
    with _decision(files[MEMBER],record) as checked:
        again,signal = original(root,name,run)
    ev.require(checked.count == 1 and again == files and signal["name"] == name, REJECT)
    folder = ev.directory(root,"heading_records",create=True)
    ev.publish(folder/(name+".json"),ev.encode(record))
    return again,signal


@contextmanager
def packager():
    """Call in the existing single-threaded GPU controller and its Note 1 standby."""
    original = ev.members
    def guarded(root,name,run):
        return _checked_members(root,name,run,original)
    # The fallback identifies the original members frame, so bind only within package().
    original_package = ev.package
    def package(root,out,run):
        with _binding(ev,"members",guarded):
            return original_package(root,out,run)
    with _binding(ev,"package",package):
        yield


def retire(root, name, commit, zip_sha, row_sha):
    ev.require(bool(C1.fullmatch(name)), REJECT)
    signal = json.loads(ev.blob(ev.directory(root,"completed")/(name+".json")))
    ev.require(signal["name"] == name and signal["zip_sha256"] == zip_sha
               and signal["row_sha256"] == row_sha, REJECT)
    record, raw = verify_archive(ev.blob(ev.directory(root,"archive")/(name+".zip")),signal)
    ev.require(record is not None and ev.blob(ev.directory(root,"heading_records")/(name+".json"))
               == ev.encode(record), REJECT)
    # This is the normal host-side commit, Note 1 and weight identity gate.
    with _decision(raw,record):
        return ev.retire(root,name,commit,zip_sha,row_sha)


@contextmanager
def publisher(pub):
    """Retry only an original publisher refusal with a byte-identical host attestation."""
    original,remote,release = pub.publish_endpoint,pub.remote,pub.release

    def publish(name):
        try:
            return original(name)
        except ValueError as exc:
            if str(exc) != "Privacy filter rejected publication" or not C1.fullmatch(name):
                raise
            state = _frame(exc,original)
            if state is None or state["name"] != name:
                raise
            data,signal = state["data"],state["signal"]
        record,raw = verify_archive(data,signal)
        ev.require(record is not None and record["name"] == name
                   and remote("cat heading_records/"+name+".json") == ev.encode(record), REJECT)
        archive = pub.BASE/"evidence"/(name+".zip")
        proof = pub.BASE/"verification"/"heading_records"/(name+".json")
        def attach(files,subject):
            if archive in files:
                ev.require(ev.blob(archive) == data, REJECT)
                files = [*files,pub.store(proof,ev.encode(record))]
            elif proof not in files:
                ev.require(ev.blob(proof) == ev.encode(record), REJECT)
            return release(files,subject)
        def route(cmd):
            if cmd == "cat archive/"+name+".zip":
                return data
            target = "cd code && /root/p012-a11-envs/train/bin/python -B -m operations.p012.a11_addendum9_evidence retire "
            if cmd.startswith(target):
                args = shlex.split(cmd[len(target):])
                ev.require(len(args)==4 and args[0]==name and args[2:]==[signal["zip_sha256"],signal["row_sha256"]], REJECT)
                return remote("cd code && /root/p012-a11-envs/train/bin/python -B -m "+MODULE+
                              " retire "+shlex.join(args))
            return remote(cmd)
        with _decision(raw,record) as checked, _binding(pub,"release",attach), _binding(pub,"remote",route):
            result = original(name)
        ev.require(checked.count == 1 and ev.blob(proof) == ev.encode(record), REJECT)
        return result

    with _binding(pub,"publish_endpoint",publish):
        yield


if __name__ == "__main__":
    os.umask(0o077)
    ev.require(len(sys.argv)==6 and sys.argv[1]=="retire","Expected a published C1 retirement proof")
    print(json.dumps(retire(ev.train.ROOT,*sys.argv[2:])))
