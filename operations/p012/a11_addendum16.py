"""Addendum 16. The original four cells retain their original registration and recovery history."""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
from contextlib import ExitStack, closing, contextmanager
from decimal import Decimal as D
from pathlib import Path

from operations.p012 import a11_addendum15 as old
from operations.p012 import a11_addendum15_continuation as attempt
from operations.p012 import a11_addendum15_followup as v2
from operations.p012 import a11_addendum15_receipts as rec
from operations.p012 import a11_addendum15_recovery as v1
from operations.p012 import a11_addendum15_windows as windows
from operations.p012 import a11_addendum16_analysis as analysis
from operations.p012 import a11_addendum16_limits as funds
from operations.p012 import a11_addendum16_registry as grid
from operations.p012.a11_addendum15 import a, c, check, ledger, r, rel, t6

DRAFT = "32170ba64674c7de6d246f7565872c4ac772ecac"
PACKET = c.ROOT / "amendment11_addendum16_review_v1"
CODE = [
    Path("operations/p012/a11_addendum16" + k + ".py")
    for k in ("", "_registry", "_analysis", "_limits")
] + [Path("tests/test_p012_a11_addendum16.py")]


def packet():
    # The earlier draft is bound as a code dependency. Only the new target can authorize payment.
    v2.verify(DRAFT)
    policy = dict(
        original=rec.BASE,
        stage1_patch=windows.PATCH1,
        stage1_proof=windows.APPROVAL1,
        included_note3_source=DRAFT,
        cap_usd=int(grid.CAP),
        reserve_multiplier="1.5",
        limit_per_active_run="hold only",
        max_recoveries=rec.MAX_RECOVERIES,
        quiet_seconds=rec.QUIET,
        first_call_windows=["fit", "load", "panel"],
        target_file="VERDICT_ADDENDUM15.json",
        stage1=list(grid.FIRST),
        confirmation=list(grid.CONFIRM),
        deferred_long=grid.LONG,
        long_admission_enabled=False,
        cancelled=["T7"],
        deadline_exclusive=a.DEADLINE.isoformat(),
        unit_prices_per_million=r.PRICES,
        expansion=dict(
            arm="R",
            seed=17,
            rates=list(grid.EXTRA),
            maximum_additions_per_task=2,
            criterion="Twice the pass 16 loss is strictly below pass 2 loss. Weight each pass by target tokens.",
            gsm8k_first_extension="unconditional",
            math_first_extension="conditional",
            both_second_extensions="conditional",
            accuracy_used=False,
        ),
        selection="Complete eligible grid, maximize holdout500 at seed 17. Ties choose the lowest rate.",
        sequence=[
            "GSM8K and MATH may expand independently after the preceding R receipt.",
            "Confirm in registered order after all triggered extensions and the first four are public.",
            "A previous confirmation may be running under its isolated hold.",
            "Wait for the owner to decide on long R after checking credit. This runner cannot launch it.",
        ],
    )
    files = {
        "RULES.json": rel.encode(policy),
        "REQUESTS.json": rel.encode([grid.template(n) for n in grid.plan()]),
        "PREDICTIONS.json": rel.encode(analysis.predictions()),
        "ORIGINAL_PREDICTIONS.json": (r.REVIEW / "PREDICTIONS.json").read_bytes(),
    }
    return c.freeze(
        files,
        CODE + v2.CODE + [v2.PACKET / "BINDINGS.json", v2.PACKET / "RULES.json"],
        protocol=v1.audit_source(grid.PROPOSAL, grid.TEXT),
        notes=v1.audit_source(v2.NOTE, v2.SOURCE),
        review="VERDICT_ADDENDUM15.json",
        original=rec.BASE,
        recovery_v1=windows.PATCH1,
        draft=DRAFT,
    )


def verify(revision):
    files = packet()
    c.verify_files(PACKET, files)
    c.anchored(
        revision,
        [*CODE, *(PACKET / k for k in [*files, "README.md", "CPU_TESTS.json"])],
    )
    c.git("merge-base", "--is-ancestor", DRAFT, revision)
    return dict(
        revision=revision,
        cap_usd=int(grid.CAP),
        original=rec.BASE,
        confirmation=grid.CONFIRM,
    )


@contextmanager
def adapters():
    """One process per job. Restore all module bindings even on disconnection."""
    original = old.base_request

    def metadata(bound, gate):
        raw = original(bound, gate)
        if bound["job"]["run_id"] not in grid.FIRST:
            raw.update(
                authority=grid.PROPOSAL,
                prediction_commit=grid.PROPOSAL,
                forecast=dict(raw["forecast"], cap_usd=int(grid.CAP)),
            )
        return raw

    with ExitStack() as stack:
        for module, name, replacement in [
            (r, "job", grid.job),
            (old, "base_request", metadata),
            (attempt, "funds", funds),
            (v2, "funds", funds),
        ]:
            stack.callback(setattr, module, name, getattr(module, name))
            setattr(module, name, replacement)
        yield


def execute(req, bound, plan):
    """The T8 renderer checks registered rates. Give it the expanded R list only inside execution."""
    check(
        req["stage"] in (3, 4)
        and req["run_id"] != grid.LONG
        and req["learning_rate"] in req["allowed_rates"]
        and req["learning_rate"] in grid.rates(req["cell"]),
        "Ineligible request",
    )
    previous = r.candidates
    try:
        r.candidates = grid.rates
        attempt.run_attempt(req, bound, plan)
    finally:
        r.candidates = previous


def required(revision):
    return [
        *grid.FIRST,
        *(step["run_id"] for t in r.TASKS for step in grid.chain(t, revision)[1:]),
    ]


def public(n, revision, first, published=True):
    if n in grid.FIRST:
        return v2.public(n, revision, first, published)
    check(n != grid.LONG, "No owner decision on long R")
    path = old.exclusion(n)
    root = r.OUT / n
    if path.exists():
        check(n in grid.CONFIRM and not root.exists(), "Unexpected budget exclusion")
        obj = c.read(path)
        req, g = grid.resolve(n, first, revision, obj["approval"])
        v2.shortfall(obj, req, g, revision)
        if published:
            c.git("merge-base", "--is-ancestor", revision, c.published(path))
        return None
    z = c.read(root / "RESULT.json")
    gate = c.read(root / "GATE.json")
    req, g = grid.resolve(n, first, revision, gate["review"])
    check(gate == g and c.read(root / "REQUEST.json") == req, "Registration changed")
    funds.validate_extended(req, z, root)
    side = v2.validate_history(req, revision, g, z, root)
    details = c.read(root / "RECOVERY.json")["attempts"]
    for p in details:
        money = p["ledger"]
        check(
            p["approval"] == g["review"]
            and D(money["covered_usd"]) == D(req["reserve_usd"])
            and D(money["held_after_usd"]) >= D(req["reserve_usd"]),
            "Changed per-job envelope",
        )
    last = details[-1]["ledger"]
    bill = z["accounting"]
    check(
        last["job"] == bill["ledger_key"] and z["run_id"] == n, "Wrong final ledger key"
    )
    opening = next(p for p in reversed(details) if p["action"] in ("new", "retrain"))
    check(
        D(opening["ledger"]["settled_after_usd"]) == D(bill["prior_paid_usd"])
        and D(opening["ledger"]["held_after_usd"])
        == D(bill["prior_reserved_usd"]) + D(req["reserve_usd"]),
        "Opening receipt mismatch",
    )
    if published:
        rev = c.published(
            root / "RESULT.json", [root / k for k in [*z["files_sha256"], *side]]
        )
        c.git("merge-base", "--is-ancestor", revision, rev)
    return z


def predecessors(req, revision, first):
    names = (
        required(revision)
        if req["stage"] == 3
        else [
            v["run_id"]
            for v in grid.chain(req["task"], revision, before=req["learning_rate"])
        ]
    )
    checks = {}
    for key in names:
        z = public(key, revision, first)
        check(z is not None, "Missing prerequisite")
        receipt = z["accounting"]
        checks[receipt.get("ledger_key", key)] = D(receipt["upper_usd"])
        if "recovery_sha256" in z:
            for p in c.read(r.OUT / key / "RECOVERY.json")["attempts"]:
                if (discard := p["ledger"]["discard"]) is not None:
                    checks[discard] = D(p["ledger"]["discarded_usd"])
    return checks


def sequence(db, n, revision, first, approval):
    if n not in grid.CONFIRM:
        return
    for key in grid.CONFIRM[: grid.CONFIRM.index(n)]:
        if old.exclusion(key).exists():
            check(public(key, revision, first) is None, "Unverified exclusion")
            continue
        req, gate = grid.resolve(key, first, revision, approval)
        prior = rec.folder(key, 0) / "ATTEMPT.json"
        plan = c.read(prior)
        funds.verify_binding(db, req, 0, plan)
        check(
            plan["action"] == "new"
            and plan["patch"] == revision
            and plan["registration"] == gate
            and plan["approval"] == approval,
            "Invalid confirmation predecessor",
        )
        row = funds.job(db, key)
        funds.prove_row(row, req, settled=row[8] is not None)


def start(req, bound, g, revision, first, i):
    rec.validate_number(i)
    n = req["run_id"]
    check(
        n not in grid.FIRST and n != grid.LONG and req["stage"] in (3, 4),
        "Ineligible new job",
    )
    root = rec.folder(n, i)
    check(
        not root.exists()
        and not old.exclusion(n).exists()
        and not (r.OUT / n).exists(),
        "Duplicate job",
    )
    c.refresh()
    approval = rec.review(revision)
    check(
        approval == g["review"]
        and (req, g) == grid.resolve(n, first, revision, approval),
        "Authorization changed",
    )
    earlier = predecessors(req, revision, first)
    fault = prev = meta = raw = None
    if i:
        fault, prev, meta, raw = v2.inspect(req, g, bound, i - 1)
    action = fault["action"] if i else "new"
    sources = windows.next_sources(
        prev, i, action, fault["phase"] if i else None, list(bound["evaluations"])
    )
    with t6.reviewed.serial(), closing(ledger.connect()) as db:
        check(rec.review(revision) == approval, "Changed verdict")
        v1.ledger_check(db, earlier)
        sequence(db, n, revision, first, approval)
        check(
            ledger.now() < a.DEADLINE and ledger.prices(a.M4) == r.PRICES,
            "Time or price changed",
        )
        budget = None
        if not i:
            check(
                not db.execute("SELECT 1 FROM jobs WHERE id=?", (n,)).fetchone(),
                "Existing admission",
            )
            budget = funds.context(req, *t6.account.totals(db))
            if budget["decision"] == "exclude":
                item = dict(
                    run_id=n,
                    patch=revision,
                    approval=approval,
                    registration=g,
                    budget=budget,
                    reason="not executed (budget)",
                )
                v2.shortfall(item, req, g, revision)
                target = old.exclusion(n)
                old.safe(target.parent, {target.name: rel.encode(item)})
                return None
            check(budget["decision"] == "admit", "Wait for capacity")
        else:
            funds.verify_binding(db, req, i - 1, prev)
            windows.approved(prev, revision)
            check(
                rec.local_snapshot(rec.folder(n, i - 1)) == meta["source"],
                "Previous attempt changed",
            )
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
    records = {
        n: public(n, revision, first) for n in [*required(revision), *grid.CONFIRM]
    }
    result = analysis.calculate(revision, records)
    result["budget_exclusions"] = {
        n: a.sha256_file(old.exclusion(n)) for n, z in records.items() if z is None
    }
    for n in result["not_triggered"]:
        check(
            not (r.OUT / n).exists() and not old.exclusion(n).exists(),
            "Unexpected untriggered outcome",
        )
    old.safe(
        r.OUT / "analysis",
        {"ANALYSIS.json": rel.encode(result), "README.md": analysis.document(result)},
    )
    return dict(
        decisions=result["decisions"], uncached_upper_usd=result["uncached_upper_usd"]
    )


def main(action, revision, name=None):
    os.umask(0o077)
    if action == "packet":
        old.safe(PACKET, packet())
        return {"written": True}
    summary = verify(revision)
    if action == "verify":
        return summary
    first = old.prior_t6()
    if action == "select":
        return {n: grid.select(n, revision)[1] for n in grid.CONFIRM}
    if action == "analyze":
        with adapters():
            return analyze(revision, first)
    grid.job(name)
    check(name != grid.LONG, "Separate decision required for long R")
    if action in ("run", "recover", "replay"):
        rec.HERE.mkdir(mode=0o700, parents=True, exist_ok=True)
        check(not rec.HERE.is_symlink(), "Linked lock directory")
    if name in grid.FIRST:
        check(
            action in ("inspect", "recover", "replay", "public"), "No new stage 1 run"
        )
        if action == "public":
            return v2.public(name, revision, first)
        return original_action(name, action, revision, first)
    with adapters():
        if action == "public":
            return public(name, revision, first)
        a.verify_sources()
        req, g = grid.resolve(name, first, revision)
        bound = grid.binding(req)
        if action == "inspect":
            return v2.inspect(req, g, bound, v1.current(name))[0]
        check(action in ("run", "recover", "replay"), "Unknown action")
        with (rec.HERE / (name + ".lock")).open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            i = v1.current(name)
            if action != "replay":
                check(
                    (action == "run" and i == -1) or (action == "recover" and i >= 0),
                    "Check attempt number",
                )
                i += 1
                plan = start(req, bound, g, revision, first, i)
                if plan is None:
                    return dict(
                        run_id=name, executed=False, reason="not executed (budget)"
                    )
                execute(req, bound, plan)
            old.safe(r.OUT / name, attempt.replay(req, bound, g, revision, i))
            return public(name, revision, first, False)


def original_action(name, action, revision, first):
    """The original stage-1 recoveries use the unchanged USD 280 ledger checks."""
    a.verify_sources()
    req, g = v1.resolve(name, first)
    bound = r.private_binding(req)
    i = v1.current(name)
    if action == "inspect":
        return v2.inspect(req, g, bound, i)[0]
    with (rec.HERE / (name + ".lock")).open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(i == v1.current(name) and i >= 0, "Original attempt changed")
        if action == "recover":
            i += 1
            plan = v2.start(req, bound, g, revision, first, i)
            attempt.run_attempt(req, bound, plan)
        if i == 0:
            files = old.replay(bound, req, g)
        elif c.read(rec.folder(name, i) / "ATTEMPT.json")["patch"] == windows.PATCH1:
            files = v1.attempt.replay(req, bound, g, windows.PATCH1, i)
        else:
            files = attempt.replay(req, bound, g, revision, i)
        old.safe(r.OUT / name, files)
        return v2.public(name, revision, first, False)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices="packet verify inspect public replay select analyze run recover".split(),
    )
    parser.add_argument("revision")
    parser.add_argument("name", nargs="?")
    args = parser.parse_args()
    print(json.dumps(main(args.action, args.revision, args.name), sort_keys=True))
