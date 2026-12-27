"""Addendum 15 Note 2. Only run and recover can submit model requests."""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import logging
import os
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path

from operations.p012 import a11_addendum15 as old
from operations.p012 import a11_addendum15_analysis as analysis
from operations.p012 import a11_addendum15_attempt as attempt
from operations.p012 import a11_addendum15_costs as funds
from operations.p012 import a11_addendum15_receipts as rec
from operations.p012.a11_addendum15 import a, c, check, ledger, r, rel, t6

PACKET = c.ROOT / "amendment11_addendum15_recovery_v1"
CODE = [
    Path("operations/p012/a11_addendum15_" + k + ".py")
    for k in ("recovery", "attempt", "costs", "receipts")
] + [Path("tests/test_p012_a11_addendum15_recovery.py")]
ORIGINAL = dict(
    audit_file="audit/claude/20261226k/VERDICT_ADDENDUM15.json",
    revision="3e248591b57b42156d2c1fef4db5e8f780e6a1e2",
    sha256="dffffbedd2628c1074da1e8489fc273ac2d3e813a4707e6ee1a4e4ddbc9edd5b",
)
DIAG = [rec.DIAG / k for k in ("T8_STAGE1_20261226.json", "RECOVERY_COST_CASES.json", "README.md")]


def audit_source(revision, path):
    obj = c.source(revision, path)
    obj["audit_file"] = obj.pop("path")
    return obj


def packet():
    old.verify(rec.BASE)
    c.anchored(rec.INCIDENT, DIAG)
    check(rec.review(rec.BASE, ORIGINAL) == ORIGINAL, "Original approval changed")
    strategy = dict(
        registered=rec.BASE,
        initial_review=ORIGINAL,
        order=list(rec.ORDER),
        checkpoint_interval=None,
        incident=rec.INCIDENT,
        quiet_seconds=rec.QUIET,
        max_recoveries=rec.MAX_RECOVERIES,
        cap_usd=str(funds.LIVE_CAP),
        stage2_trigger_usd=str(funds.LONG_TRIGGER),
        later_estimates=[
            dict(run_id=n, reserve_usd=str(h), cost_usd=str(v)) for n, h, v in funds.forecast_inputs()
        ],
        unreturned_sampling_ceiling=4096,
        reader="perfetto 0.60.0 protobuf only",
        margin="1.5",
        actions=[
            "normal completion",
            "recover final optimizer state",
            "repeat unfinished fit",
            "repeat incomplete evaluation",
            "stop on a third interruption",
        ],
    )
    files = {"RULES.json": rel.encode(strategy), "REQUESTS.json": (r.REVIEW / "REQUESTS.json").read_bytes()}
    return c.freeze(
        files,
        CODE + DIAG + r.CODE + r.DEPS,
        notes=audit_source(rec.NOTE, rec.NOTE_FILE),
        forecast_source=audit_source(r.PROTOCOL, rec.PLAN_COST),
        review="VERDICT_ADDENDUM15.json",
        original=rec.BASE,
    )


def verify(revision):
    files = packet()
    c.verify_files(PACKET, files)
    c.anchored(
        revision,
        [*CODE, *(PACKET / f for f in [*files, "README.md", "CPU_TESTS.json", "INCIDENT_CHECKS.json"])],
    )
    c.git("merge-base", "--is-ancestor", rec.INCIDENT, revision)
    return dict(revision=revision, base=rec.BASE, order=rec.ORDER)


def resolve(name, first):
    req, choice = r.resolve(name, rec.BASE)
    return req, old.gate(req, rec.BASE, choice, first, ORIGINAL)


def shortfall(item, req, g, revision):
    rule = item["budget"]
    check(
        item["reason"] == "not executed (budget)"
        and item["run_id"] == req["run_id"]
        and item["registration"] == g
        and item["patch"] == revision
        and item["approval"] == rec.review(revision, item["approval"]),
        "Unverified budget exclusion",
    )
    check(
        rule == funds.context(req, D(rule["prepaid_usd"]), D(rule["prior_holds_usd"]))
        and rule["decision"] in ("exclude_long", "exclude"),
        "Budget exclusion does not reproduce",
    )


def validate_history(req, revision, g, z, root):
    path = root / "RECOVERY.json"
    data = c.read(path)
    check(
        data["revision"] == revision and z["recovery_sha256"] == a.sha256_file(path),
        "Wrong recovery history",
    )
    plans = data["attempts"]
    extras = data["files_sha256"]
    check(
        plans
        and len(plans) <= 3
        and all(
            a.sha256_file(root / k) == v
            for k, v in extras.items()
            if k in ("VOID_TRAIN_1.jsonl", "VOID_TRAIN_2.jsonl")
        ),
        "Lost recovery evidence",
    )
    returned = set()
    total = D(0)
    offset = 1 if req["stage"] == 1 else 0
    prev = (
        dict(
            attempt=0,
            ledger=dict(job=req["run_id"]),
            **rec.next_sources(None, 0, "new", None, list(req["evaluations"])),
        )
        if offset
        else None
    )
    for i, p in enumerate(plans, start=offset):
        rec.validate_number(i)
        check(
            p["run_id"] == req["run_id"]
            and p["registration"] == g
            and p["attempt"] == i
            and p["patch"] == revision
            and p["approval"] == rec.review(revision, p["approval"]),
            "Unapproved attempt",
        )
        report = p["fault"]
        money = p["ledger"]
        check(
            D(money["settled_after_usd"]) + D(money["held_after_usd"]) <= funds.LIVE_CAP,
            "Recorded budget overflow",
        )
        if i == 0:
            rule = p["budget"]
            check(
                rule == funds.context(req, D(rule["prepaid_usd"]), D(rule["prior_holds_usd"]))
                and rule["decision"] == "admit"
                and report is None
                and money["job"] == req["run_id"],
                "Invalid initial authorization",
            )
            phase = None
            charge = D(0)
        else:
            check(
                p["budget"] is None
                and report["action"] == p["action"]
                and report["failed_attempt"] == i - 1,
                "Wrong recovery number",
            )
            phase = report["phase"]
            summary = report["summary"]
            rec.quiet(
                report["source"]["last_write_ns"],
                int(dt.datetime.fromisoformat(report["observed"]).timestamp() * 1e9),
            )
            if p["action"] == "retrain":
                path = f"VOID_TRAIN_{i}.jsonl"
                returned.add(path)
                rows = a.t.jsonl(root / path)
                check(
                    len(rows) == summary["returned"] < req["dose"]["expected_updates"]
                    and summary["returned"] <= summary["optimizer"] <= summary["forward"] <= len(rows) + 1
                    and not summary["state"]
                    and not summary["sampler"]
                    and money["discard"] == prev["ledger"]["job"]
                    and money["job"] == funds.branch_key(req["run_id"], i),
                    "Invalid abandoned training",
                )
                dose = req["dose"]
                order = [
                    x
                    for e in range(dose["epochs"])
                    for x in a.old.epoch_order(dose["distinct_rows"], req["seed"], e)
                ]
                check(
                    all(
                        v["step"] == j + 1
                        and v["row_indices"] == order[8 * j : 8 * j + 8]
                        and v["target_tokens"] > 0
                        and D(str(v["loss"])).is_finite()
                        and v["learning_rate"]
                        == a.old.cosine_lr(req["learning_rate"], j, dose["expected_updates"])
                        for j, v in enumerate(rows)
                    ),
                    "Discarded prefix changed",
                )
                charge = a.cost(dict(train=summary["trace_tokens"], prefill=0, sample=0), r.PRICES)
            elif p["action"] == "restore":
                check(
                    summary["returned"]
                    == summary["forward"]
                    == summary["optimizer"]
                    == req["dose"]["expected_updates"]
                    and summary["trace_tokens"] == req["forecast_tokens"]["train"]
                    and summary["save_after_optimizer"]
                    and data["restored"]["state_sha256"] == summary["checkpoint_sha256"]["training"]
                    and money["job"] == prev["ledger"]["job"]
                    and money["discard"] is None,
                    "Incomplete recovered fit",
                )
                charge = D(0)
            else:
                check(
                    p["action"] == "resample"
                    and money["job"] == prev["ledger"]["job"]
                    and summary["received"] <= summary["provider_requests"] <= summary["submitted"]
                    and summary["submitted"] - summary["received"] == summary["missing_charged_at_4096"]
                    and summary["tokens"]["train"] == 0
                    and summary["tokens"]["sample"] >= 4096 * summary["missing_charged_at_4096"],
                    "Invalid incomplete evaluation",
                )
                charge = a.cost(summary["tokens"], r.PRICES)
            check(charge == D(report["discarded_usd"]), "Abandoned usage mismatch")
        check(charge == D(money["discarded_usd"]), "Incorrect discard entry")
        total += charge
        for k, v in rec.next_sources(prev, i, p["action"], phase, list(req["evaluations"])).items():
            check(p[k] == v, "Wrong panel lineage")
        prev = p
    check(
        set(extras) == returned
        and D(data["discarded_usd"]) == total
        and z["accounting"]["ledger_key"] == plans[-1]["ledger"]["job"]
        and D(z["total_with_interruptions_usd"]) == total + D(z["accounting"]["upper_usd"]),
        "Recovery totals differ",
    )
    return ["RECOVERY.json", *sorted(extras)]


def public(name, revision, first, published=True):
    req, g = resolve(name, first)
    root = r.OUT / name
    if old.exclusion(name).exists():
        check(not root.exists(), "Duplicate outcome")
        shortfall(c.read(old.exclusion(name)), req, g, revision)
        if published:
            c.git("merge-base", "--is-ancestor", revision, c.published(old.exclusion(name)))
        return None
    z = c.read(root / "RESULT.json")
    if "recovery_sha256" not in z:
        check(name in rec.FIRST and not (root / "RECOVERY.json").exists(), "Unexpected unpatched result")
        return old.public(name, rec.BASE, first, published)
    check(c.read(root / "REQUEST.json") == req and c.read(root / "GATE.json") == g, "Registration changed")
    old.validate(req, z, root)
    extra = validate_history(req, revision, g, z, root)
    if published:
        rev = c.published(root / "RESULT.json", [root / k for k in [*z["files_sha256"], *extra]])
        c.git("merge-base", "--is-ancestor", revision, rev)
    return z


def predecessors(req, revision, first):
    """All earlier phases must have public, settled outcomes. Stage 1 is already admitted."""
    verified = {}
    for key in rec.ORDER[: rec.ORDER.index(req["run_id"])] if req["stage"] > 1 else (rec.FIRST[2],):
        result = public(key, revision, first)
        if result is None:
            check(key not in rec.FIRST, "Missing stage 1 cell")
            continue
        bill = result["accounting"]
        verified[bill.get("ledger_key", key)] = D(bill["upper_usd"])
        if "recovery_sha256" in result:
            for p in c.read(r.OUT / key / "RECOVERY.json")["attempts"]:
                discarded = p["ledger"]["discard"]
                if discarded is not None:
                    verified[discarded] = D(p["ledger"]["discarded_usd"])
    return verified


def ledger_check(db, verified):
    for key, cost in verified.items():
        row = funds.job(db, key)
        check(row[7] and D(row[8]) == cost, "Missing settled predecessor")
    for key in t6.NAMES:
        p = t6.OUT / key / "RESULT.json"
        if p.exists():
            check(
                D(funds.job(db, t6.key(key))[8]) == D(c.read(p)["uncached_upper_usd"]),
                "Missing T6 settlement",
            )


def current(name):
    found = [i for i in range(3) if rec.folder(name, i).exists()]
    check(found == list(range(len(found))), "Gaps in attempt history")
    return found[-1] if found else -1


def inspect(req, g, bound, i):
    import tinker

    rec.validate_number(i + 1)
    prev = attempt.plan_at(req, g, i)
    meta, raw = rec.fetch(tinker.RestClient(), req, prev)
    fault, _ = rec.audit_fault(req, bound, prev, meta, raw, old.base_request(bound, g))
    return fault, prev, meta, raw


def start(req, bound, g, revision, first, i):
    rec.validate_number(i)
    n = req["run_id"]
    root = rec.folder(n, i)
    check(
        not root.exists() and not old.exclusion(n).exists() and not (r.OUT / n).exists(),
        "Existing attempt or public outcome",
    )
    check((i == 0 and req["stage"] > 1) or (i > 0 and n != rec.FIRST[2]), "Invalid retry or initial run")
    c.refresh()
    approval = rec.review(revision)
    earlier = predecessors(req, revision, first)
    fault = prev = meta = raw = None
    if i:
        fault, prev, meta, raw = inspect(req, g, bound, i - 1)
    action = fault["action"] if i else "new"
    sources = rec.next_sources(prev, i, action, fault["phase"] if i else None, list(bound["evaluations"]))
    with t6.reviewed.serial(), closing(ledger.connect()) as db:
        check(rec.review(revision) == approval, "Changed verdict")
        ledger_check(db, earlier)
        check(ledger.now() < a.DEADLINE and ledger.prices(a.M4) == r.PRICES, "Time or price changed")
        budget = None
        if not i:
            check(not db.execute("SELECT 1 FROM jobs WHERE id=?", (n,)).fetchone(), "Existing admission")
            budget = funds.context(req, *t6.account.totals(db))
            if budget["decision"].startswith("exclude"):
                item = dict(
                    run_id=n,
                    patch=revision,
                    approval=approval,
                    registration=g,
                    budget=budget,
                    reason="not executed (budget)",
                )
                shortfall(item, req, g, revision)
                target = old.exclusion(n)
                old.safe(target.parent, {target.name: rel.encode(item)})
                return None
            check(budget["decision"] == "admit", "Hold, do not record a budget exclusion")
        else:
            if prev["action"] != "original":
                funds.verify_binding(db, req, i - 1, prev)
                check(
                    prev["patch"] == revision
                    and prev["approval"] == rec.review(revision, prev["approval"]),
                    "Unapproved prior attempt",
                )
            check(rec.local_snapshot(rec.folder(n, i - 1)) == meta["source"], "Old process made progress")
        plan = dict(
            run_id=n,
            registration=g,
            patch=revision,
            approval=approval,
            budget=budget,
            attempt=i,
            action=action,
            fault=fault,
            **sources,
        )
        plan = funds.bind(
            db,
            req,
            i,
            prev["ledger"]["job"] if prev else None,
            action,
            D(fault["discarded_usd"]) if fault else D(0),
            plan,
        )
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
        if i:
            rec.save(root / "PROOF.json", meta)
            with (root / "provider.pftrace").open("xb") as f:
                f.write(raw)
        rec.save(root / "ATTEMPT.json", plan)
        db.commit()
    return plan


def analyze(revision, first):
    records = {n: public(n, revision, first) for n in rec.ORDER}
    result = analysis.calculate(rec.BASE, records)
    successful = result["uncached_upper_usd"]
    total = sum(
        (
            D(z.get("total_with_interruptions_usd", z["accounting"]["upper_usd"]))
            for z in records.values()
            if z
        ),
        D(0),
    )
    result.update(
        execution_patch=revision,
        successful_usd=successful,
        uncached_upper_usd=str(total),
        discarded_usd=str(total - D(successful)),
    )
    note = analysis.document(result)
    counts = {}
    for n in records:
        p = r.OUT / n / "RECOVERY.json"
        if p.exists():
            for x in c.read(p)["attempts"]:
                if x["action"] != "new":
                    counts[x["action"]] = counts.get(x["action"], 0) + 1
    note += (
        "\n## Execution history\n\n"
        + f"The ledger includes USD {result['discarded_usd']} in abandoned work. "
        f"Before evaluation, {counts.get('retrain', 0)} interrupted fits restarted with their registered seeds "
        f"and {counts.get('restore', 0)} resumed from saved final states. "
        f"The number of evaluation panels repeated in full was {counts.get('resample', 0)}. "
        "Only completed panels enter the estimates.\n"
    ).encode()
    if rec.ORDER[4] in result["budget_exclusions"]:
        check(
            result["decisions"]["T8-g"] is None and result["decisions"]["T8-h"] is None,
            "Excluded long experiment scored",
        )
        note += b"\nT8-g and T8-h were not executed (budget).\n"
    old.safe(r.OUT / "analysis", {"ANALYSIS.json": rel.encode(result), "README.md": note})
    return dict(decisions=result["decisions"], uncached_upper_usd=str(total), recoveries=counts)


def main(action, revision, name=None):
    os.umask(0o077)
    if action == "packet":
        old.safe(PACKET, packet())
        return {"written": True}
    summary = verify(revision)
    if action == "verify":
        return summary
    first = old.prior_t6()
    if action == "analyze":
        return analyze(revision, first)
    if action == "select":
        return old.main("select", rec.BASE)
    r.job(name)
    if action == "public":
        return public(name, revision, first)
    a.verify_sources()
    req, g = resolve(name, first)
    bound = r.private_binding(req)
    if action == "inspect":
        return inspect(req, g, bound, current(name))[0]
    check(action in ("run", "recover", "replay"), "Unknown activity")
    rec.HERE.mkdir(parents=True, exist_ok=True)
    with (rec.HERE / (name + ".lock")).open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        i = current(name)
        if action in ("run", "recover"):
            check(
                (action == "run" and i == -1) or (action == "recover" and i >= 0),
                "Use the correct action for this run",
            )
            i += 1
            plan = start(req, bound, g, revision, first, i)
            if plan is None:
                return dict(run_id=name, executed=False, reason="not executed (budget)")
            attempt.run_attempt(req, bound, plan)
        if i == 0 and name in rec.FIRST:
            old.safe(r.OUT / name, old.replay(bound, req, g))
        else:
            old.safe(r.OUT / name, attempt.replay(req, bound, g, revision, i))
        return public(name, revision, first, published=False)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "action", choices="packet verify inspect public replay select analyze run recover".split()
    )
    ap.add_argument("revision")
    ap.add_argument("name", nargs="?")
    args = ap.parse_args()
    print(json.dumps(main(args.action, args.revision, args.name), sort_keys=True))
