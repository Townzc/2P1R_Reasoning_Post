"""Reviewed Note 2 entry. Only 'run' can train or sample. 'reconcile' uses two read-only billing commands."""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
from contextlib import closing, contextmanager
from decimal import Decimal as D

from operations.p012 import a11_addendum12 as v2
from operations.p012 import a11_addendum12_note2_bill as bill
from operations.p012 import a11_addendum12_note2_descriptive as description
from operations.p012 import a11_addendum12_note2_ledger as account
from operations.p012 import a11_addendum12_note2_plan as plan
from operations.p012 import a11_addendum12_note2_runtime as rt
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint

original, io, verify_release = v2.original, v2.io, plan.verify_release


@contextmanager
def serial():
    v2.PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (v2.PRIVATE / "admission.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def reconcile(release):
    """Freeze one matched set after review. Repeated reads return the identical receipt."""
    plan.review(release)
    with serial():
        if bill.PRIVATE.exists():
            local = rt.public.read(bill.PRIVATE)
            check(
                local["release"] == release and fingerprint(local["totals"]) == local["totals_sha256"],
                "Cannot replace the activated reconciliation",
            )
            record = local["totals"]
        else:
            check(not bill.PUBLIC.exists(), "Recover the original local receipt before continuing")
            record, local = bill.collect(io.ledger.now())
            local.update(release=release, totals=record)
            original.publishable(bill.PRIVATE.parent, {bill.PRIVATE.name: encode(local)})
        original.publishable(bill.PUBLIC.parent, {bill.PUBLIC.name: encode(record)})
        return record


def exclusions(requests, cap):
    records = {}
    for p in plan.EXCLUSIONS.glob("*.json"):
        check(p.stem in requests and not p.is_symlink(), "Unexpected exclusion")
        records[p.stem] = plan.validate_decline(p.stem, rt.public.read(p), requests, cap)
    return records


def prior(name, jobset, release):
    check(name in plan.ORDER[6:], "Initial six have their own release")
    note = plan.review(release)
    policy = plan.policy(release, private=True)
    scores, sources = {}, {}
    for prev in plan.ORDER[:6]:
        scores[prev], sources[prev] = rt.cell(prev, jobset, release)
    gate = dict(
        id=name, release=release, note2_review=note, policy=policy, conditional=None, first_six=sources
    )
    gate.update(v2.authorize(plan.V2, sources["t3_thinking_l_s17"]))
    if plan.ORDER.index(name) >= 15:
        ref = "t3_thinking_r_s17"
        declined = exclusions(jobset[0], D(policy["limit_usd"]))
        if ref in declined:
            gate["trigger_exclusion"] = declined[ref]
        else:
            scores[ref], gate["thinking_r_s17"] = rt.cell(ref, jobset, release)
        gate["conditional"] = plan.old.available_condition(scores)
        check(name not in plan.T6_IF or gate["conditional"]["triggered"], "T6 thinking pair not triggered")
    return gate


def authorized_order(name, decision, accounts, requests, declined, cap):
    check(
        name in plan.ORDER[6:] and all("a11_11_" + k not in accounts for k in declined),
        "Invalid new request or simultaneous exclusion and admission",
    )
    for k, row in declined.items():
        plan.validate_decline(k, row, requests, cap)
    first, second = plan.T6_IF
    if first in declined:
        check(
            name != second and "a11_11_" + second not in accounts and second not in declined,
            "Omit the paired T6 L when its R was excluded",
        )
    for earlier in v2.predecessors(name, decision):
        if earlier == second and first in declined:
            continue
        key = "a11_11_" + earlier
        if key in accounts:
            held, paid = accounts[key]
            check(D(held) == plan.bounds(requests[earlier])[2], "Earlier hold mismatch")
            if earlier in plan.ORDER[:6] or (earlier == "t3_thinking_r_s17" and decision is not None):
                check(paid is not None, "Required predecessor has not settled")
        else:
            check(earlier in declined, "Earlier cell not yet admitted")


def decision(paid, held, reserve, cap):
    check(0 <= paid and 0 <= held and 0 < reserve and paid + held <= cap <= 288, "Invalid budget")
    if paid + reserve > cap:
        return "excluded"
    return "wait" if paid + held + reserve > cap else "admit"


def admit(name, jobset, gate, recover, *, exclusion_only=False):
    requests = jobset[0]
    req = requests[name]
    cap = D(gate["policy"]["limit_usd"])
    with serial():
        check(
            gate["id"] == name
            and plan.policy(gate["release"], private=True) == gate["policy"]
            and plan.review(gate["release"]) == gate["note2_review"],
            "Approval or billing decision changed",
        )
        io.rate_check()
        state = account.snapshot(cap)
        accounts = {k: (h, p) for k, h, p in state["jobs"]}
        declined = exclusions(requests, cap)
        authorized_order(name, gate["conditional"], accounts, requests, declined, cap)
        key, forecast, reserve = plan.bounds(req)
        digest = fingerprint(req)
        if key in accounts:
            held, paid = accounts[key]
            check(not exclusion_only and paid is None and D(held) == reserve, "Closed or changed admission")
            with closing(rt.backend.readonly(io.ledger.ROOT / "admissions.sqlite")) as db:
                account.binding(db, key, cap, digest)
            check(
                (io.WORK / (name + ".sqlite")).is_file(), "Empty retained reservation needs reconciliation"
            )
            return
        check(not recover and name not in declined and not rt.backend.lineage(name)[1], "Already attempted")
        paid, held = D(state["uncached_completed_and_t0_usd"]), D(state["reserved_usd"])
        status = decision(paid, held, reserve, cap)
        if status == "excluded":
            item = dict(
                id=name,
                settled_usd=str(paid),
                reserve_usd=str(reserve),
                limit_usd=str(cap),
                request_sha256=digest,
                reason="insufficient remaining budget",
                outstanding_usd=str(held),
                as_of=state["time"],
            )
            plan.validate_decline(name, item, requests, cap)
            original.publishable(plan.EXCLUSIONS, {name + ".json": encode(item)})
            if exclusion_only:
                return item
            raise rt.d.Stop("Budget exclusion recorded. No service request")
        check(not exclusion_only, "Cannot permanently omit an affordable request")
        check(status == "admit", "Wait for outstanding holds")
        account.reserve(key, forecast, reserve, cap, digest)


def analyze(jobset, release, *, include_t6=True):
    policy = plan.policy(release)
    declined = exclusions(jobset[0], D(policy["limit_usd"]))
    rows, descriptions, sources, skips = {}, {}, {}, {}
    total = D(0)
    for name in plan.ORDER:
        if name.startswith("t6_") and not include_t6:
            continue
        folder = rt.destination(name)
        reason = None
        if name in plan.T6_IF:
            trigger = plan.old.available_condition(rows)
            if trigger["triggered"] is not True:
                reason = dict(
                    reason="not triggered" if trigger["triggered"] is False else "trigger unavailable",
                    missing=trigger.get("missing", []),
                )
            elif name == plan.T6_IF[1] and plan.T6_IF[0] in declined:
                reason = dict(reason="not executed (budget for paired R)", depends_on=plan.T6_IF[0])
        if name in declined:
            check(reason is None, "Duplicate reason for omission")
            reason = declined[name]
            original.at_release(
                v2.GIT("rev-parse", v2.ORIGIN).decode().strip(), [plan.EXCLUSIONS / (name + ".json")]
            )
        if reason is not None:
            check(
                not any(
                    (folder / f).exists() for f in ("RESULT.json", "OBSERVATIONS.jsonl", "TRAINING.jsonl")
                ),
                "Excluded cell has results",
            )
            skips[name] = reason
            continue
        check((folder / "RESULT.json").is_file(), "Missing result without an exclusion for " + name)
        rows[name], sources[name] = rt.cell(name, jobset, release)
        receipt = rt.public.read(folder / "RESULT.json")
        total += D(
            receipt.get("total_including_interruptions_uncached_upper_usd", receipt["uncached_upper_usd"])
        )
        if name.startswith("t3_"):
            descriptions[name] = description.verify(name, jobset, release, published=True)["summary"]
    out = dict(
        review="pending",
        release=release,
        policy=policy,
        source_revisions=sources,
        results=rows,
        t3=v2.analysis.t3(rows, descriptions),
        descriptive=descriptions,
        cells_uncached_upper_usd=str(total),
        skipped=skips,
    )
    if include_t6:
        out["t6"] = plan.old.decisions(rows)
    return out


ACTIONS = ("verify", "reconcile", "run", "replay", "exclude", "analyze", "analyze-t3")


def execute(action, release, name=None, *, recover=False):
    check(action in ACTIONS, "Unknown action")
    jobset = verify_release(release)
    if action == "verify":
        versions = {}
        for k in plan.ORDER:
            if (rt.destination(k) / "RESULT.json").is_file():
                _, versions[k] = rt.cell(k, jobset, release)
        return dict(verified=True, requests=len(jobset[0]), published=versions)
    if action == "reconcile":
        return reconcile(release)
    if action.startswith("analyze"):
        doc = analyze(jobset, release, include_t6=action == "analyze")
        folder = plan.RESULTS / ("analysis" if action == "analyze" else "t3_analysis")
        original.publishable(
            folder, {"ANALYSIS.json": encode(doc), "README.md": v2.analysis.summary(doc).encode()}
        )
        return dict(verified=True, results=len(doc["results"]), review="pending")
    check(name in plan.ORDER, "Cell not in frozen request inventory")
    folder = rt.destination(name)
    if action == "exclude":
        return admit(name, jobset, prior(name, jobset, release), False, exclusion_only=True)
    if action == "replay" and (folder / "RESULT.json").is_file():
        version = rt.public.read(folder / "RESULT.json")["execution_commit"]
        if version == plan.V2:
            recovery = rt.public.read(folder / "RECOVERY.json")
            return v2.execute(
                "replay", plan.V2, name, recover=bool(recovery["count"]), origin=recovery["plan_commit"]
            )
        if version in plan.old.ACCEPTED_OLD:
            check(name in plan.ORDER[:6], "Invalid initial result")
            if version == plan.old.patch.ORIGINAL:
                return original.execute("replay", name, version)
            recovery = rt.public.read(folder / "RECOVERY.json")
            return plan.old.patch.execute(
                "replay",
                name,
                version,
                recover=bool(recovery["interruption"]),
                plan_commit=recovery["plan_commit"],
            )
    check(name in plan.ORDER[6:], "Use the original first-six entry for a legacy journal")
    frozen = original.data.build()
    original.check_execution(frozen, plan.old.patch.ORIGINAL)
    req = jobset[0][name]
    if action == "run":
        check(not (folder / "RESULT.json").exists(), "Existing result cannot be submitted again")
        gate = prior(name, jobset, release)
        live = rt.run(
            frozen,
            req,
            release,
            policy=gate["policy"],
            live=True,
            recover=recover,
            admit=lambda: admit(name, jobset, gate, recover),
        )
        replay = rt.run(frozen, req, release, policy=gate["policy"])
        check(replay == live, "Replay differs from live output")
        replay["GATE.json"] = encode(gate)
        original.publishable(folder, replay)
    else:
        replay = rt.run(frozen, req, release, policy=plan.policy(release))
        original.data.check_files(folder, replay)
    stats, _ = rt.cell(name, jobset, release, published=False)
    return dict(verified=True, id=name, summary=stats)


if __name__ == "__main__":
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=ACTIONS)
    cli.add_argument("--cell")
    cli.add_argument("--release", required=True)
    cli.add_argument("--recover", action="store_true")
    args = cli.parse_args()
    print(json.dumps(execute(args.action, args.release, args.cell, recover=args.recover)))
