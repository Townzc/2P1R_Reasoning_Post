"""T8 admission and loss accounting. All ledger changes use one immediate transaction."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from contextlib import closing
from decimal import Decimal as D

from operations.p012.a11_addendum15 import a, c, check, ledger, r, t6
from operations.p012.a11_addendum15_receipts import ORDER, PLAN_COST, validate_number

# The owner's latest explicit T8 ceiling supersedes the amount cited from December 25.
LIVE_CAP = D("280")
LONG_TRIGGER = D("286")
PLANNED = ("8.45", "3.55", "4.07", "1.96", "1.61", "1.65", "0.31")


def forecast_inputs():
    x = json.loads(c.git("cat-file", "blob", r.PROTOCOL + ":" + PLAN_COST), parse_float=D)
    check([D(j["cost"]) for j in x["cells"][6:]] == list(map(D, PLANNED)), "Changed forecast")
    return [
        (n, D(r.template(r.job(n))["reserve_usd"]), D(v)) for n, v in zip(ORDER[4:], PLANNED, strict=True)
    ]


def projection(paid, schedule):
    """Include discarded attempts in the settled balance before step 2."""
    rows = []
    total = paid
    for name, hold, forecast in schedule:
        check(0 < forecast <= hold, "Invalid planned cost")
        rows.append(
            dict(
                run_id=name,
                opening_usd=str(total + hold),
                forecast_usd=str(forecast),
                reserve_usd=str(hold),
            )
        )
        total += forecast
    peak = max([D(j["opening_usd"]) for j in rows] + [total])
    return dict(after_stage_1_usd=str(paid), peak_usd=str(peak), total_usd=str(total), rows=rows)


def decide(stage, paid, held, reserve, cap, *, peak=None, trigger=D("286")):
    check(
        stage in (1, 2, 3)
        and cap in (D(280), D(288))
        and min(paid, held) >= 0
        and paid + held <= cap
        and reserve > 0,
        "Invalid budget",
    )
    if stage != 1 and held:
        return "wait"
    if stage == 2:
        check(
            peak is not None and peak >= paid + reserve and D(0) < trigger <= 286,
            "Missing stage 2 forecast",
        )
        if peak > trigger:
            return "exclude_long"
        if peak > cap:
            return "wait"
    if paid + reserve > cap:
        return "exclude" if stage == 3 else "wait"
    return "admit" if paid + held + reserve <= cap else "wait"


def context(req, paid, held):
    proj = projection(paid, forecast_inputs()) if req["stage"] == 2 else None
    decision = decide(
        req["stage"],
        paid,
        held,
        D(req["reserve_usd"]),
        LIVE_CAP,
        peak=D(proj["peak_usd"]) if proj else None,
        trigger=LONG_TRIGGER,
    )
    return dict(
        prepaid_usd=str(paid),
        prior_holds_usd=str(held),
        cap_usd=int(LIVE_CAP),
        step2_trigger_usd=str(LONG_TRIGGER),
        projection=proj,
        decision=decision,
    )


def read_db():
    return sqlite3.connect((ledger.ROOT / "admissions.sqlite").resolve().as_uri() + "?mode=ro", uri=True)


def job(db, key):
    row = db.execute(
        "SELECT id,opened,forecast,held,prior_paid,prior_reserved,price_record,closed,paid "
        "FROM jobs WHERE id=?",
        (key,),
    ).fetchone()
    check(row is not None, "Missing ledger row")
    return row


def prove_row(row, req, *, settled):
    key, opened, forecast, hold, paid, reserved, raw, closed, amount = row
    check(
        key == req["run_id"] or key in [req["run_id"] + "_recovery" + str(i) for i in (1, 2)],
        "Changed execution key",
    )
    quote = json.loads(raw)
    start = dt.datetime.fromisoformat(opened)
    check(
        (closed is not None) == (amount is not None) == settled and start < a.DEADLINE,
        "Wrong settlement state or late reservation",
    )
    if settled:
        check(start <= dt.datetime.fromisoformat(closed) and D(amount) >= 0, "Settlement time mismatch")
    day = start.astimezone(ledger.PST).strftime("%Y%m%d")
    check(
        quote["day"] == day and quote["url"] == ledger.URL and quote["rates"][a.M4] == r.PRICES,
        "Wrong reservation rates",
    )
    a.t.checked(ledger.ROOT / f"tinker-prices-{day}.html", quote["sha256"])
    check(
        D(forecast) == D(req["forecast_usd"])
        and D(hold) == D(req["reserve_usd"]) == D(forecast) * D("1.5")
        and min(D(paid), D(reserved)) >= 0
        and D(paid) + D(reserved) + D(hold) <= LIVE_CAP,
        "Wrong held amount",
    )
    return dict(
        ledger_key=key,
        price_day=day,
        price_source_sha256=quote["sha256"],
        prices_per_million=r.PRICES,
        forecast_usd=forecast,
        reserved_usd=hold,
        prior_paid_usd=paid,
        prior_reserved_usd=reserved,
        upper_usd=amount,
        cap_usd=int(LIVE_CAP),
    )


def branch_key(name, i):
    validate_number(i)
    return name if i == 0 else name + "_recovery" + str(i)


def transition(db, req, i, previous, action, waste, quote, opened, cap, totals):
    """Discard a failed fit before re-reserving. An evaluation keeps its fit and job."""
    validate_number(i)
    name = req["run_id"]
    check(type(waste) is D and waste.is_finite() and waste >= 0, "Invalid abandoned usage")
    check(
        (i == 0 and action == "new" and previous is None and waste == 0)
        or (i > 0 and action in ("retrain", "restore", "resample") and previous is not None),
        "Invalid recovery transition",
    )
    key = previous
    discard = None
    if previous is not None:
        check(previous in [branch_key(name, j) for j in range(i)], "Foreign predecessor")
        prior = job(db, previous)
        check(
            prior[7:] == (None, None) and D(prior[3]) == D(req["reserve_usd"]), "No outstanding reservation"
        )
        check(waste <= D(prior[3]) or req["stage"] != 1, "Abandoned attempt exceeded admission")
        if action == "retrain":
            check(
                waste <= D(req["forecast_tokens"]["train"]) * D(r.PRICES["train"]) / 1000000,
                "Discarded cost exceeds the full fit",
            )
            discard = previous
            check(
                db.execute(
                    "UPDATE jobs SET paid=?,closed=? WHERE id=? AND paid IS NULL",
                    (str(waste), opened, previous),
                ).rowcount
                == 1,
                "Already charged fit",
            )
        elif action == "resample":
            discard = name + "_interruption_" + str(i)
            paid, held = totals(db)
            check(paid + held + waste <= cap, "Evaluation retry does not fit, retain original hold")
            db.execute(
                "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
                (discard, opened, str(waste), "0", str(paid), str(held), quote, opened, str(waste)),
            )
        else:
            check(waste == 0, "A final state must not be billed twice")
    paid, held = totals(db)
    if action in ("new", "retrain"):
        key = branch_key(name, i)
        reserve = D(req["reserve_usd"])
        check(
            reserve == D(req["forecast_usd"]) * D("1.5") > 0 and paid + held + reserve <= cap,
            "Insufficient capacity to reserve, keep prior hold",
        )
        check(req["stage"] == 1 or held == 0, "Later stages are serial")
        db.execute(
            "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,NULL,NULL)",
            (key, opened, req["forecast_usd"], str(reserve), str(paid), str(held), quote),
        )
        paid, held = totals(db)
    check(paid + held <= cap, "Cap exceeded")
    if req["stage"] == 1:
        limit = D(req["reserve_usd"])
    else:
        check(held == D(req["reserve_usd"]), "Unexpected open hold")
        limit = cap - paid
    return dict(
        job=key,
        discard=discard,
        discarded_usd=str(waste),
        covered_usd=str(limit),
        settled_after_usd=str(paid),
        held_after_usd=str(held),
    )


def bind(db, req, i, prev, action, waste, plan):
    # Caller holds the existing cross-version admission mutex AND BEGIN IMMEDIATE.
    quote = ledger.price_record()
    now = ledger.now()
    check(
        now < a.DEADLINE and quote["day"] == now.strftime("%Y%m%d") and quote["rates"][a.M4] == r.PRICES,
        "Quote or deadline changed",
    )
    check(LIVE_CAP == ledger.CAP == r.CAP, "Live limit must match owner authorization")
    if i:
        prove_row(job(db, prev), req, settled=False)
    decision = transition(
        db, req, i, prev, action, waste, json.dumps(quote), now.isoformat(), LIVE_CAP, t6.account.totals
    )
    full = dict(plan, ledger=decision, committed=now.isoformat(), quote_sha256=quote["sha256"])
    db.execute(
        "CREATE TABLE IF NOT EXISTS t8_attempts (name TEXT, attempt INTEGER, record TEXT NOT NULL, "
        "PRIMARY KEY(name,attempt))"
    )
    db.execute(
        "INSERT INTO t8_attempts VALUES (?,?,?)",
        (req["run_id"], i, json.dumps(full, sort_keys=True, allow_nan=False)),
    )
    return full


def verify_binding(db, req, i, plan):
    n = req["run_id"]
    row = db.execute("SELECT record FROM t8_attempts WHERE name=? AND attempt=?", (n, i)).fetchone()
    check(row and json.loads(row[0]) == plan and plan["attempt"] == i, "Unbound recovery")
    start = dt.datetime.fromisoformat(plan["committed"])
    day = start.astimezone(ledger.PST).strftime("%Y%m%d")
    check(start < a.DEADLINE, "Late attempt")
    a.t.checked(ledger.ROOT / f"tinker-prices-{day}.html", plan["quote_sha256"])
    money = plan["ledger"]
    check(D(money["settled_after_usd"]) + D(money["held_after_usd"]) <= LIVE_CAP, "Budget overflow")
    if money["discard"] is not None:
        oldrow = job(db, money["discard"])
        check(
            oldrow[7] == plan["committed"] and D(oldrow[8]) == D(money["discarded_usd"]),
            "Interrupted usage not settled",
        )
        if plan["action"] == "retrain":
            prove_row(oldrow, req, settled=True)
    else:
        check(D(money["discarded_usd"]) == 0, "Unbilled interruption")


def settle(req, plan, used):
    with t6.reviewed.serial(), closing(ledger.connect()) as db:
        verify_binding(db, req, plan["attempt"], plan)
        key = plan["ledger"]["job"]
        prove_row(job(db, key), req, settled=False)
        check(0 < used <= D(plan["ledger"]["covered_usd"]), "Invalid final charge")
        check(
            db.execute(
                "UPDATE jobs SET paid=?,closed=? WHERE id=? AND paid IS NULL",
                (str(used), ledger.now().isoformat(), key),
            ).rowcount
            == 1,
            "Duplicate settlement",
        )
        check(sum(t6.account.totals(db)) <= LIVE_CAP, "Budget changed")
        db.commit()
