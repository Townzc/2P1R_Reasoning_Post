"""Manually invoked review, launch, collection and publication for a single independent pair."""

from __future__ import annotations

import fcntl
import io
import json
import os
import re
import shlex
import subprocess as sp
import sys
import tarfile
from pathlib import Path

from operations.p012 import a11_addendum9_publish as pub
from operations.p012 import a11_addendum13_common as audit

from . import analysis, inputs, quality
from . import core as c
from . import gate as g

SOURCE = [
    g.CODE / (k + ".py")
    for k in (
        "adapter",
        "analysis",
        "checks",
        "core",
        "dispatch",
        "gate",
        "inputs",
        "phase",
        "quality",
        "rehearsal",
        "worker",
    )
]
TEST = Path("tests/test_p012_a11_gsm4b_local.py")
ARTIFACTS = [
    "BASE.json",
    "eval.txt",
    "train.txt",
    "INPUTS.json",
    "PLAN.json",
    "CPU_TESTS.json",
    "MERGE_PROBE.json",
    "REHEARSAL.json",
    "README.md",
]
HERE = pub.HERE / "gsm4b_local"
ROOT = g.STAGE / c.FAMILY
FILES = ["START.json", "DONE.json"] + [
    a + "/" + f
    for a in c.ORDER
    for f in (
        "train.json",
        "MERGE.json",
        "eval.json",
        "train.jsonl",
        "answers.jsonl",
        "train_timing.json",
        "eval_timing.json",
    )
]


def plan():
    from . import phase

    decoding = phase.engine_kwargs(Path("MERGED"))
    return {
        "family": c.FAMILY,
        "standalone": True,
        "addendum18_result": False,
        "pooled": False,
        "training_set": 20261204,
        "model": c.MODEL,
        "revision": c.REVISION,
        "seed": c.SEED,
        "order": g.PHASES,
        "steps": c.STEPS,
        "learning_rates": c.RATES,
        "source_of_rates": "first Tinker draw, no local selection",
        "export": {
            "method": "stochastic_bf16",
            "seed": quality.SEED,
            "projection_groups": [*quality.GROUPS, "overall"],
            "bounds_inclusive": [0.98, 1.02],
            "training_rows": 512,
            "supervised": 80401,
            "max_abs_nll_change": 0.01,
        },
        "predictions": analysis.predictions(),
        "review_source": "64189e1cfe367b94d28c682f44c750280ae88810",
        "effective_batch": 8,
        "microbatch": 4,
        "gradient_accumulation": 2,
        "rank": 32,
        "alpha": 32,
        "dropout": 0,
        "optimizer": {"name": "AdamW", "betas": [0.9, 0.999], "eps": 1e-8, "weight_decay": 0, "clip": 1.0},
        "schedule": "cosine step zero through steps minus one",
        "trainable": c.ADAPTER,
        "sample_first": phase.sample_kwargs(0),
        "seed_rule": "17 + zero-based question number",
        "engine": decoding,
        "environment": g.ENV,
        "interval": {
            "statistic": "100 * mean(L - R)",
            "paired_questions": 1319,
            "repetitions": 10000,
            "rng": "PCG64",
            "seed": 20261217,
            "quantile": "linear",
        },
        "prerequisites": ["C1", "note1", "B", "S1", g.VERDICT],
        "cap_seconds": c.CAP_SECONDS,
        "planned_seconds": c.PLAN_SECONDS,
        "latest_start_exclusive": c.LAST_START,
        "tinker_cost_usd": "0",
        "automatic_retries": 0,
    }


def bindings():
    fixed = {k: (g.PACKET / k).read_bytes() for k in ARTIFACTS}
    c.need(
        c.sha(fixed["BASE.json"]) == g.ASSETS and fixed["PLAN.json"] == c.enc(plan()),
        "Model or plan mismatch",
    )
    c.need(json.loads(fixed["INPUTS.json"])["inputs_sha256"] == c.BOUND, "Unregistered tokens")
    deps = SOURCE + [
        TEST,
        Path("operations/p012/a11_addendum13_common.py"),
        Path("operations/p012/a11_addendum9_publish.py"),
        Path("reports/p012_20261111/amendment11_addendum18_review_v1/BINDINGS.json"),
    ]
    return audit.freeze(
        fixed,
        deps,
        original_tinker_request=c.ORIGINAL,
        prior_blocks=g.PRIOR,
        review=g.VERDICT,
        independent=True,
    )


def verify(release):
    from operations.p012 import a11_addendum18 as parent

    parent.verify(c.ORIGINAL)
    files = bindings()
    audit.verify_files(g.PACKET, files)
    c.need(set(g.CODE.glob("*.py")) == set(SOURCE), "Unexpected program")
    audit.anchored(release, [*SOURCE, TEST, *(g.PACKET / k for k in files)])
    for p in json.loads(files["BINDINGS.json"])["dependencies"]:
        audit.anchored(release, [p])
    c.need(
        audit.git("log", "-1", "--format=%H", audit.ORIGIN, "--", g.CODE, g.PACKET, TEST).decode().strip()
        == release,
        "Use the current complete registration",
    )
    probe = json.loads(files["MERGE_PROBE.json"])
    c.need(
        len(probe["rows"]) == 24 and all(0.98 <= row["kept_by_packet"] <= 1.02 for row in probe["rows"]),
        "Rounding probe",
    )
    test = json.loads(files["CPU_TESTS.json"])
    offline = json.loads(files["REHEARSAL.json"])
    c.need(
        test["passed"] is True
        and test["unit_tests"] > 0
        and test["skipped"] == test["failed"] == 0
        and test["real"]["zero_export_tensors"] == 739
        and test["real"]["untied_zero_forward_exact"]
        and test["rounding"]["reproducible"]
        and test["real"]["finite_forward"]
        and test["tiny"]["gradients"]
        and test["inference"]["stop_id"] == c.EOS,
        "Unverified CPU checks",
    )
    c.need(
        offline["network_calls"] == offline["paid_calls"] == offline["accelerator_processes"] == 0
        and offline["replayed_twice"]
        and offline["public_replay"]
        and offline["private_replay"]
        and offline["answers"] == 2638
        and offline["updates"] == 1152
        and offline["inputs_sha256"] == c.BOUND
        and offline["costed_failure_scenarios"] == 4
        and offline["duplicate_refusals"] == 4,
        "Missing offline evidence",
    )
    return {p.name: c.digest(p) for p in SOURCE}


def verdict(release, saved=None):
    if saved is None:
        audit.refresh()
        tip = audit.full(
            audit.git("log", "-1", "--format=%H", audit.AUDIT, "--", "audit/claude/*/" + g.VERDICT)
            .decode()
            .strip()
        )
        files = (
            audit.git("diff-tree", "--root", "--no-commit-id", "--no-renames", "--name-only", "-r", tip)
            .decode()
            .splitlines()
        )
        choices = [k for k in files if k.endswith("/" + g.VERDICT)]
        c.need(len(choices) == 1, "No unambiguous review")
        path = choices[0]
        c.need(
            audit.git("cat-file", "blob", tip + ":" + path)
            == audit.git("cat-file", "blob", audit.AUDIT + ":" + path),
            "Withdrawn review",
        )
    else:
        tip, path = saved["revision"], saved["path"]
    c.need(
        bool(re.fullmatch(r"audit/claude/[0-9a-z]+/" + re.escape(g.VERDICT), path)), "Unexpected review file"
    )
    proof = audit.source(tip, path)
    proof["raw"] = audit.git("cat-file", "blob", tip + ":" + path).decode()
    c.need(saved is None or proof == saved, "Review proof drift")
    g.accept(json.loads(proof["raw"]), release)
    return proof


def ticket(release, saved=None):
    code = verify(release)
    result = {
        "family": c.FAMILY,
        "target": release,
        "approval": verdict(release, saved),
        "environment": g.ENV,
        "input_sha256": c.BOUND,
        "code_sha256": code,
    }
    g.approval(result)
    g.sources(result)
    return result


def prepare(release):
    item = ticket(release)
    x, _ = inputs.render()
    c.need(c.enc(inputs.manifest(x)) == (g.PACKET / "INPUTS.json").read_bytes(), "Renderer drift")
    pub.store(HERE / "ticket.json", c.enc(item))
    return item


def launch(release):
    # A missing receipt, an ambiguous connection or a stale answer cannot silently start a second pair.
    local = pub.HERE / "a14"
    c.need(
        (local / "B_DONE.json").is_file() and (local / "S1_DONE.json").is_file(),
        "Wait for local closure of B and S1",
    )
    item = ticket(release)
    c.need(c.read(HERE / "ticket.json") == item, "New review or ticket")
    files = {str(p): p.read_bytes() for p in SOURCE}
    files["ticket.json"] = c.enc(item)
    for name in ("B", "S1"):
        prior = c.read(local / (name + "_DONE.json"))
        c.need(prior["status"] == "done" and prior["ticket"]["block"] == name, "Prior release incomplete")
    payload = io.BytesIO()
    with tarfile.open(mode="w:gz", fileobj=payload) as tar:
        for name, raw in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            info.mode = 0o600
            tar.addfile(info, io.BytesIO(raw))
    env = f"PYTHONPATH={g.STAGE}/release:{g.A9}/a14/code P012_CODE_COMMIT={g.PRIOR}"
    command = f"""set -eu
umask 077
cd {g.STAGE}
test ! -e {c.FAMILY}
test ! -e ticket.json
test ! -e launch.pid
mkdir release
tar -xzf - -C release
ln release/ticket.json ticket.json
cd {g.A9}/a14/code
unset TINKER_API_KEY
nohup env {env} /root/p012-a11-envs/train/bin/python -Bu -m operations.p012.a11_gsm4b_local.worker < /dev/null >{g.STAGE}/launch.log 2>&1 &
echo $! >{g.STAGE}/launch.pid
cat {g.STAGE}/launch.pid"""
    pid = (
        sp.check_output([*shlex.split(os.environ["C1_SSH"]), command], input=payload.getvalue(), timeout=60)
        .decode()
        .strip()
    )
    c.need(pid.isdigit(), "Inspect admission and launcher log")
    return {"launcher_pid": int(pid), "check": "Verify START.json and the first train step separately"}


def collect():
    c.need(c.read(HERE / "ticket.json")["family"] == c.FAMILY, "Unknown ticket")
    for name in FILES:
        raw = pub.remote("cat " + shlex.quote(str(ROOT / name)))
        c.need(0 < len(raw) <= 128 * 2**20, "Unexpected archive size")
        pub.store(HERE / "private" / name, raw)
    return {"files": len(FILES), "accounting": c.read(HERE / "private/DONE.json")["accounting"]}


def result(release):
    saved = c.read(HERE / "ticket.json")
    item = ticket(release, saved["approval"])
    c.need(item == saved, "Launch ticket changed")
    from unittest.mock import patch

    with patch("socket.socket.connect", inputs.blocked):
        x, data = inputs.render()
        root = HERE / "private"
        output = analysis.replay(root, item, x, data)
        c.need(output == analysis.replay(root, item, x, data), "Private replay inconsistent")
    execution = json.loads(output["EXECUTION.json"])
    s1 = c.read(pub.HERE / "a14/S1_DONE.json")["ledger"]
    c.need(
        c.sha(c.enc({k: v for k, v in s1.items() if k != "uptime"})) == execution["prior"]["ledger_sha256"],
        "Prior costs do not match earlier closure",
    )
    output["README.md"] = analysis.readme(json.loads(output["ANALYSIS.json"]), execution["accounting"])
    c.need(all(not pub.ev.SENSITIVE.search(raw) for raw in output.values()), "Private information")
    files = [pub.store(g.RESULTS / name, raw) for name, raw in output.items()]
    analysis.public_replay(g.RESULTS)
    return files


def publish(files):
    c.need(
        files
        and all(g.RESULTS in p.parents and p.resolve().is_relative_to(g.RESULTS.resolve()) for p in files),
        "Incorrect publication root",
    )
    with (pub.HERE / "release.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        c.need(not pub.git("diff", "--cached", "--name-only"), "Index busy")
        old = pub.BASE
        try:
            pub.BASE = g.RESULTS
            return pub.release(files, "Report the independent A800 GSM8K pair pending review")
        finally:
            pub.BASE = old


def main():
    os.umask(0o077)
    c.need("TINKER_API_KEY" not in os.environ and __debug__, "Use the offline environment")
    action, release = sys.argv[1:]
    audit.full(release)
    if action == "check":
        print("Registration verified", release, len(verify(release)))
    elif action == "prepare":
        print("Independent approval verified", prepare(release)["approval"]["revision"])
    elif action == "launch":
        print(launch(release))
    elif action == "collect":
        c.need(c.read(HERE / "ticket.json")["target"] == release, "Unexpected release")
        print(collect())
    elif action in ("verify-results", "publish"):
        files = result(release)
        print("Replayed", len(files))
        if action == "publish":
            print(publish(files))
    else:
        raise ValueError("Unknown action")


if __name__ == "__main__":
    main()
