"""Note 2. One read-only Tinker billing reconciliation, with three public totals only."""

from __future__ import annotations

import json
import sqlite3
import subprocess as sp
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import ROUND_FLOOR, localcontext
from decimal import Decimal as D
from pathlib import Path

from operations.p012 import a11_addendum11_ledger as ledger
from operations.p012 import a11_addendum12_plan as original
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint

START = datetime(2026, 12, 25, 13, tzinfo=timezone.utc)
END = datetime(2027, 1, 4, tzinfo=ledger.PST).astimezone(timezone.utc)
PUBLIC = original.RESULTS / "reconciliation" / "TOTALS.json"
HERE = ledger.ROOT / "a12" / "note2"
PRIVATE = HERE / "confirmed.json"
FIELDS = ("bill_usd", "ledger_usd", "difference_usd")


def money(value):
    amount = D(str(value))
    check(amount.is_finite() and amount >= 0, "Invalid cost or storage rate")
    return amount


def exact(bill, settled):
    with localcontext() as ctx:
        ctx.prec = 60
        a, b = money(bill), money(settled)
        return dict(zip(FIELDS, map(str, (a, b, a - b)), strict=True))


def limit(record):
    """Never round a difference before comparing it to the USD 1 threshold."""
    check(
        set(record) == set(FIELDS) and record == exact(record["bill_usd"], record["ledger_usd"]),
        "Expected exactly three consistent totals",
    )
    with localcontext() as ctx:
        ctx.prec = 60
        diff = D(record["difference_usd"])
        cap = D(288) if diff <= 1 else (D(289) - diff).to_integral_value(rounding=ROUND_FLOOR)
        check(0 <= cap <= 288, "No valid remaining budget")
        return cap


def utc(stamp):
    instant = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    check(instant.utcoffset() is not None, "Expected a timezone")
    return instant.astimezone(timezone.utc)


def cli(*args):
    """Use the CLI next to the isolated Python interpreter. Never print account details."""
    exe = Path(sys.executable).with_name("tinker")
    result = sp.run([str(exe), "-f", "json", "billing", *args], capture_output=True, timeout=120)
    check(result.returncode == 0, "Tinker billing query failed, no change to the ceiling")
    return json.loads(result.stdout, parse_float=D)


def statement(usage, storage, *, stop, settled, latest_closed, opened, sessions):
    """Use complete hourly charges. Exclude only provider events attributed to open work."""
    check(
        not stop.minute and not stop.second and not stop.microsecond and START < stop <= END,
        "Invalid billing cut",
    )
    selected = []
    for row in usage["data"]:
        start, end = utc(row["bucket_start"]), utc(row["bucket_end"])
        check(
            not start.minute
            and not start.second
            and not start.microsecond
            and START <= start < end
            and end == start + timedelta(hours=1),
            "Bad hourly billing interval",
        )
        if end <= stop:
            selected.append(row)
    check(selected, "Tinker returned no usage")
    # cost_data_through separates price sources. It is not the last covered hour.
    cutoff = max(utc(row["bucket_end"]) for row in selected)
    check(cutoff >= latest_closed, "Hourly charges do not yet cover the settled ledger")
    required = {key for key, start in opened.items() if start < cutoff}
    check(
        set(sessions) == required and all(sessions.values()),
        "Wait for open training sessions to be attributable or settled",
    )
    ignore = {v for values in sessions.values() for v in values}
    check(len(ignore) == sum(map(len, sessions.values())), "Ambiguous active session")
    with localcontext() as ctx:
        ctx.prec = 60
        total = D(0)
        storage_hours = []
        priced_until = START
        for row in selected:
            info = row["event_info"]
            kind = info["type"]
            check(
                kind in ("sampling_sample", "sampling_prefill", "training", "checkpoint", "storage"),
                "Unknown billing event type",
            )
            if kind == "storage":
                storage_hours.append(utc(row["bucket_end"]))
            elif row.get("session_id") in ignore:
                continue
            fee = row["estimated_cost_usd"]
            # The CLI returns no dollar value for operation counts. Storage has its own rows.
            if fee is None and (kind == "checkpoint" or (kind == "storage" and info.get("free") is True)):
                continue
            check(fee is not None, "Token or paid storage charges are still unpriced")
            total += money(fee)
            if kind in ("sampling_sample", "sampling_prefill", "training"):
                priced_until = max(priced_until, utc(row["bucket_end"]))
        check(priced_until > START and total > 0, "No priced model usage")
        check(priced_until >= latest_closed, "Model billing is behind the settled ledger")
        check(storage["data"] and storage_hours, "Incomplete checkpoint-storage coverage")
        monthly = sum(money(row["estimated_monthly_cost_usd"]) for row in storage["data"])
        # Start at the last metered storage boundary, including any reporting lag.
        remaining = D(int((END - max(storage_hours)).total_seconds())) / 3600
        return exact(total + monthly * remaining / 720, settled)


def snapshot():
    """Read one consistent ledger image. T0 is external to jobs and must be complete."""
    with closing(
        sqlite3.connect((ledger.ROOT / "admissions.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        rows = list(db.execute("SELECT id,opened,closed,paid,held FROM jobs ORDER BY opened,id"))
        t0, unresolved = ledger.t0()
        check(unresolved == 0 and rows, "No complete T0 ledger")
    paid, opened, closed, holds = t0, {}, [], D(0)
    for key, start, end, amount, reserved in rows:
        check(
            START <= utc(start) <= END and (end is None) == (amount is None),
            "Inconsistent settlement interval",
        )
        if end is None:
            opened[key] = utc(start)
            holds += money(reserved)
        else:
            check(utc(end) >= utc(start), "Settlement time precedes admission")
            closed.append(utc(end))
            paid += money(amount)
    check(closed, "No settled jobs")
    return dict(last=max(closed), paid=paid, opened=opened, holds=holds, jobs=rows)


def active_sessions(opened, cutoff):
    """Read completed fits only. No deduction by token estimate, owner, or whole reservation."""
    result = {}
    for key, start in opened.items():
        if start >= cutoff:
            continue
        name = key.removeprefix("a11_11_")
        check(name in original.ORDER and key == "a11_11_" + name, "Unrecognized open charge")
        path = ledger.ROOT / "t3" / (name + ".sqlite")
        check(
            path.is_file()
            and not path.is_symlink()
            and not list(path.parent.glob(name + ".resumed*.sqlite")),
            "Wait until an interrupted or missing active journal settles",
        )
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT response,response_sha FROM jobs WHERE id='fit'").fetchone()
        check(
            row and row[0] and fingerprint(json.loads(row[0])) == row[1],
            "Active fit has no verifiable session yet",
        )
        path_id = json.loads(row[0])["adapter"]
        check(path_id.startswith("tinker://") and ":train:" in path_id, "Unknown adapter session format")
        session = path_id.removeprefix("tinker://").split(":train:", 1)[0]
        check(session and "/" not in session, "Bad session reference")
        result[key] = [session]
    return result


def collect(now):
    """Return three totals and a local receipt. Do not publish raw CLI responses or session IDs."""
    check(START < now <= END, "Outside the reconciliation window")
    stop = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    prior = snapshot()
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    usage = cli("usage", START.strftime(fmt), stop.strftime(fmt))
    storage = cli("checkpoint-storage")
    check(usage["data"], "No usage returned")
    through = max(utc(row["bucket_end"]) for row in usage["data"])
    check(through <= stop, "Unexpected billing range")
    sessions = active_sessions(prior["opened"], through)
    result = statement(
        usage,
        storage,
        stop=stop,
        settled=prior["paid"],
        latest_closed=prior["last"],
        opened=prior["opened"],
        sessions=sessions,
    )
    check(snapshot() == prior, "Ledger changed during billing reads. Refresh the snapshot")
    check(prior["paid"] + prior["holds"] <= limit(result), "Outstanding work exceeds the new cap")
    return result, dict(
        totals_sha256=fingerprint(result),
        checked_at=now.isoformat(),
        ledger_sha256=fingerprint(prior["jobs"]),
        legacy_ids=[r[0] for r in prior["jobs"]],
    )


def checked(path=None):
    target = path or PUBLIC
    check(target.is_file() and not target.is_symlink(), "Missing reconciliation")
    obj = json.loads(target.read_bytes())
    check(encode(obj) == target.read_bytes(), "Unexpected reconciliation bytes")
    limit(obj)
    return obj
