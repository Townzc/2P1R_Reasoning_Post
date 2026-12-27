"""Execute Note 3 attempts. The accepted renderer, optimizer, journal and scoring are unchanged."""

from __future__ import annotations

import json
import os
from contextlib import closing
from decimal import Decimal as D

from operations.p012 import a11_addendum15 as old
from operations.p012 import a11_addendum15_limits as funds
from operations.p012 import a11_addendum15_receipts as rec
from operations.p012 import a11_addendum15_windows as windows
from operations.p012.a11_addendum15 import a, c, check, r, rel
from operations.p012.a11_addendum15_attempt import (
    Journal,
    eval_spec,
    plan_at,
    recorded_calls,
    restore,
    verify_restored,
)
from operations.p012.a11_addendum15_costs import branch_key


def run_attempt(req, bound, plan):
    """The only model-contacting path. Reuse completed panels and restart only the failed panel."""
    import tinker

    n = req["run_id"]
    i = plan["attempt"]
    root = rec.folder(n, i)
    base = old.base_request(bound, plan["registration"])
    os.environ["P012_CODE_COMMIT"] = a.SCIENCE
    used = dict(train=req["forecast_tokens"]["train"], prefill=0, sample=0)
    meter = old.Envelope(D(plan["ledger"]["covered_usd"]), a.cost(used, r.PRICES))
    journal = Journal(meter, root)
    outcomes = {}
    with old.environment(journal):
        if plan["action"] in ("new", "retrain"):
            train = dict(base, mode="train", dataset=bound["dataset"], dose=req["dose"])
            a.old.run(train, root / "training")
            a.verify_training(train, root / "training", used["train"])
        elif plan["action"] == "restore":
            meta = c.read(root / "PROOF.json")
            restore(root, meta, lambda: tinker.ServiceClient(display_name=f"{n}_restore_{i}"))
            verify_restored(root, meta)
        else:
            check(plan["action"] == "resample", "Unknown operation")
        sampler = rec.sampler_path(n, plan)
        for key in bound["evaluations"]:
            source = plan["sources"][key]
            ev = eval_spec(base, bound, key, sampler)
            if source == i:
                journal.phase = key
                print(json.dumps(dict(run_id=n, attempt=i, phase=key)), flush=True)
                a.old.run(ev, root / key)
                outcomes[key] = a.score(ev, root / key)
                recorded_calls(root, key, outcomes[key], req["seed"])
            else:
                check(source < i, "Future evaluation")
                oldroot = rec.folder(n, source)
                # Only a fully completed panel may be carried forward.
                tok, renderer = a.old.load_renderer(base)
                outcomes[key] = rel.evaluation(oldroot / key, ev, tok, renderer)[0]
                meter.change(
                    a.cost(
                        dict(train=0, prefill=outcomes[key]["prefill"], sample=outcomes[key]["sample"]),
                        r.PRICES,
                    )
                )
            for k in ("prefill", "sample"):
                used[k] += outcomes[key][k]
    amount = a.cost(used, r.PRICES)
    check(meter.total == amount, "Meter and returned amounts differ")
    rec.save(root / "RESULT.json", dict(run_id=n, tokens=used, upper_usd=str(amount), evaluations=outcomes))
    funds.settle(req, plan, amount)
    rec.save(root / "COMPLETE.json", dict(success=True, result_sha256=a.sha256_file(root / "RESULT.json")))


def verify_chain(req, bound, g, revision, last, db):
    """Rebuild all failure decisions from the preserved originals, without using endpoint scores."""
    n = req["run_id"]
    base = old.base_request(bound, g)
    plans = []
    extra = {}
    restored = None
    prev = None
    for i in range(last + 1):
        root = rec.folder(n, i)
        rec.files(root)
        plan = plan_at(req, g, i)
        if plan["action"] == "original":
            check(i == 0 and last > 0, "Original should use original replay")
            prev = plan
            continue
        funds.verify_binding(db, req, i, plan)
        windows.approved(plan, revision)
        if i:
            meta = c.read(root / "PROOF.json")
            fault, lost = windows.audit_fault(
                req, bound, prev, meta, (root / "provider.pftrace").read_bytes(), base
            )
            check(
                plan["fault"] == fault
                and plan["action"] == fault["action"]
                and plan["ledger"]["discarded_usd"] == fault["discarded_usd"],
                "Changed interruption",
            )
            prevkey = prev["ledger"]["job"]
            if plan["action"] == "retrain":
                check(not funds.end_fit(n, fault), "Paid long fit was repeated")
                check(
                    plan["ledger"]["discard"] == prevkey and plan["ledger"]["job"] == branch_key(n, i),
                    "Wrong retry ledger key",
                )
                extra[f"VOID_TRAIN_{i}.jsonl"] = lost
            else:
                check(plan["ledger"]["job"] == prevkey, "Lost successful fit charge")
            if plan["action"] == "restore":
                if not (root / "RESTORED.json").exists():
                    check(
                        i < last
                        and plan_at(req, g, i + 1)["action"] == "restore"
                        and plan_at(req, g, i + 1)["fault"].get("window") == "load",
                        "Missing restored sampler",
                    )
                else:
                    restored = verify_restored(root, meta)
            phase = fault["phase"]
        else:
            check(plan["fault"] is None and plan["ledger"]["job"] == n, "Unexpected initial fault")
            phase = None
        for key, value in windows.next_sources(
            prev, i, plan["action"], phase, list(bound["evaluations"])
        ).items():
            check(plan[key] == value, "Wrong attempt lineage")
        plans.append(plan)
        prev = plan
    return prev, plans, extra, restored


def replay(req, bound, g, revision, last):
    n = req["run_id"]
    rec.validate_number(last)
    root = rec.folder(n, last)
    check(
        c.read(root / "COMPLETE.json")
        == dict(success=True, result_sha256=a.sha256_file(root / "RESULT.json")),
        "Incomplete T8 attempt",
    )
    result = c.read(root / "RESULT.json")
    with closing(funds.read_db()) as db:
        db.execute("BEGIN")
        plan, plans, extra, restored = verify_chain(req, bound, g, revision, last, db)
        row = funds.job(db, plan["ledger"]["job"])
        proof = funds.prove_row(row, req, settled=True)
    base = old.base_request(bound, g)
    files = {"REQUEST.json": rel.encode(req), "GATE.json": rel.encode(g)}
    if plan["fit"] == plan["sampler"]:
        train, sampler = rel.training(rec.folder(n, plan["fit"]), bound, base, files)
    else:
        check(restored is not None, "Missing provider evidence")
        src = rec.step_source(n, plan)
        rows = a.t.jsonl(src / "train_loss.jsonl")
        check(len(rows) == req["dose"]["expected_updates"], "Missing restored fit row")
        files["TRAIN.jsonl"] = rec.encode_rows(rows)
        train = req["forecast_tokens"]["train"]
        sampler = rec.sampler_path(n, plan)
    tok, renderer = a.old.load_renderer(dict(base, learning_rate=a.ORIGINAL[a.M4]))
    tokens = dict(train=train, prefill=0, sample=0)
    stats = {}
    journals = {}
    for key in bound["evaluations"]:
        src = rec.folder(n, plan["sources"][key])
        ev = eval_spec(base, bound, key, sampler)
        observed, stats[key], files[key + ".jsonl"] = rel.evaluation(src / key, ev, tok, renderer)
        check(observed == result["evaluations"][key], "Panel replay mismatch")
        if (src / "ATTEMPT.json").exists():
            journals[key] = recorded_calls(src, key, observed, req["seed"])
        for k in ("prefill", "sample"):
            tokens[k] += observed[k]
    charged = a.cost(tokens, r.PRICES)
    check(
        result == dict(run_id=n, tokens=tokens, upper_usd=str(charged), evaluations=result["evaluations"])
        and set(stats) == set(result["evaluations"])
        and charged == D(proof["upper_usd"])
        and charged <= D(plan["ledger"]["covered_usd"]),
        "Usage mismatch",
    )
    discarded = sum((D(z["ledger"]["discarded_usd"]) for z in plans), D(0))
    side = dict(
        revision=revision,
        attempts=plans,
        restored=restored,
        call_journals=journals,
        discarded_usd=str(discarded),
        files_sha256={k: c.digest(v) for k, v in extra.items()},
    )
    extra["RECOVERY.json"] = rel.encode(side)
    files["RESULT.json"] = rel.encode(
        dict(
            run_id=n,
            usage=tokens,
            accounting=proof,
            evaluations=stats,
            files_sha256={k: c.digest(v) for k, v in files.items()},
            recovery_sha256=c.digest(extra["RECOVERY.json"]),
            total_with_interruptions_usd=str(charged + discarded),
        )
    )
    return {**files, **extra}
