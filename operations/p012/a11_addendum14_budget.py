"""A800 boundary checks and instance time for C1 + Note 1, GSM8K B and S1."""

from __future__ import annotations

import json
from decimal import Decimal as D

from operations.p012 import a11_addendum10_budget as old
from operations.p012 import a11_addendum10_uptime as clock
from operations.p012 import a11_addendum14 as b
from operations.p012.a11_addendum14 import encode, require, sha, tr

ORDER = ("B", "S1")
COST = {"B": D("2.3") * 3600, "S1": D("1.5") * 3600}
LIMIT = D(62) * 3600


def rules():
    return dict(
        protocol=b.PROTOCOL,
        note=b.NOTE,
        finish_first=["C1", "note1"],
        next_blocks=list(ORDER),
        cancelled=["S2", "D1-prime", "D2"],
        cancelled_fits_S2=27,
        added_fits_B=12,
        retained_fits_S1=12,
        limit_gpu_hours=62,
        prior_plan_gpu_hours=55,
        forecast_gpu_hours={k: float(v / 3600) for k, v in COST.items()},
        drop_order=["S1", "B"],
        count_failed_attempts=True,
        check_at_block_start_only=True,
        c1_reclassification=False,
        independent_s1_review="pending after publication",
        automatic_poweroff=False,
    )


def admission(block, used_seconds, previous=None):
    require(block in ORDER and (previous is None) == (block == "B"), "Unknown or out-of-order block")
    prior = old.seconds(used_seconds)
    cancelled = []
    if previous is not None:
        require(
            previous["admit"]
            and previous["next_block"] == "B"
            and previous == admission("B", previous["used_seconds"])
            and prior > old.seconds(previous["used_seconds"]),
            "Missing GSM8K boundary",
        )
        cancelled = list(previous["cancelled"])
    remaining = [k for k in ORDER[ORDER.index(block) :] if k not in cancelled]

    def projected():
        return prior + sum((COST[k] for k in remaining), D(0))

    before = projected()
    new = []
    for k in reversed(ORDER):
        if projected() <= LIMIT:
            break
        if k in remaining:
            remaining.remove(k)
            cancelled.append(k)
            new.append(k)
    return dict(
        protocol=b.PROTOCOL,
        next_block=block,
        used_seconds=str(prior),
        used_hours=float(prior / 3600),
        limit_hours=62,
        before_hours=float(before / 3600),
        after_hours=float(projected() / 3600),
        cancelled=cancelled,
        newly_cancelled=new,
        remaining=remaining,
        admit=block in remaining,
        in_flight_stop=False,
    )


def fit_timings(root, strict=True):
    jobs = []
    seen = set()
    patterns = {
        "training/*": "training",
        "evaluations/*": "generation",
        "measurements/*": "teacher_forcing",
    }
    for pattern, phase in patterns.items():
        for folder in sorted(root.glob(pattern)):
            require(
                folder.is_dir() and not folder.is_symlink() and folder.name.startswith("a11_a14_"),
                "Unexpected A14 workspace",
            )
            path = folder / "TIMING.json"
            if not path.exists():
                if phase == "training" and folder.name.endswith(("_step128", "_step256", "_step512")):
                    continue
                require(not strict, "Missing B timing")
                continue
            stat = path.stat()
            identity = (stat.st_dev, stat.st_ino)
            require(identity not in seen and stat.st_nlink == 1, "Repeated B timing")
            seen.add(identity)
            raw = b.ev.blob(path)
            value = json.loads(raw, parse_float=D)
            require(
                value["device_index"] == 0
                and type(value["success"]) is bool
                and value["phase"] == phase
                and old.seconds(value["wall_seconds"]) > 0,
                "Invalid A14 timing",
            )
            jobs.append(
                dict(
                    unit="a14/" + folder.relative_to(root).as_posix(),
                    phase=phase,
                    seconds=str(old.seconds(value["wall_seconds"])),
                    success=value["success"],
                    sha256=sha(raw),
                )
            )
    return jobs


def ledger(strict=True):
    result = old.ledger(tr.ROOT, strict=strict)
    require(not result["by_block"]["S2"]["timings"], "S2 is cancelled")
    jobs = fit_timings(b.ROOT, strict)
    parts = result["accelerator_processes"]
    parts["B"] = jobs
    total = D(0)
    by = {}
    for key in ("C1", "note1", "B", "S1", "S2"):
        records = parts.get(key, [])
        cost = sum((old.seconds(s["seconds"]) for s in records), D(0))
        total += cost
        by[key] = dict(
            seconds=str(cost),
            hours=float(cost / 3600),
            timings=len(records),
            failed=sum(not x["success"] for x in records),
            cumulative_hours=float(total / 3600),
        )
    require(total == old.seconds(result["used_seconds"]) + D(by["B"]["seconds"]), "Double counting")
    return dict(
        result,
        revision=b.PROTOCOL,
        by_block=by,
        used_seconds=str(total),
        used_hours=float(total / 3600),
        cancelled_by_protocol=["S2"],
    )


def boundary(block, raw, previous=None):
    summary = raw["by_block"]
    require(
        block in ORDER
        and raw["revision"] == b.PROTOCOL
        and raw["cap_hours"] == 62
        and all(summary[k]["timings"] > 0 for k in ("C1", "note1"))
        and all(summary[k]["timings"] == 0 for k in ("S1", "S2"))
        and sum(D(v["seconds"]) for v in summary.values()) == D(raw["used_seconds"]),
        "Incomplete or overlapping ledger",
    )
    if block == "B":
        require(summary["B"]["timings"] == 0, "B already started")
    else:
        require(
            summary["B"]["timings"] >= 72
            and previous is not None
            and D(previous["used_seconds"]) + D(summary["B"]["seconds"]) == D(raw["used_seconds"]),
            "B did not finish or earlier usage changed",
        )
    return dict(
        block=block,
        ledger_sha256=sha(encode(raw)),
        admission=admission(block, raw["used_seconds"], previous),
    )


def timed(start):
    return dict(ledger(), uptime=clock._interval(tr.ROOT, previous=start.get("observed_utc") or ""))


def report(ledger, block):
    row = ledger["by_block"][block]
    return (
        f"{block} 完成，用时 {row['hours']:.4f} 卡时，累计 {ledger['used_hours']:.4f} 卡时。"
        + clock.summary(ledger["uptime"])
    )
