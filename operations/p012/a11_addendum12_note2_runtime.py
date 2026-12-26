"""Note 2 execution and offline verification. All earlier results retain their original admission policy."""

from __future__ import annotations

import math
import re
from decimal import Decimal as D

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012 import a11_addendum11_t3_resume as patch
from operations.p012 import a11_addendum11_t3_runner as runner
from operations.p012 import a11_addendum12_fit as fit
from operations.p012 import a11_addendum12_note2_io as backend
from operations.p012 import a11_addendum12_note2_ledger as account
from operations.p012 import a11_addendum12_note2_plan as plan
from operations.p012 import a11_addendum12_runtime as prior_runtime
from operations.p012.a11_addendum11_pilot_data import check, cost, encode, fingerprint
from operations.p012.a11_addendum12_runtime import (
    checked_training,
    destination,
    lower_compute,
    same_rate,
)


def cell(name, jobset, release, *, published=True, folder=None, policy=None):
    requests, roster, cards = jobset
    folder = folder or destination(name)
    req = requests[name]
    result = public.read(folder / "RESULT.json")
    version = result["execution_commit"]
    check(plan.previous_allowed(name, version, release), "Unapproved execution release")
    if version in plan.ACCEPTED_OLD:
        # V2 is an accepted origin for every cell. The first two versions cover only the original six.
        prior_jobs = (plan.before(requests), roster, cards)
        return prior_runtime.cell(name, prior_jobs, plan.V2, published=published, folder=folder)
    check(name in plan.ORDER[6:] and version == release, "Not a Note 2 request")
    policy = policy if policy is not None else plan.policy(release)
    cap = D(policy["limit_usd"])
    check(result["policy_sha256"] == fingerprint(policy), "Incorrect billing decision")
    files = ["REQUEST.json", "OBSERVATIONS.jsonl", "RESULT.json"]
    if req["spec"]:
        files.append("TRAINING.jsonl")
    files.append("RECOVERY.json")
    rev = None
    if published:
        files.append("GATE.json")
        gate = public.read(folder / "GATE.json")
        check(
            gate["id"] == name and gate["release"] == release and gate["policy"] == policy,
            "Admission record does not match result",
        )
        plan.v2.review_item(gate["note2_review"], release, "patch")
        plan.v2.GIT("merge-base", "--is-ancestor", plan.NOTE, gate["note2_review"]["revision"])
        check(set(gate["first_six"]) == set(plan.ORDER[:6]), "Missing initial publication")
        plan.v2.review_item(gate["reviews"]["patch"], plan.V2, "patch")
        plan.v2.review_item(
            gate["reviews"]["thinking_l"], gate["first_six"]["t3_thinking_l_s17"], "thinking L"
        )
        git = patch.original.data.teacher.t0.git
        rev = (
            git("log", "-1", "--format=%H", patch.original.ORIGIN, "--", str(folder / "RESULT.json"))
            .decode()
            .strip()
        )
        patch.original.at_release(rev, [folder / k for k in files])
        git("merge-base", "--is-ancestor", version, rev)
    check(
        result["id"] == name
        and public.read(folder / "REQUEST.json") == req
        and result["request_sha256"] == fingerprint(req)
        and result["review"] == "pending",
        "Wrong request receipt",
    )
    trace = public.rows(folder / "TRAINING.jsonl") if req["spec"] else []
    obs = public.rows(folder / "OBSERVATIONS.jsonl")
    stats, sampling = runner.verify_eval(req, obs, cards)
    train = checked_training(req, trace, roster[req["spec"]["data_key"]] if req["spec"] else [])
    adapter = result["adapter_sha256"]
    check(
        result["summary"] == stats
        and result["steps"] == len(trace)
        and result["trace_sha256"] == fingerprint(trace)
        and result["observations_sha256"] == fingerprint(obs)
        and (re.fullmatch("[0-9a-f]{64}", adapter) if req["spec"] else adapter is None)
        and train == D(result["train_uncached_upper_usd"])
        and sampling == D(result["sampling_uncached_upper_usd"])
        and train + sampling == D(result["uncached_upper_usd"]),
        "Wrong result receipt",
    )
    account.verify(req, result["admission"], train + sampling, cap)
    info = public.read(folder / "RECOVERY.json")
    verify_history(req, trace, obs, info, result, cap)
    check(result["order_sha256"] == fingerprint(plan.schedule(requests)), "Incorrect active order binding")
    return stats, rev


def verify_history(req, trace, obs, info, result, cap):
    check(
        result["recovery_sha256"] == fingerprint(info)
        and info["id"] == req["id"]
        and info["execution_commit"] == result["execution_commit"]
        and info["plan_commit"] == info["execution_commit"],
        "Bad recovery binding",
    )
    events = info["interruptions"]
    check(info["count"] == len(events) <= backend.MAX_ATTEMPTS, "Invalid recovery count")
    legacy = bool(
        req["spec"]
        and events
        and events[0]["details"]["kind"] == "sampling"
        and info["plan_commit"] == patch.ORIGINAL
    )
    check(info["legacy_completed_fit"] == legacy, "Incorrect legacy sampler claim")
    h = fingerprint(dict(request=req, execution_commit=info["plan_commit"]))
    patch.versions(info["states"], h, trace, req, info)
    points = {s["step"]: s["state_sha256"] for s in info["states"]}
    previous = 0
    first_sample = None
    total = D(0)
    for index, item in enumerate(events, 1):
        check(item["attempt"] == index, "Recovery order changed")
        event = item["details"]
        missing = event["missing_samples"]
        if event["kind"] == "sampling":
            check(
                missing
                and not event["discarded_steps"]
                and not event["uncertain_step"]
                and event["extra_train_tokens"] == 0,
                "Invalid sample interruption",
            )
            k = event["retained_samples"] + len(missing)
            check(
                0 < k <= runner.N
                and (k == runner.N or k % patch.io.WAVE == 0)
                and len({x["id"] for x in missing}) == len(missing),
                "Wrong lost sample count",
            )
            lost_indices = set()
            for x in missing:
                i = int(x["id"].removeprefix("eval_"))
                check(
                    0 <= i < k
                    and x["id"] == f"eval_{i:04d}"
                    and i // patch.io.WAVE == (k - 1) // patch.io.WAVE,
                    "Lost reply outside affected wave",
                )
                row = obs[i]
                spec = dict(
                    model=req["student"],
                    prefix_sha256=row["prefix_sha256"],
                    prefill=row["prefill"],
                    adapter_sha256=result["adapter_sha256"],
                    parameters=dict(req["sampling"], seed=row["seed"]),
                )
                check(
                    (row["seed"], row["prefill"], d.LIMIT, fingerprint(spec))
                    == (x["seed"], x["prefill"], x["max_tokens"], x["request_sha256"]),
                    "Reissued request does not match original",
                )
                lost_indices.add(i)
            retained = set(range(k)) - lost_indices
            check(
                first_sample is None or first_sample.issubset(retained), "Previously received sample lost"
            )
            first_sample = retained
            extra = cost("student", sum(x["prefill"] for x in missing), len(missing) * d.LIMIT)
        else:
            start = event["resume_step"]
            check(
                event["kind"] == "training"
                and req["spec"]
                and not missing
                and first_sample is None
                and start >= previous
                and start in (0, *points)
                and event["state_sha256"] == points.get(start)
                and event["prefix_sha256"] == fingerprint(trace[:start]),
                "Invalid saved prefix",
            )
            previous = start
            tail = event["discarded_steps"]
            check(
                all(
                    math.isfinite(r["loss"]) and re.fullmatch("[0-9a-f]{64}", r["target_logprobs_sha256"])
                    for r in tail
                ),
                "Malformed discarded step",
            )
            attempts = tail + ([event["uncertain_step"]] if event["uncertain_step"] else [])
            for i, row in enumerate(attempts, start):
                check(
                    i < len(trace)
                    and same_rate(row["lr"], trace[i]["lr"])
                    and all(
                        row[key] == trace[i][key]
                        for key in (
                            "step",
                            "row_indices",
                            "target_tokens",
                            "tokens",
                            "training_input_tokens",
                        )
                    ),
                    "Incorrect wasted batch",
                )
            check(
                sum(x["tokens"] for x in attempts) == event["extra_train_tokens"],
                "Lost token count changed",
            )
            extra = cost("student", train=event["extra_train_tokens"])
        if extra:
            check(item["admission"]["id"] == backend.debit_name(req["id"], index), "Wrong recovery debit")
            account.verify_payment(item["admission"], extra, D("1.5") * extra, extra, cap)
        else:
            check(item["admission"] is None, "A zero-loss interruption cannot have a charge")
        check(D(item["extra_uncached_usd"]) == extra, "Wrong recovery amount")
        total += extra
    check(
        D(result["interruption_uncached_upper_usd"]) == total
        and D(result["total_including_interruptions_uncached_upper_usd"])
        == total + D(result["uncached_upper_usd"]),
        "Recovery debits do not reconcile",
    )
    return total


def compute(j, req, bundle, origin, release, *, cap, engine=None):
    spec = req["spec"]
    if spec and j.live and not j.db.execute("SELECT 1 FROM jobs WHERE id='fit'").fetchone():
        fit.train(j, req, bundle["data"][spec["data_key"]])
    if engine is None:
        engine = lower_compute if req["id"].startswith("t6_") else runner.compute
    result, trace, rows = engine(j, req, bundle)
    events = j.interruptions
    legacy = bool(
        spec and events and events[0]["details"]["kind"] == "sampling" and origin == patch.ORIGINAL
    )
    states = fit.audit_states(j.db, spec, trace, j.plan, complete=True) if spec and not legacy else []
    extra = sum((D(item["extra_uncached_usd"]) for item in events), D(0))
    info = dict(
        id=req["id"],
        plan_commit=origin,
        execution_commit=release,
        count=len(events),
        interruptions=events,
        states=[x[2] for x in states],
        legacy_completed_fit=legacy,
    )
    result.update(
        execution_commit=release,
        recovery_sha256=fingerprint(info),
        interruption_uncached_upper_usd=str(extra),
        total_including_interruptions_uncached_upper_usd=str(extra + D(result["uncached_upper_usd"])),
    )
    verify_history(req, trace, rows, info, result, cap)
    return result, trace, rows, info


def run(bundle, req, release, *, policy, live=False, recover=False, admit=None):
    """Called only by the checked entry. Per-cell locking precedes the serialized admission."""
    name = req["id"]
    check(
        name in plan.ORDER[6:] and release not in plan.ACCEPTED_OLD and (not live or admit is not None),
        "Missing admission guard",
    )
    origin = release
    cap = D(policy["limit_usd"])
    jobs = plan.inventory(runner.plans(bundle))
    check(req == jobs[name], "Job differs from immutable plan")
    frozen = dict(request=req, execution_commit=origin)
    engine = lower_compute if name.startswith("t6_") else runner.compute
    with backend.journal(name, frozen, bundle, cap=cap, live=live, recover=recover, admit=admit) as j:
        result, trace, rows, info = compute(j, req, bundle, origin, release, cap=cap, engine=engine)
    result["admission"] = account.settle(req, D(result["uncached_upper_usd"]), live, cap)
    result["policy_sha256"] = fingerprint(policy)
    result["order_sha256"] = fingerprint(plan.schedule(jobs))
    files = {
        "REQUEST.json": encode(req),
        "OBSERVATIONS.jsonl": patch.original.data.lines(rows),
        "RESULT.json": encode(result),
        "RECOVERY.json": encode(info),
    }
    if trace:
        files["TRAINING.jsonl"] = patch.original.data.lines(trace)
    return files
