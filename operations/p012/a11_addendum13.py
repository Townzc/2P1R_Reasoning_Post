"""T6 short P only. The run action requires an accepted Addendum 13 packet."""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
from contextlib import closing, contextmanager
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

from operations.p012 import a11_addendum12_note2 as reviewed
from operations.p012 import a11_addendum13_common as c
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint

PARENT = "3e0408fb02b8de6847eef407d5b198bbf4b2c22b"
PROTOCOL = "db4974c637f6addabfd0845f5f75b18001e38221"
NOTE = "10847bf749a17ebde9d4498640a808547bfdd06b"
REVISION = "85f3785480fa0ca4d29472b0d69373839fb7bde2"
FINAL = "3d450bac8aeb553229b22d9911a57effab7a38bb"
TEXTS = (
    (PROTOCOL, "audit/claude/20261226b/P012_AMENDMENT_11_ADDENDUM_13.md"),
    (NOTE, "audit/claude/20261226h/ADDENDUM_13_NOTE_1.md"),
    (REVISION, "audit/claude/20261226i/P012_AMENDMENT_11_ADDENDUM_15.md"),
)
PACKET = c.ROOT / "amendment11_addendum13_review_v1"
OUT = c.ROOT / "amendment11_addendum13_results_v1"
NAMES = tuple(f"t6_concise_p_s{s}" for s in c.SEEDS)
OLD = tuple(
    f"t{b}_concise_{arm}_s{s}"
    for b in (3, 6)
    for arm in ("l", "r", "p")
    if (b, arm) != (6, "p")
    for s in c.SEEDS
)
CODE = [
    Path("operations/p012/a11_addendum13" + s + ".py") for s in ("", "_common", "_analysis", "_probe")
] + [Path("tests/test_p012_a11_addendum13.py")]
PLAN = reviewed.plan
rt = reviewed.rt
account = reviewed.account
original = reviewed.original
CAP = D("280")
RATE = 1.575e-4


def key(name):
    check(name in NAMES, "Only two short P requests are authorized")
    return "a11_11_" + name


def lower(parent, seed):
    name = f"t6_concise_p_s{seed}"
    key(name)
    spec = parent["spec"]
    train = parent["training"]
    check(
        parent["id"] == spec["id"] == f"t3_concise_p_s{seed}"
        and spec["seed"] == seed
        and (spec["n"], spec["epochs"], spec["expected_steps"], spec["arm"], spec["data_key"])
        == (4096, 2, 1024, "P", "concise_4096")
        and train["optimizer"]["lr"] == 4.725e-4
        and PLAN.old.RATE == RATE
        and train["optimizer"]["batch_size"] == 8,
        "Wrong T3 comparator",
    )
    req = deepcopy(parent)
    req.update(
        id=name,
        protocol=PROTOCOL,
        approval=REVISION,
        active_order=NAMES.index(name) + 1,
        matches=parent["id"],
        source_request_sha256=fingerprint(parent),
    )
    req["spec"].update(id=name, phase="T6", optional=False)
    req["training"]["optimizer"]["lr"] = RATE
    req["reservation_usd"] = str(PLAN.ceiling(req)[0] + 3)
    bounds(req)
    return req


def bounds(req):
    train, sampling = PLAN.ceiling(req)
    check(
        req["questions"] == 1000
        and req["samples_per_question"] == 1
        and req["sampling"]["max_tokens"] == 16384
        and req["training"]["optimizer"]["lr"] == RATE
        and D(req["reservation_usd"]) == train + 3
        and req["spec"]["id"] == req["id"]
        and req["spec"]["arm"] == "P"
        and req["spec"]["phase"] == "T6",
        "Wrong dose or measured hold",
    )
    return key(req["id"]), train + sampling, train + 3


def prior():
    """Recheck the reviewed source, original data and all old comparison cells from their own releases."""
    initial, roster, cards = reviewed.verify_release(PARENT)
    legacy = PLAN.before(initial), roster, cards
    verdict = json.loads(c.git("show", REVISION + ":audit/claude/20261226i/VERDICT_T3_COMPLETE.json"))
    c.check_verdict(verdict, FINAL)
    c.anchored(FINAL, [PLAN.RESULTS / "analysis/ANALYSIS.json"])
    history = {}
    for name in OLD:
        stats, revision = rt.prior_runtime.cell(name, legacy, PLAN.V2)
        history[name] = dict(
            revision=revision, request_sha256=fingerprint(legacy[0][name]), correct=stats["correct"]
        )
    jobs = {
        n: lower(legacy[0][n.replace("t6_", "t3_", 1)], s) for n, s in zip(NAMES, c.SEEDS, strict=True)
    }
    return jobs, roster, cards, history


def packets(jobset):
    jobs, roster, cards, history = jobset
    items = roster["concise_4096"]
    check(
        len(items) == len({x["uid"] for x in items}) == 4096 and len(cards) == 1000, "Invalid input rows"
    )
    order = {name: rt.runner.fit.order(req["spec"]) for name, req in jobs.items()}
    for name, indices in order.items():
        check(
            all(sorted(indices[i : i + 4096]) == list(range(4096)) for i in (0, 4096))
            and len(indices) == 8192
            and fingerprint(indices) == jobs[name]["training"]["order_sha256"],
            "Training order drift",
        )
    data = dict(
        source=history,
        training_rows=4096,
        epochs=2,
        learning_rate=RATE,
        roster=items,
        order=order,
        evaluation=cards,
        question_order_sha256=fingerprint(cards),
    )
    policy = dict(
        registered=list(NAMES),
        parallel=True,
        steps=1024,
        base_rate=4.725e-4,
        rate=RATE,
        prior=history,
        prior_analysis=FINAL,
        prior_verdict=REVISION,
        cancelled=["T7"],
        cap_usd=280,
        hold="Training plus USD 3. Every additional wave is covered before submission.",
        interruption_factor=1.5,
        stop_before_pst="2027-01-04",
        next="T8 after both outcomes and its own acceptance",
    )
    prediction = {
        "T6-f": dict(
            confidence_pct=45,
            primary="Mean P minus R across both seeds at 1.575e-4 is at least 3 percentage points.",
            missing_seed="No decision",
            unit="paired test question",
            bootstrap=10000,
            seed=20261217,
        )
    }
    files = {
        n + ".json": encode(v)
        for n, v in (("REQUESTS", jobs), ("DATA", data), ("ORDER", policy), ("PREDICTIONS", prediction))
    }
    return c.freeze(
        files,
        CODE + [PLAN.PACKET / "BINDINGS.json", Path("operations/p012/a11_addendum9_analysis.py")],
        parent=PARENT,
        protocols=[c.source(*x) for x in TEXTS],
        review="VERDICT_ADDENDUM13.json",
    )


def verify(release):
    j = prior()
    files = packets(j)
    c.verify_files(PACKET, files)
    c.anchored(
        release, [*CODE, *(PACKET / k for k in files), "operations/p012/a11_addendum9_analysis.py"]
    )
    c.git("merge-base", "--is-ancestor", FINAL, release)
    return j


@contextmanager
def registered(req, jobs):
    """Per-process adapter. Only the two reviewed IDs extend the low-rate and wave registries."""
    name = req["id"]
    key(name)
    check(tuple(jobs) == NAMES and req == jobs[name], "Unknown or changed T6 extension")
    prev, old = account.plan, rt.prior_runtime.plan
    check(prev is PLAN and old is PLAN.old, "Nested registry")
    # The backend reads bounds and TAIL for coverage. lower_compute reads only the two ID sets.
    # Restore both bindings before any public recheck. No changes to the shared admissions library.
    account.plan = SimpleNamespace(bounds=bounds, TAIL=NAMES)
    rt.prior_runtime.plan = SimpleNamespace(T6_FIXED=NAMES, T6_IF=(), RATE=RATE)
    try:
        yield
    finally:
        account.plan, rt.prior_runtime.plan = prev, old


def gate(name, release, req, proof=None):
    key(name)
    return dict(
        id=name,
        release=release,
        review=c.approval(13, release, record=proof),
        request_sha256=fingerprint(req),
        parent=PARENT,
        comparison_analysis=FINAL,
        limit_usd="280",
    )


def decline(name, req, item):
    _, _, hold = bounds(req)
    paid = D(item["settled_usd"])
    held = D(item["outstanding_usd"])
    check(
        name == item["id"] == req["id"]
        and item["request_sha256"] == fingerprint(req)
        and 0 <= paid <= paid + held <= CAP < paid + hold
        and D(item["reserve_usd"]) == hold
        and item["reason"] == "not executed (budget)"
        and D(item["limit_usd"]) == CAP,
        "Invalid exclusion",
    )
    return item


def admit(req, jobs, g):
    name = req["id"]
    identifier, maximum, hold = bounds(req)
    with reviewed.serial():
        check(g == gate(name, g["release"], req) and jobs[name] == req, "Authorization changed")
        reviewed.io.rate_check()
        s = account.snapshot(CAP)
        prior_jobs = {k: (D(h), p) for k, h, p in s["jobs"]}
        for earlier in NAMES[: NAMES.index(name)]:
            if key(earlier) not in prior_jobs:
                item = c.read(OUT / "exclusions" / (earlier + ".json"))
                decline(earlier, jobs[earlier], item)
            else:
                check(prior_jobs[key(earlier)][0] == bounds(jobs[earlier])[2], "Earlier hold changed")
        dest = OUT / "exclusions" / (name + ".json")
        check(not dest.exists() and not (OUT / name / "RESULT.json").exists(), "Closed request")
        if identifier in prior_jobs:
            check(prior_jobs[identifier] == (hold, None), "Already settled or changed reservation")
            with closing(rt.backend.readonly(reviewed.io.ledger.ROOT / "admissions.sqlite")) as db:
                account.binding(db, identifier, CAP, fingerprint(req))
            check(rt.backend.lineage(name)[1], "Missing journal requires investigation")
            return
        paid, held = D(s["uncached_completed_and_t0_usd"]), D(s["reserved_usd"])
        decision = reviewed.decision(paid, held, hold, CAP)
        if decision == "excluded":
            item = decline(
                name,
                req,
                dict(
                    id=name,
                    request_sha256=fingerprint(req),
                    settled_usd=str(paid),
                    outstanding_usd=str(held),
                    reserve_usd=str(hold),
                    limit_usd="280",
                    reason="not executed (budget)",
                    gate=g,
                ),
            )
            original.publishable(dest.parent, {dest.name: encode(item)})
            raise rt.d.Stop("Insufficient remaining budget")
        check(decision == "admit", "Wait for settlement before trying this reservation")
        check(not rt.backend.lineage(name)[1], "Unreserved journal")
        account.reserve(identifier, maximum, hold, CAP, fingerprint(req))


def execute_fit(bundle, req, jobs, release, *, live=False, recover=False, g=None):
    check(not live or g == gate(req["id"], release, req), "Missing approval")
    parent = rt.runner.plans(bundle)[req["matches"]]
    # plans uses the original six-cell reserve convention. Restore the published P request.
    parent["reservation_usd"] = parent["forecast_usd"]
    check(req == lower(parent, req["spec"]["seed"]), "Different local training inputs")
    name = req["id"]
    with registered(req, jobs):
        with rt.backend.journal(
            name,
            dict(request=req, execution_commit=release),
            bundle,
            cap=CAP,
            live=live,
            recover=recover,
            admit=(lambda: admit(req, jobs, g)) if live else None,
        ) as journal:
            result, trace, obs, recovery = rt.compute(journal, req, bundle, release, release, cap=CAP)
        result["admission"] = account.settle(req, D(result["uncached_upper_usd"]), live, CAP)
    result.update(order_sha256=fingerprint(jobs), limit_usd="280")
    return {
        "REQUEST.json": encode(req),
        "TRAINING.jsonl": original.data.lines(trace),
        "OBSERVATIONS.jsonl": original.data.lines(obs),
        "RECOVERY.json": encode(recovery),
        "RESULT.json": encode(result),
    }


def cell(name, jobset, release, *, published=True):
    key(name)
    jobs, roster, cards, _ = jobset
    path = OUT / name
    req = jobs[name]
    members = [
        "REQUEST.json",
        "GATE.json",
        "TRAINING.jsonl",
        "OBSERVATIONS.jsonl",
        "RECOVERY.json",
        "RESULT.json",
    ]
    rev = c.published(path / "RESULT.json", [path / k for k in members[:-1]]) if published else None
    if rev:
        c.git("merge-base", "--is-ancestor", release, rev)
    g = c.read(path / "GATE.json")
    z = c.read(path / "RESULT.json")
    check(
        g == gate(name, release, req, g["review"]) and c.read(path / "REQUEST.json") == req,
        "Request or approval drift",
    )
    tr = rt.public.rows(path / "TRAINING.jsonl")
    obs = rt.public.rows(path / "OBSERVATIONS.jsonl")
    training = rt.checked_training(req, tr, roster["concise_4096"])
    stats, sample = rt.runner.verify_eval(req, obs, cards)
    check(
        z["id"] == name
        and z["execution_commit"] == release
        and z["review"] == "pending"
        and D(z["limit_usd"]) == CAP
        and z["order_sha256"] == fingerprint(jobs)
        and z["request_sha256"] == fingerprint(req)
        and z["trace_sha256"] == fingerprint(tr)
        and z["steps"] == len(tr) == 1024
        and z["observations_sha256"] == fingerprint(obs)
        and z["summary"] == stats
        and re.fullmatch("[a-f0-9]{64}", z["adapter_sha256"])
        and D(z["train_uncached_upper_usd"]) == training
        and D(z["sampling_uncached_upper_usd"]) == sample
        and D(z["uncached_upper_usd"]) == training + sample,
        "Invalid result or usage",
    )
    with registered(req, jobs):
        account.verify(req, z["admission"], training + sample, CAP)
    rt.verify_history(req, tr, obs, c.read(path / "RECOVERY.json"), z, CAP)
    return stats, rev


def execute(action, release, name=None, recover=False):
    jobset = verify(release)
    if action == "verify":
        return dict(verified=True, names=list(jobset[0]))
    if action == "analyze":
        from operations.p012 import a11_addendum13_analysis as analysis

        return analysis.publish(jobset, release)
    key(name)
    jobs = jobset[0]
    req = jobs[name]
    if action == "public":
        return cell(name, jobset, release)
    check(action in ("run", "replay") and (not recover or action == "run"), "Invalid action")
    live = action == "run"
    folder = OUT / name
    if live:
        check(not (folder / "RESULT.json").exists(), "No repeat execution")
        c.refresh()
        g = gate(name, release, req)
    bundle = original.data.build()
    original.check_execution(bundle, PLAN.old.patch.ORIGINAL)
    if live:
        result = execute_fit(bundle, req, jobs, release, live=True, recover=recover, g=g)
        replay = execute_fit(bundle, req, jobs, release)
        check(result == replay, "Live and offline receipts differ")
        original.publishable(folder, {**replay, "GATE.json": encode(g)})
    else:
        original.data.check_files(folder, execute_fit(bundle, req, jobs, release))
    return cell(name, jobset, release, published=False)[0]


if __name__ == "__main__":
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("verify", "run", "replay", "public", "analyze"))
    p.add_argument("release")
    p.add_argument("name", nargs="?", choices=NAMES)
    p.add_argument("--recover", action="store_true")
    a = p.parse_args()
    print(json.dumps(execute(a.action, a.release, a.name, a.recover), sort_keys=True))
