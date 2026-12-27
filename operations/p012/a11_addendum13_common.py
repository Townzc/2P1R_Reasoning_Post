"""Publication, review and paired question checks for the authorized follow-ups."""

from __future__ import annotations

import json
import re
import subprocess
from hashlib import sha256
from pathlib import Path

from operations.p012 import a11_addendum9_analysis as c1
from operations.p012.a11_addendum11_pilot_data import check, encode

ORIGIN = "origin/codex/icml-acl-2027"
AUDIT = "origin/claude/audit"
ROOT = Path("reports/p012_20261111")
SEEDS = (17, 29)


def git(*args):
    return subprocess.check_output(["git", *map(str, args)], stdin=subprocess.DEVNULL)


def full(rev):
    check(isinstance(rev, str) and re.fullmatch("[0-9a-f]{40}", rev), "Expected a full revision")
    return rev


def digest(raw):
    return sha256(raw).hexdigest()


def read(path):
    check(path.is_file() and not path.is_symlink(), "Absent or linked record")
    return json.loads(path.read_bytes())


def anchored(revision, paths, branch=ORIGIN):
    git("merge-base", "--is-ancestor", full(revision), branch)
    for path in paths:
        path = Path(path)
        check(
            path.is_file()
            and not path.is_symlink()
            and not path.is_absolute()
            and ".." not in path.parts,
            "Invalid published path",
        )
        check(
            git("cat-file", "blob", revision + ":" + str(path)) == path.read_bytes(),
            f"Files differ at {path}",
        )
    return revision


def published(path, companions=()):
    revision = git("log", "-1", "--format=%H", ORIGIN, "--", path).decode().strip()
    return anchored(revision, [path, *companions])


def source(rev, path):
    git("merge-base", "--is-ancestor", full(rev), AUDIT)
    raw = git("cat-file", "blob", rev + ":" + path)
    return dict(revision=rev, path=path, sha256=digest(raw))


def refresh():
    git("fetch", "-q", "origin", "refs/heads/claude/audit:refs/remotes/origin/claude/audit")
    check(
        git("ls-remote", "origin", "refs/heads/claude/audit").split()[0]
        == git("rev-parse", AUDIT).strip(),
        "Audit ref changed during refresh",
    )


def check_verdict(obj, target):
    check(
        obj.get("verdict") == "accepted" and obj.get("target_commit") == full(target),
        "No acceptance of this exact submission",
    )
    check(
        not obj.get("conditions") and not obj.get("blocking") and not obj.get("blockers"),
        "Review has conditions to resolve",
    )


def approval(n, release, *, record=None):
    check(n in (13, 14, 15), "Unknown packet")
    file = f"VERDICT_ADDENDUM{n}.json"
    if record is None:
        rev = git("log", "-1", "--format=%H", AUDIT, "--", "audit/claude/*/" + file).decode().strip()
        full(rev)
        changed = (
            git("diff-tree", "--root", "--no-commit-id", "--no-renames", "--name-only", "-r", rev)
            .decode()
            .splitlines()
        )
        found = [p for p in changed if re.fullmatch(r"audit/claude/[0-9a-z]+/" + re.escape(file), p)]
        check(len(found) == 1, "Missing or ambiguous latest review")
        path = found[0]
        check(
            git("cat-file", "blob", AUDIT + ":" + path) == git("cat-file", "blob", rev + ":" + path),
            "Withdrawn review",
        )
    else:
        rev, path = record["revision"], record["path"]
        check(re.fullmatch(r"audit/claude/[0-9a-z]+/" + re.escape(file), path), "Wrong review filename")
    proof = source(rev, path)
    check_verdict(json.loads(git("cat-file", "blob", rev + ":" + path)), release)
    if record is not None:
        check(proof == record, "Review binding changed")
    return proof


def verify_files(folder, expected):
    for k, v in expected.items():
        p = folder / k
        check(p.is_file() and not p.is_symlink() and p.read_bytes() == v, "Changed file " + str(p))


def freeze(files, dependencies, **meta):
    check(
        "BINDINGS.json" not in files and set(files) == set(map(lambda x: Path(x).name, files)),
        "Unsafe packet member",
    )
    return {
        **files,
        "BINDINGS.json": encode(
            dict(
                **meta,
                files={k: digest(v) for k, v in files.items()},
                dependencies={str(k): digest(Path(k).read_bytes()) for k in dependencies},
            )
        ),
    }


def paired(left, right):
    """Align by test ID, pool seeds per question, then draw question indices with replacement."""
    import numpy as np

    check(
        set(left) == set(right) and 1 <= len(left) <= 2 and set(left) <= set(SEEDS),
        "Unexpected seed panel",
    )
    seeds = sorted(left)
    order = list(left[seeds[0]])
    n = len(order)
    check(n > 0, "Empty test")
    diffs = {}
    for seed in seeds:
        a, b = left[seed], right[seed]
        check(
            list(a) == list(b) == order
            and all(type(x) in (int, bool) and x in (0, 1) for x in [*a.values(), *b.values()]),
            "Unpaired question or invalid outcome",
        )
        diffs[seed] = np.array([int(a[q]) - int(b[q]) for q in order], dtype=np.int32)
    total = sum(diffs.values())
    multiplier = len(seeds)
    rng = np.random.Generator(np.random.PCG64(20261217))
    boots = np.empty(10000)
    for i in range(0, len(boots), 128):
        out = boots[i : i + 128]
        ix = rng.integers(0, n, (len(out), n))
        out[:] = total[ix].sum(axis=1) * 100 / (n * multiplier)
    lo, hi = map(float, np.quantile(boots, [0.025, 0.975], method="linear"))
    num = int(total.sum())
    per = {str(k): 100 * int(v.sum()) / n for k, v in diffs.items()}
    z = dict(
        questions=n,
        seeds=seeds,
        by_seed_pp=per,
        net_correct=num,
        observations=multiplier * n,
        delta_pp=100 * num / (n * multiplier),
        lower95_pp=lo,
        upper95_pp=hi,
        ci_excludes_zero=lo > 0 or hi < 0,
        abs_delta_at_least_3pp=100 * abs(num) >= 3 * n * multiplier,
        draws_sha256=digest(boots.astype("<f8").tobytes()),
    )
    z["classification"] = c1.classify(z, list(per.values())) if multiplier == 2 else None
    return z
