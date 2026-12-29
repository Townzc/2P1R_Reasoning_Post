"""Addendum 17. Only run and recover can submit requests, after an exact independent review."""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
from contextlib import ExitStack, contextmanager
from decimal import Decimal as D
from pathlib import Path

from operations.p012 import a11_addendum16 as t8
from operations.p012 import a11_addendum17_analysis as analysis
from operations.p012 import a11_addendum17_registry as g
from operations.p012.a11_addendum15 import a, c, check, ledger, r, rel, t6

CODE = [
    Path("operations/p012/a11_addendum17" + s + ".py")
    for s in ("", "_registry", "_analysis", "_rehearsal")
] + [Path("tests/test_p012_a11_addendum17.py")]
EXTRA = ("README.md", "CPU_TESTS.json", "REHEARSAL.json")


def packet():
    t8.verify(g.BASE)
    first = g.baseline()
    rules = {
        "accepted_base": first,
        "order": g.ORDER,
        "cap_usd": int(g.CAP),
        "start_usd": str(g.OPENING),
        "seed": 17,
        "draw": g.DRAW,
        "selected_rates": g.RATE,
        "validation": False,
        "allowed_cells": ["R", "L"],
        "review": g.VERDICT,
        "deadline_exclusive": a.DEADLINE.isoformat(),
        "reserve_multiplier": str(r.MARGIN),
        "unit_prices_per_million": r.PRICES,
        "token_forecast": "Measured training input tokens. Use seed 29 greedy prefill and completion counts for each selected arm. Halve both counts on MATH and round each upward to an integer.",
        "serial": True,
        "require_published_settled_predecessors": True,
        "require_same_task_R_before_L": True,
        "insufficient_budget": "Stop without a new reservation. Do not skip or reorder jobs.",
        "recoveries_per_job": t8.rec.MAX_RECOVERIES,
        "quiet_seconds": t8.rec.QUIET,
        "bootstrap": {
            "replicates": 10000,
            "seed": 20261217,
            "method": "PCG64 linear",
            "unit": "paired question",
            "contrast": "L minus R",
            "weights": {
                "first_seed17": 0.25,
                "first_seed29": 0.25,
                "second_seed17": 0.5,
            },
        },
    }
    files = {
        k: rel.encode(v)
        for k, v in {
            "RULES.json": rules,
            "DATA.json": g.data(),
            "REQUESTS.json": [g.template(n) for n in g.ORDER],
            "FORECAST.json": g.forecast(),
            "PREDICTIONS.json": analysis.predictions(),
        }.items()
    }
    return c.freeze(
        files,
        CODE + t8.CODE + [t8.PACKET / "BINDINGS.json", *g.baseline_files()],
        protocol=t8.v1.audit_source(g.PROPOSAL, g.PROTOCOL),
        runner=g.BASE,
        review=g.VERDICT,
    )


def verify(revision):
    files = packet()
    c.verify_files(g.PACKET, files)
    c.anchored(revision, [*CODE, *(g.PACKET / k for k in (*files, *EXTRA))])
    c.git("merge-base", "--is-ancestor", g.T8, revision)
    tests = c.read(g.PACKET / "CPU_TESTS.json")
    check(
        tests["passed"] is True
        and tests["failed"] == tests["skipped"] == 0
        and tests["total"] > 0
        and tests["registration_sha256"] == c.digest(files["BINDINGS.json"]),
        "Missing or stale CPU results",
    )
    rehearsal = c.read(g.PACKET / "REHEARSAL.json")
    check(
        rehearsal["offline"] is True
        and rehearsal["analysis_replayed"] is True
        and rehearsal["paid_calls"] == 0
        and rehearsal["replayed"] == list(g.ORDER)
        and rehearsal["network_calls"] == 0
        and rehearsal["updates"] == 2304
        and rehearsal["answers"] == 7638
        and rehearsal["registration_sha256"] == c.digest(files["BINDINGS.json"])
        and rehearsal["held_after_usd"] == "0",
        "Missing or stale full rehearsal",
    )
    return {
        "revision": revision,
        "previous": g.T8,
        "order": g.ORDER,
        "cap_usd": int(g.CAP),
    }


def outstanding(db, n):
    """Serial even across failures. Only this run's one unclosed hold can survive a disconnect."""
    paid, held = t6.account.totals(db)
    rows = list(db.execute("SELECT id,paid,held FROM jobs"))
    old = [v for k, v, _ in rows if not k.startswith("a11_17_")]
    initial, t0hold = ledger.t0()
    check(
        all(v is not None for v in old)
        and initial + sum(D(v) for v in old) == g.OPENING
        and not t0hold,
        "Pre-draw balance differs",
    )
    allowed = {
        x + suffix
        for x in g.ORDER[: g.ORDER.index(n) + 1]
        for suffix in (
            "",
            "_recovery1",
            "_recovery2",
            "_interruption_1",
            "_interruption_2",
        )
    }
    for key, _, _ in rows:
        if key.startswith("a11_17_"):
            check(key in allowed, "Unexpected future job")
    active = [(k, D(h)) for k, v, h in rows if v is None]
    check(
        paid + held <= g.CAP
        and (
            not active
            and held == 0
            or len(active) == 1
            and active[0][0] in [n, n + "_recovery1", n + "_recovery2"]
            and held == active[0][1] == D(g.template(n)["reserve_usd"])
        ),
        "Unrelated outstanding reservation",
    )
    return paid, held


def predecessors(req, revision, first):
    """Revalidate public files, including retry charges, before the serialized ledger check."""
    n = req["run_id"]
    expected = g.ORDER[: g.ORDER.index(n)]
    check(req == g.template(n), "Changed forecast or registration")
    checks = {}
    for key in expected:
        result = t8.public(key, revision, first)
        check(result is not None, "Incomplete prior result")
        receipt = result["accounting"]
        checks[receipt["ledger_key"]] = D(receipt["upper_usd"])
        for history in c.read(g.OUT / key / "RECOVERY.json")["attempts"]:
            entry = history["ledger"]
            if entry["discard"] is not None:
                checks[entry["discard"]] = D(entry["discarded_usd"])
    return checks


def serial(db, n, revision, first, approval):
    """Invoked under the accepted ledger's mutex and BEGIN IMMEDIATE."""
    j = g.job(n)
    outstanding(db, n)
    previous = g.ORDER[: g.ORDER.index(n)]
    if j["cell"] == "L":
        check(g.name(j["task"], "R") in previous, "Missing paired R")
    for key in previous:
        path = g.OUT / key
        z = c.read(path / "RESULT.json")
        trace = c.read(path / "RECOVERY.json")["attempts"]
        check(
            z["run_id"] == key
            and trace[-1]["patch"] == revision
            and trace[-1]["approval"] == approval
            and z["accounting"]["ledger_key"] == trace[-1]["ledger"]["job"],
            "Missing predecessor authorization",
        )
        req = g.template(key)
        # The private record and public receipt must agree, including for a restored model.
        for plan in trace:
            t8.funds.verify_binding(db, req, plan["attempt"], plan)
        row = t8.funds.job(db, z["accounting"]["ledger_key"])
        receipt = t8.funds.prove_row(row, req, settled=True)
        check(receipt == z["accounting"], "Unsettled or foreign predecessor")


@contextmanager
def registered():
    """One process per attempt, as in T8. All changes here are local to that invocation."""
    # Retain the original start, attempt, recovery, replay and public validation paths.
    # The new registration supplies four fixed jobs, its own verdict and tighter ordering.
    with ExitStack() as stack:
        for mod, key, value in (
            (t8, "grid", g),
            (t8.funds, "grid", g),
            (r, "N", g.N),
            (r, "OUT", g.OUT),
            (t8.rec, "review", g.review),
            (t8.rec, "HERE", g.HERE),
            (t8, "predecessors", predecessors),
            (t8, "sequence", serial),
        ):
            stack.callback(setattr, mod, key, getattr(mod, key))
            setattr(mod, key, value)
        with t8.adapters():
            yield


def act(action, revision, n, first):
    """Use only the reviewed gate for a live request. Existing receipts can be replayed offline."""
    if action == "analyze":
        receipts = {k: t8.public(k, revision, first) for k in g.ORDER}
        summary = analysis.calculate(revision, receipts)
        t8.old.safe(
            g.OUT / "analysis",
            {
                "ANALYSIS.json": rel.encode(summary),
                "README.md": analysis.document(summary),
            },
        )
        return {
            "decisions": summary["decisions"],
            "uncached_upper_usd": summary["uncached_upper_usd"],
        }
    g.job(n)
    if action == "public":
        return t8.public(n, revision, first)
    check(action in ("run", "recover", "inspect", "replay"), "Unknown action")
    if action in ("run", "recover"):
        c.refresh()
    req, gate = g.resolve(n, first, revision)
    a.verify_sources()
    bound = g.binding(req)
    g.HERE.mkdir(parents=True, exist_ok=True, mode=0o700)
    check(not g.HERE.is_symlink(), "Linked private directory")
    with (g.HERE / "serial.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        i = t8.v1.current(n)
        if action == "inspect":
            return t8.v2.inspect(req, gate, bound, i)[0]
        if action != "replay":
            check(
                not (g.OUT / n).exists()
                and ((action == "run" and i == -1) or (action == "recover" and i >= 0)),
                "Already complete or incorrect attempt",
            )
            i += 1
            admission = t8.start(req, bound, gate, revision, first, i)
            check(admission is not None, "No budget admission")
            t8.execute(req, bound, admission)
        t8.old.safe(g.OUT / n, t8.attempt.replay(req, bound, gate, revision, i))
        return t8.public(n, revision, first, False)


def main(action, revision=None, name=None):
    os.umask(0o077)
    if action == "prepare":
        a.verify_sources()
        g.baseline()
        for n in g.ORDER:
            g.binding(g.template(n), prepare=True)
        return g.data()
    if action == "packet":
        t8.old.safe(g.PACKET, packet())
        return g.forecast()
    info = verify(revision)
    if action == "verify":
        return info
    first = g.baseline()
    with registered():
        return act(action, revision, name, first)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "prepare",
            "packet",
            "verify",
            "inspect",
            "run",
            "recover",
            "replay",
            "public",
            "analyze",
        ],
    )
    parser.add_argument("revision", nargs="?")
    parser.add_argument("name", nargs="?")
    args = parser.parse_args()
    print(json.dumps(main(args.action, args.revision, args.name), sort_keys=True))
