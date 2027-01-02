"""Independent, one-use CPU admission after C1, Note 1, B and S1. All amounts are seconds."""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import core as c

CODE = Path("operations/p012/a11_gsm4b_local")
REPORT = Path("reports/p012_20261111")
PACKET = REPORT / "amendment11_gsm4b_local_review_v2"
RESULTS = REPORT / "amendment11_gsm4b_local_results_v1"
VERDICT = "VERDICT_GSM4B_LOCAL.json"
PRIOR = "1d88f8bdb55befbe7ea1bca20ed4ca5b2c0e92ef"
BINDINGS = "90ceef70469535b2cad3afc6093dcf3151b07d64db87247b1878c5f1eb8c519d"
STAGE = Path("/p012/stage/a18local_20270102")
A9 = Path("/p012/a9")
LOCK = A9 / "gpu0.lock"
BASE = Path("/dev/shm/p012_20270102_qwen4b")
SCRATCH = Path("/dev/shm/p012_gsm4b_merged")
ASSETS = "847c96a33afc6b70ff14115cf01c4635a3cdc7773c67588f4a3e297b950bd1e0"
ENV = {
    "train": {
        "torch": "2.8.0",
        "transformers": "5.4.0",
        "safetensors": "0.8.0",
        "triton": "3.4.0",
        "flash-linear-attention": "0.4.2",
        "fla-core": "0.4.2",
        "huggingface-hub": "1.7.2",
        "tokenizers": "0.22.1",
        "einops": "0.8.2",
        "numpy": "2.2.6",
    },
    "eval": {
        "torch": "2.10.0",
        "transformers": "4.57.6",
        "safetensors": "0.7.0",
        "triton": "3.6.0",
        "vllm": "0.18.1",
        "huggingface-hub": "0.36.2",
        "tokenizers": "0.22.2",
        "numpy": "2.2.6",
    },
}
PHASES = [(arm, phase) for arm in c.ORDER for phase in ("train", "eval")]


def now():
    return dt.datetime.now(dt.UTC).isoformat()


def accept(obj, target):
    c.need(
        isinstance(target, str)
        and re.fullmatch("[a-f0-9]{40}", target)
        and obj.get("verdict") == "accepted"
        and obj.get("target_commit") == target
        and obj.get("packet", PACKET.name) == PACKET.name,
        "Unapproved release",
    )
    for key in (
        "conditions",
        "blocking",
        "blockers",
        "blocking_issues",
        "required_changes",
        "must_fix",
        "requires_owner_approval",
        "hold",
        "test_only",
        "conditional",
        "preconditions",
    ):
        c.need(not obj.get(key), "Outstanding review conditions")


def approval(ticket):
    c.need(
        ticket["family"] == c.FAMILY and ticket["environment"] == ENV and ticket["input_sha256"] == c.BOUND,
        "Wrong experiment",
    )
    audit = ticket["approval"]
    c.need(
        re.fullmatch("[0-9a-f]{40}", audit["revision"])
        and re.fullmatch("audit/claude/[0-9a-z]+/" + re.escape(VERDICT), audit["path"])
        and c.sha(audit["raw"].encode()) == audit["sha256"],
        "Wrong review provenance",
    )
    accept(json.loads(audit["raw"]), ticket["target"])


def sources(ticket):
    here = Path(__file__).resolve().parent
    c.need(
        {p.name: c.digest(p) for p in here.glob("*.py")} == ticket["code_sha256"],
        "Source drift in local backend",
    )


def seconds(value):
    c.need(isinstance(value, str), "Expected decimal string")
    try:
        v = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Bad timing") from exc
    c.need(v.is_finite() and v >= 0, "Bad timing")
    return v


def decision(ledger, at):
    t = dt.datetime.fromisoformat(at)
    c.need(t.utcoffset() is not None and t < dt.datetime.fromisoformat(c.LAST_START), "Window closed")
    summary = ledger["by_block"]
    c.need(
        ledger["cap_hours"] == 62
        and set(summary) == {"C1", "note1", "B", "S1", "S2"}
        and summary["S2"]["timings"] == 0
        and seconds(summary["S2"]["seconds"]) == 0
        and all(
            summary[s]["timings"] >= n and seconds(summary[s]["seconds"]) > 0
            for s, n in (("C1", 1), ("note1", 1), ("B", 72), ("S1", 24))
        ),
        "Prior blocks incomplete or unexpected",
    )
    used = seconds(ledger["used_seconds"])
    c.need(used == sum(seconds(row["seconds"]) for row in summary.values()), "Ledger does not sum")
    projected = used + c.PLAN_SECONDS
    c.need(projected <= c.CAP_SECONDS, "Not enough time for both arms")
    return {
        "admitted_utc": at,
        "prior_seconds": str(used),
        "planned_seconds": c.PLAN_SECONDS,
        "projected_seconds": str(projected),
        "limit_seconds": c.CAP_SECONDS,
        "admit": True,
    }


def verify_start(proof):
    approval(proof["ticket"])
    c.need(
        proof["base"] == str(BASE)
        and proof["scratch"] == str(SCRATCH)
        and proof["decision"] == decision(proof["prior"], proof["decision"]["admitted_utc"]),
        "Broken admission record",
    )


def prior():
    """Re-read the previously approved ledger from the existing deployment under its lock."""
    from operations.p012 import a11_addendum14_budget as budget
    from operations.p012 import a11_addendum14_dispatch as d

    c.need(
        Path.cwd().resolve() == (A9 / "a14" / "code").resolve()
        and d.b.check_host(PRIOR)["bindings_sha256"] == BINDINGS,
        "Wrong A14 deployment",
    )
    d.d.finished()
    d.prior("S1")  # B has 30 endpoints, zero failures and zero outstanding receipts.
    c.need(
        not d.d.state_file("S2", "START").exists()
        and not any(d.state_file(s, "FAILED").exists() for s in ("B", "S1")),
        "Stopped job",
    )
    done = c.read(d.state_file("S1", "DONE"))
    timer = done["ledger"]["uptime"]
    raw = budget.ledger(strict=True)
    c.need(
        len(done["result"]["rows"]) == 12
        and not timer["deferred"]
        and dict(raw, uptime=timer) == done["ledger"],
        "New costs or unfinished S1",
    )
    return {
        "cap_hours": raw["cap_hours"],
        "by_block": raw["by_block"],
        "used_seconds": raw["used_seconds"],
        "ledger_sha256": c.sha(c.enc(raw)),
        "s1_utc": timer["observed_utc"],
    }


def confirm_assets(folder, manifest):
    c.need(c.digest(manifest) == ASSETS, "Asset list changed")
    files = c.read(manifest)
    c.need(
        not folder.is_symlink() and {p.name for p in folder.iterdir()} == set(files),
        "Different model directory",
    )
    for name, entry in files.items():
        p = folder / name
        c.need(p.stat().st_size == entry["bytes"] and c.digest(p) == entry["sha256"], "Model changed")
    return len(files)


def idle():
    from operations.p012 import a11_addendum9_gate as existing

    existing.admit(0)
    c.need(not (A9 / "REVIEW_HOLD").exists(), "Waiting for independent review")

    def smi(query):
        return subprocess.check_output(["nvidia-smi", query, "--format=csv,noheader"], text=True).strip()

    c.need(
        smi("--query-gpu=name") == "NVIDIA A800-SXM4-80GB" and not smi("--query-compute-apps=pid"),
        "Expected one idle A800-SXM4-80GB",
    )


def admit(ticket):
    approval(ticket)
    sources(ticket)
    c.need(not (STAGE / c.FAMILY).exists() and not SCRATCH.exists(), "Already attempted")
    prior_ledger = prior()
    idle()
    c.need(
        shutil.disk_usage(STAGE).free >= 8 * 2**30 and shutil.disk_usage(BASE).free >= 26 * 2**30,
        "Insufficient workspace",
    )
    confirm_assets(BASE, STAGE / "assets.json")
    c.verify_input(c.read(STAGE / "private" / "local4_private.json"), c.BOUND)
    idle()
    return {
        "ticket": ticket,
        "base": str(BASE),
        "scratch": str(SCRATCH),
        "prior": prior_ledger,
        "decision": decision(prior_ledger, now()),
    }
