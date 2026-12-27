"""T8 short runs only. Each parallel job is bounded by its own 1.5x hold."""

from __future__ import annotations

import datetime as dt
import json
from contextlib import closing
from decimal import Decimal as D

from operations.p012 import a11_addendum16_registry as grid
from operations.p012.a11_addendum15 import a, check, ledger, r, t6
from operations.p012.a11_addendum15_costs import job
from operations.p012.a11_addendum15_costs import read_db as read_db
from operations.p012.a11_addendum15_costs import transition as held_transition
from operations.p012.a11_addendum15_limits import end_fit as end_fit

LIVE_CAP = grid.CAP


def context(req, paid, held):
    n = req["run_id"]
    check(
        n in grid.plan()
        and grid.job(n)["stage"] == req["stage"]
        and req["stage"] in (3, 4),
        "Only new short cells can be admitted",
    )
    amount = D(req["reserve_usd"])
    check(
        amount == D(req["forecast_usd"]) * r.MARGIN > 0
        and min(paid, held) >= 0
        and paid + held <= LIVE_CAP,
        "Invalid budget state",
    )
    decision = "admit" if paid + held + amount <= LIVE_CAP else "wait"
    if paid + amount > LIVE_CAP and req["stage"] == 3:
        decision = "exclude"
    return dict(
        prepaid_usd=str(paid),
        prior_holds_usd=str(held),
        cap_usd=int(LIVE_CAP),
        decision=decision,
        individual_limit_usd=str(amount),
    )


def transition(db, req, i, previous, action, waste, quote, opened, cap, totals):
    # The original stage-1 transaction is the isolated-hold policy. Only its
    # budgeting mode is reused. The published request keeps its actual stage.
    check(
        req["stage"] in (3, 4)
        and cap == LIVE_CAP == 288
        and req["run_id"] in grid.plan()
        and grid.job(req["run_id"])["stage"] == req["stage"],
        "Ineligible short transaction",
    )
    result = held_transition(
        db, dict(req, stage=1), i, previous, action, waste, quote, opened, cap, totals
    )
    check(
        result["covered_usd"] == req["reserve_usd"], "Do not consume another job's hold"
    )
    return result


def prove_row(row, req, *, settled):
    check(req["stage"] in (3, 4), "Short receipt expected")
    key, opened, forecast, hold, paid, reserved, raw, closed, amount = row
    check(
        key == req["run_id"]
        or key in [req["run_id"] + "_recovery" + str(i) for i in (1, 2)],
        "Changed execution key",
    )
    quote = json.loads(raw)
    start = dt.datetime.fromisoformat(opened)
    check(
        (closed is not None) == (amount is not None) == settled and start < a.DEADLINE,
        "Wrong settlement state or late reservation",
    )
    if settled:
        check(
            start <= dt.datetime.fromisoformat(closed) and D(amount) >= 0,
            "Settlement time mismatch",
        )
    day = start.astimezone(ledger.PST).strftime("%Y%m%d")
    check(
        quote["day"] == day
        and quote["url"] == ledger.URL
        and quote["rates"][a.M4] == r.PRICES,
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


def bind(db, req, i, prev, action, waste, plan):
    # Caller holds the existing cross-version admission mutex AND BEGIN IMMEDIATE.
    quote = ledger.price_record()
    now = ledger.now()
    check(
        now < a.DEADLINE
        and quote["day"] == now.strftime("%Y%m%d")
        and quote["rates"][a.M4] == r.PRICES,
        "Quote or deadline changed",
    )
    check(ledger.CAP == r.CAP == D(280) and LIVE_CAP == D(288), "Unknown policy")
    check(req["stage"] in (3, 4) and req["run_id"] != grid.LONG, "Long run disabled")
    if i == 0:
        expected = context(req, *t6.account.totals(db))
        check(
            plan["budget"] == expected and expected["decision"] == "admit",
            "Admission changed",
        )
    if i:
        prove_row(job(db, prev), req, settled=False)
    decision = transition(
        db,
        req,
        i,
        prev,
        action,
        waste,
        json.dumps(quote),
        now.isoformat(),
        LIVE_CAP,
        t6.account.totals,
    )
    full = dict(
        plan, ledger=decision, committed=now.isoformat(), quote_sha256=quote["sha256"]
    )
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
    row = db.execute(
        "SELECT record FROM t8_attempts WHERE name=? AND attempt=?", (n, i)
    ).fetchone()
    check(
        row and json.loads(row[0]) == plan and plan["attempt"] == i, "Unbound recovery"
    )
    start = dt.datetime.fromisoformat(plan["committed"])
    day = start.astimezone(ledger.PST).strftime("%Y%m%d")
    check(start < a.DEADLINE, "Late attempt")
    a.t.checked(ledger.ROOT / f"tinker-prices-{day}.html", plan["quote_sha256"])
    money = plan["ledger"]
    check(
        D(money["settled_after_usd"]) + D(money["held_after_usd"]) <= LIVE_CAP,
        "Budget overflow",
    )
    if money["discard"] is not None:
        oldrow = job(db, money["discard"])
        check(
            oldrow[7] == plan["committed"]
            and D(oldrow[8]) == D(money["discarded_usd"]),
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


def validate_extended(req, z, folder):
    check(
        req["stage"] in (3, 4)
        and LIVE_CAP == 288
        and z["accounting"]["cap_usd"] == 288,
        "Only expressly accepted extended ledger",
    )
    n = req["run_id"]
    hashes = z["files_sha256"]
    keys = req["evaluations"]
    check(
        z["run_id"] == n
        and set(z["evaluations"]) == set(keys)
        and set(hashes)
        == {"TRAIN.jsonl", "GATE.json", "REQUEST.json", *(k + ".jsonl" for k in keys)}
        and all(a.sha256_file(folder / k) == v for k, v in hashes.items()),
        "Result hash or endpoint mismatch",
    )
    dose = req["dose"]
    training = a.t.jsonl(folder / "TRAIN.jsonl")
    order = [
        i
        for e in range(dose["epochs"])
        for i in a.old.epoch_order(dose["distinct_rows"], req["seed"], e)
    ]
    total = dose["expected_updates"]
    check(
        len(training) == total
        and all(
            row["step"] == i + 1
            and row["row_indices"] == order[8 * i : 8 * i + 8]
            and row["learning_rate"] == a.old.cosine_lr(req["learning_rate"], i, total)
            and D(str(row["loss"])).is_finite()
            and int(row["target_tokens"]) == row["target_tokens"] > 0
            for i, row in enumerate(training)
        ),
        "Training schedule mismatch",
    )
    tokens = dict(train=req["forecast_tokens"]["train"], prefill=0, sample=0)
    for key in keys:
        ev = z["evaluations"][key]
        rows = a.t.jsonl(folder / (key + ".jsonl"))
        size = r.N[req["task"]] if key == "greedy" else 500
        check(
            len(rows) == size == ev["questions"]
            and all(
                v["position"] == i + 1
                and v["seed"] == req["seed"] + i
                and all(type(v[k]) is bool for k in ("correct", "normal", "boxed"))
                and 0 <= v["output_tokens"] <= 4096
                and 0 < v["prompt_tokens"] <= 4096
                for i, v in enumerate(rows)
            )
            and all(
                sum(v[k] for v in rows) == ev[k] for k in ("correct", "normal", "boxed")
            )
            and ev["accuracy"] == ev["correct"] / size
            and ev["normal_correct"] == sum(v["normal"] and v["correct"] for v in rows),
            "Evaluation mismatch",
        )
        for k, field in (("prefill", "prompt_tokens"), ("sample", "output_tokens")):
            check(ev[k] == sum(v[field] for v in rows), "Token count mismatch")
            tokens[k] += ev[k]
    bill = z["accounting"]
    paid, held, hold, used = (
        D(bill[k])
        for k in ("prior_paid_usd", "prior_reserved_usd", "reserved_usd", "upper_usd")
    )
    check(
        z["usage"] == tokens
        and a.cost(tokens, r.PRICES) == used
        and bill["prices_per_million"] == r.PRICES
        and D(bill["forecast_usd"]) == D(req["forecast_usd"])
        and hold == D(req["reserve_usd"]) == r.MARGIN * D(req["forecast_usd"])
        and bill["cap_usd"] == int(LIVE_CAP)
        and min(paid, held) >= 0
        and hold > 0
        and paid + held + hold <= LIVE_CAP
        and used <= hold,
        "Published usage or cap mismatch",
    )
