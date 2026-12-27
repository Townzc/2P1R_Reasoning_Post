"""The paid long fit has no training retry. These receipts are independent of scoring."""

from __future__ import annotations

import datetime as dt
import json
from contextlib import closing
from decimal import Decimal as D

from operations.p012 import a11_addendum15 as old
from operations.p012 import a11_addendum15_continuation as runner
from operations.p012 import a11_addendum15_limits as limits
from operations.p012 import a11_addendum15_receipts as rec
from operations.p012 import a11_addendum15_windows as windows
from operations.p012.a11_addendum15 import a, c, check, r, rel
from operations.p012.a11_addendum15_attempt import plan_at

REASON = "not completed (disconnection)"


def holdout_path():
    return rec.HERE / "unfinished" / limits.LONG


def stop(db, req, g, revision, approval, prev, fault, meta, raw):
    """Persist original service receipts privately and a separate numerical record publicly."""
    idx = prev["attempt"]
    windows.approved(prev, revision)
    check(
        limits.end_fit(req["run_id"], fault)
        and fault["failed_attempt"] == idx
        and prev["action"] in ("new", "retrain")
        and idx in (0, 1),
        "Wrong long attempt",
    )
    proof = holdout_path()
    rec.save(proof / "PROOF.json", meta)
    with (proof / "provider.pftrace").open("xb") as f:
        f.write(raw)
    bound = r.private_binding(req)
    again, rows = windows.audit_fault(req, bound, prev, meta, raw, old.base_request(bound, g))
    check(fault == again, "Changed provider timeline")
    prior = [plan_at(req, g, i) for i in range(idx + 1)]
    check(
        all(D(j["ledger"]["discarded_usd"]) == 0 for j in prior),
        "Unexpected prior long training cost",
    )
    data = dict(
        run_id=req["run_id"],
        registration=g,
        patch=revision,
        approval=approval,
        reason=REASON,
        attempts=prior,
        fault=fault,
        train_sha256=c.digest(rows),
    )
    item = limits.end_long(db, req, prev, data)
    validate(item, req, g, revision, rows)
    db.commit()
    publish(item, rows)
    return dict(
        run_id=req["run_id"],
        executed=False,
        reason=REASON,
        discarded_usd=item["discarded_usd"],
    )


def companion(n):
    check(n == limits.LONG, "Wrong interrupted run")
    return n + ".partial.jsonl"


def publish(item, rows):
    dst = old.exclusion(item["run_id"])
    # The receipt marks completion. Write the unscored prefix first.
    old.safe(dst.parent, {companion(item["run_id"]): rows, dst.name: rel.encode(item)})


def validate(item, req, g, revision, rows):
    n = req["run_id"]
    check(
        n == limits.LONG
        and req["stage"] == 2
        and limits.LIVE_CAP == 288
        and item["run_id"] == n
        and item["registration"] == g
        and item["patch"] == revision
        and rec.review(revision, item["approval"]) == item["approval"]
        and item["reason"] == REASON,
        "Unverified incomplete long run",
    )
    plans = item["attempts"]
    check(
        1 <= len(plans) <= 2 and c.digest(rows) == item["train_sha256"],
        "Lost interrupted training evidence",
    )
    for i, plan in enumerate(plans):
        check(
            windows.approved(plan, revision)
            and plan["run_id"] == n
            and plan["attempt"] == i
            and plan["registration"] == g
            and D(plan["ledger"]["discarded_usd"]) == 0
            and D(plan["ledger"]["settled_after_usd"]) + D(plan["ledger"]["held_after_usd"])
            <= limits.LIVE_CAP,
            "Wrong predecessor",
        )
        if i == 0:
            rule = plan["budget"]
            check(
                plan["action"] == "new"
                and plan["fault"] is None
                and rule == limits.context(req, D(rule["prepaid_usd"]), D(rule["prior_holds_usd"]))
                and rule["decision"] == "admit",
                "Never admitted",
            )
        else:
            check(
                plan["action"] == "retrain"
                and plan["fault"]["summary"]["forward"] == 0
                and D(plan["fault"]["discarded_usd"]) == 0
                and plan["ledger"]["discard"] == plans[0]["ledger"]["job"],
                "Paid long retry forbidden",
            )
    report = item["fault"]
    rec.quiet(
        report["source"]["last_write_ns"],
        int(dt.datetime.fromisoformat(report["observed"]).timestamp() * 1e9),
    )
    summary = report["summary"]
    log = [json.loads(row) for row in rows.splitlines()]
    expected = req["dose"]["expected_updates"]
    charge = a.cost(dict(train=summary["trace_tokens"], prefill=0, sample=0), r.PRICES)
    check(
        limits.end_fit(n, report)
        and report["failed_attempt"] == len(plans) - 1
        and report["phase"] == "training"
        and not summary["state"]
        and not summary["sampler"]
        and 0 < charge == D(report["discarded_usd"]) == D(item["discarded_usd"]) <= D(req["reserve_usd"])
        and 0 < summary["trace_tokens"] <= req["forecast_tokens"]["train"]
        and len(log) == summary["returned"] < expected
        and len(log) <= summary["optimizer"] <= summary["forward"] <= len(log) + 1
        and item["ledger_key"] == plans[-1]["ledger"]["job"],
        "Wrong withdrawal cost",
    )
    order = [
        x
        for epoch in range(req["dose"]["epochs"])
        for x in a.old.epoch_order(req["dose"]["distinct_rows"], req["seed"], epoch)
    ]
    for i, row in enumerate(log):
        check(
            row["step"] == i + 1
            and row["row_indices"] == order[i * 8 : i * 8 + 8]
            and row["target_tokens"] > 0
            and D(str(row["loss"])).is_finite()
            and row["loss"] >= 0
            and row["learning_rate"] == a.old.cosine_lr(req["learning_rate"], i, expected),
            "Invalid discarded row",
        )


def public(item, req, g, revision, published):
    target = old.exclusion(req["run_id"])
    extra = target.parent / companion(req["run_id"])
    validate(item, req, g, revision, extra.read_bytes())
    if published:
        c.git("merge-base", "--is-ancestor", revision, c.published(target, [extra]))


def replay(req, bound, g, revision):
    """Re-extract every row and provider charge, including a possible zero-cost initial contact."""
    n = req["run_id"]
    check(n == limits.LONG and not (r.OUT / n).exists(), "Unexpected withdrawal")
    with closing(limits.read_db()) as db:
        db.execute("BEGIN")
        item = json.loads(db.execute("SELECT record FROM t8_unfinished WHERE name=?", (n,)).fetchone()[0])
        last = len(item["attempts"]) - 1
        prev, plans, _, _ = runner.verify_chain(req, bound, g, revision, last, db)
        row = limits.job(db, prev["ledger"]["job"])
        limits.prove_row(row, req, settled=True)
        check(
            plans == item["attempts"] and row[7] == item["closed"] and D(row[8]) == D(item["discarded_usd"]),
            "Unsettled withdrawal",
        )
    folder = holdout_path()
    report, rows = windows.audit_fault(
        req,
        bound,
        prev,
        c.read(folder / "PROOF.json"),
        (folder / "provider.pftrace").read_bytes(),
        old.base_request(bound, g),
    )
    check(report == item["fault"], "Incorrect withdrawal trace")
    validate(item, req, g, revision, rows)
    publish(item, rows)
    return dict(run_id=n, executed=False, reason=REASON, discarded_usd=item["discarded_usd"])
