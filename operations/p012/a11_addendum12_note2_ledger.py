"""Serialized admissions, actual-cost settlement and conservative wave checks for Note 2."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from decimal import Decimal as D

from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12_note2_bill as bill
from operations.p012 import a11_addendum12_note2_plan as plan
from operations.p012.a11_addendum11_pilot_data import LIMIT, check, cost, fingerprint

ledger = io.ledger


def schema(db):
    # Keep the original jobs table and every historical hold untouched.
    db.execute("""CREATE TABLE IF NOT EXISTS note2_admissions(
        id TEXT PRIMARY KEY, limit_usd TEXT NOT NULL, binding TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS note2_waves(
        id TEXT, n INTEGER, covered TEXT, paid TEXT, pending TEXT, batch TEXT,
        PRIMARY KEY(id,n))""")


def extras(db):
    """Count only the peak extension of each still-open measured hold."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='note2_waves'").fetchone():
        return {}
    rows = db.execute("""SELECT w.id,w.covered,j.held FROM note2_waves w JOIN jobs j ON w.id=j.id
                         WHERE j.paid IS NULL ORDER BY w.id,w.n""")
    result = {}
    for key, cover, original in rows:
        delta = D(cover) - D(original)
        check(delta > result.get(key, D(0)), "Non-increasing extra coverage")
        result[key] = delta
    return result


def totals(db):
    spent, held = ledger.totals(db)
    return spent, held + sum(extras(db).values())


def snapshot(cap):
    with closing(ledger.connect()) as db:
        paid, held = totals(db)
        jobs = list(db.execute("SELECT id,held,paid FROM jobs ORDER BY opened,id"))
        return dict(
            time=ledger.now().isoformat(),
            uncached_completed_and_t0_usd=str(paid),
            reserved_usd=str(held),
            available_usd=str(cap - paid - held),
            jobs=jobs,
        )


def effective(db, cap):
    # An earlier live writer settles with the old software. Avoid exceeding its ceiling until it closes.
    check(cap == cap.to_integral_value() and 0 <= cap <= 288, "Invalid Note 2 limit")
    pending = db.execute("""SELECT 1 FROM jobs j LEFT JOIN note2_admissions n ON j.id=n.id
                            WHERE j.paid IS NULL AND n.id IS NULL LIMIT 1""").fetchone()
    return min(cap, D(280)) if pending else cap


def binding(db, key, cap, digest):
    row = db.execute("SELECT limit_usd,binding FROM note2_admissions WHERE id=?", (key,)).fetchone()
    check(row == (str(cap), digest), "Admission belongs to a different accounting policy or request")


def reserve(key, forecast, amount, cap, digest):
    """The same BEGIN IMMEDIATE covers all outstanding holds, the price and the insertion."""
    io.rate_check()
    with closing(ledger.connect()) as db:
        schema(db)
        price = ledger.price_record()
        now = ledger.now()
        check(now < io.pilot.DEADLINE and price["day"] == now.strftime("%Y%m%d"), "Expired quote")
        check(0 < amount <= D("1.5") * forecast, "Invalid hold")
        check(not db.execute("SELECT 1 FROM jobs WHERE id=?", (key,)).fetchone(), "Duplicate reservation")
        paid, held = totals(db)
        check(paid + held + amount <= effective(db, cap), "Headroom changed, wait for settlement")
        db.execute(
            "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,NULL,NULL)",
            (key, now.isoformat(), str(forecast), str(amount), str(paid), str(held), json.dumps(price)),
        )
        db.execute("INSERT INTO note2_admissions VALUES (?,?,?)", (key, str(cap), digest))
        db.commit()


def additional_cover(req, cap, paid_so_far, ceiling, batch):
    """Check returned costs plus the maximum of the next wave before any new submission."""
    key, forecast, initial = plan.bounds(req)
    required = paid_so_far + ceiling
    check(
        0 <= paid_so_far < required <= forecast and re.fullmatch(r"[0-9a-f]{64}", batch),
        "Wave exceeds the registered dose or lacks a batch digest",
    )
    if required <= initial:
        return
    check(req["id"] in plan.TAIL, "Unexpected extra coverage")
    with closing(ledger.connect()) as db:
        binding(db, key, cap, fingerprint(req))
        row = db.execute("SELECT held,paid FROM jobs WHERE id=?", (key,)).fetchone()
        check(row and D(row[0]) == initial and row[1] is None, "Missing open reservation")
        extra = extras(db).get(key, D(0))
        difference = required - initial - extra
        if difference <= 0:
            return
        paid, held = totals(db)
        check(
            paid + held + difference <= effective(db, cap),
            "Wait before the next sampling wave. Preserve all responses and the current reservation",
        )
        n = db.execute("SELECT COUNT(*) FROM note2_waves WHERE id=?", (key,)).fetchone()[0] + 1
        db.execute(
            "INSERT INTO note2_waves VALUES (?,?,?,?,?,?)",
            (key, n, str(required), str(paid), str(held), batch),
        )
        db.commit()


def guard_wave(req, cap, journal, specs):
    # The fit and any previously received answers in a mixed wave are part of this amount.
    check(all(info["parameters"]["max_tokens"] == LIMIT for info in specs.values()), "Wrong generation cap")
    spent = sum(
        (D(x) for (x,) in journal.execute("SELECT actual FROM jobs WHERE response IS NOT NULL")), D(0)
    )
    upper = cost("student", sum(item["prefill"] for item in specs.values()), LIMIT * len(specs))
    additional_cover(req, cap, spent, upper, fingerprint(specs))


def verify_payment(receipt, expected, hold, amount, cap, *, measured=False):
    paid, outstanding = (bill.money(receipt[k]) for k in ("prior_paid_usd", "prior_reserved_usd"))
    check(
        D(receipt["forecast_usd"]) == expected
        and D(receipt["reserved_usd"]) == hold
        and D(receipt["uncached_upper_usd"]) == amount
        and 0 <= amount <= expected
        and D(receipt["limit_usd"]) == cap
        and paid + outstanding + hold <= cap <= 288,
        "Admission or usage does not reconcile",
    )
    covered = hold
    for index, row in enumerate(receipt["extensions"], 1):
        now = bill.money(row["covered_usd"])
        previous = bill.money(row["prior_reserved_usd"])
        settled = bill.money(row["prior_paid_usd"])
        check(
            measured
            and row["n"] == index
            and re.fullmatch(r"[0-9a-f]{64}", row["batch_sha256"])
            and covered < now <= expected
            and previous >= covered
            and settled + previous + now - covered <= cap,
            "Invalid added coverage",
        )
        covered = now
    check(amount <= covered, "Returned usage exceeded authorized coverage")


def verify(req, receipt, amount, cap):
    key, forecast, hold = plan.bounds(req)
    check(receipt["id"] == key, "Changed request")
    verify_payment(receipt, forecast, hold, amount, cap, measured=req["id"] in plan.TAIL)


def charge(key, forecast, hold, amount, cap, digest, live, *, measured=False):
    """Settle once, including usage above the initial USD 3 sampling allowance."""
    dbpath = (ledger.ROOT / "admissions.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(ledger.connect() if live else sqlite3.connect(dbpath, uri=True)) as db:
        binding(db, key, cap, digest)
        row = db.execute(
            """SELECT forecast,held,prior_paid,prior_reserved,paid,opened,price_record
                            FROM jobs WHERE id=?""",
            (key,),
        ).fetchone()
        check(row is not None, "Missing original reservation")
        fc, reserved, paid, outstanding, receipt, opened, price = row
        prices = json.loads(price)
        check(prices["day"] == opened[:10].replace("-", ""), "Stale admission")
        for kind, model in (("teacher", io.TEACHER), ("student", io.STUDENT)):
            check(
                all(D(prices["rates"][model][k]) == D(str(v)) for k, v in io.PRICES[kind].items()),
                "Admission price changed",
            )
        ext = [
            dict(n=n, covered_usd=c, prior_paid_usd=p, prior_reserved_usd=r, batch_sha256=h)
            for n, c, p, r, h in db.execute(
                "SELECT n,covered,paid,pending,batch FROM note2_waves WHERE id=? ORDER BY n", (key,)
            )
        ]
        public = dict(
            id=key,
            forecast_usd=fc,
            reserved_usd=reserved,
            prior_paid_usd=paid,
            prior_reserved_usd=outstanding,
            uncached_upper_usd=str(amount),
            priced_on=prices["day"],
            price_page_sha256=prices["sha256"],
            limit_usd=str(cap),
            extensions=ext,
        )
        verify_payment(public, forecast, hold, amount, cap, measured=measured)
        if receipt is None and live:
            count = db.execute(
                "UPDATE jobs SET paid=?,closed=? WHERE id=? AND paid IS NULL",
                (str(amount), ledger.now().isoformat(), key),
            ).rowcount
            check(count == 1 and sum(totals(db)) <= cap, "Settlement inconsistent with the ceiling")
            db.commit()
        else:
            check(receipt is not None and D(receipt) == amount, "Missing or changed settlement")
        return public


def settle(req, amount, live, cap):
    key, forecast, hold = plan.bounds(req)
    return charge(key, forecast, hold, amount, cap, fingerprint(req), live, measured=req["id"] in plan.TAIL)


def debit(key, event, live, cap):
    """Retain the 1.5 multiplier even when the interrupted cell has a measured hold."""
    missing = event["missing_samples"]
    amount = cost(
        "student",
        prefill=sum(x["prefill"] for x in missing),
        sample=LIMIT * len(missing),
        train=event["extra_train_tokens"],
    )
    if not amount:
        return None
    hold = D("1.5") * amount
    if live and not any(k == key for k, _, _ in snapshot(cap)["jobs"]):
        reserve(key, amount, hold, cap, fingerprint(event))
    return charge(key, amount, hold, amount, cap, fingerprint(event), live)
