"""Run a single reviewed T8 attempt and replay it without a service connection."""

from __future__ import annotations

import json
import os
import threading
from contextlib import closing
from decimal import Decimal as D

from operations.p012 import a11_addendum15 as old
from operations.p012 import a11_addendum15_costs as funds
from operations.p012 import a11_addendum15_receipts as rec
from operations.p012.a11_addendum15 import a, c, check, r, rel


class Journal:
    """Record the exact submitted seeds, prompt sizes and returned lengths before ordered flushing."""

    def __init__(self, meter, root):
        self.meter = meter
        self.root = root
        self.phase = None
        self.lock = threading.Lock()

    def log(self, seed, **kw):
        check(self.phase in ("greedy", "holdout500"), "Unexpected evaluation")
        with self.lock, (self.root / (self.phase + ".calls.jsonl")).open("ab") as f:
            f.write(rel.pub.ev.encode(dict(seed=seed, **kw)))
            f.flush()

    def client(self, original):
        owner = self
        protected = self.meter.client(original)

        class Logged:
            def __getattr__(self, name):
                return getattr(protected, name)

            def sample(self, prompt, *, num_samples, sampling_params):
                seed = sampling_params.seed
                owner.log(seed, prefill=prompt.length)
                fut = protected.sample(prompt, num_samples=num_samples, sampling_params=sampling_params)

                class Reply:
                    def result(self):
                        z = fut.result()
                        owner.log(seed, sample=len(z.sequences[0].tokens))
                        return z

                return Reply()

        return Logged()


def original_plan(req, g, root):
    adm = c.read(root / "ADMISSION.json")
    check(
        adm == dict(request=req, gate=g, limit_usd=req["reserve_usd"]) and req["stage"] == 1,
        "Neither a reviewed original nor a patched attempt",
    )
    return dict(
        attempt=0,
        action="original",
        registration=g,
        ledger=dict(job=req["run_id"]),
        **rec.next_sources(None, 0, "new", None, list(req["evaluations"])),
    )


def plan_at(req, g, i):
    root = rec.folder(req["run_id"], i)
    if not i and not (root / "ATTEMPT.json").exists():
        return original_plan(req, g, root)
    obj = c.read(root / "ATTEMPT.json")
    check(
        obj["registration"] == g and obj["attempt"] == i and obj["run_id"] == req["run_id"],
        "Attempt belongs to a different registration",
    )
    return obj


def restore(root, meta, service_factory):
    """Save a sampler after loading the exact optimizer checkpoint. No update is issued."""
    cp = meta["provider"]["artifacts"]
    state = cp["training"]["uri"]
    check(state == f"tinker://{meta['provider']['model']}/weights/final", "Unexpected state")
    if "sampler" in cp:
        sampler = cp["sampler"]["uri"]
        check(sampler == state.replace("/weights/", "/sampler_weights/"), "Wrong retained sampler")
        rec.save(root / "RESTORED.json", dict(state=state, sampler=sampler, kind="already_saved"))
        return
    service = service_factory()
    ok = False
    try:
        client = service.create_training_client_from_state_with_optimizer(state).result()
        data = client.get_info().model_dump(mode="json")
        check(
            data["model_data"]["model_name"] == a.M4 and data["is_lora"] and data["lora_rank"] == 32,
            "Restored model differs",
        )
        rec.save(root / "LOADED.json", dict(state=state, model=data))
        result = client.save_weights_for_sampler("final", ttl_seconds=60 * 86400).result()
        check(
            result.path == f"tinker://{data['model_id']}/sampler_weights/final", "Sampler origin mismatch"
        )
        rec.save(root / "RESTORED.json", dict(state=state, sampler=result.path, kind="optimizer_load"))
        ok = True
    finally:
        service.close(status="success" if ok else "errored").result()


def verify_restored(root, meta):
    receipt = c.read(root / "RESTORED.json")
    cp = meta["provider"]["artifacts"]
    check(receipt["state"] == cp["training"]["uri"], "Changed source state")
    if "sampler" in cp:
        check(
            receipt["kind"] == "already_saved" and receipt["sampler"] == cp["sampler"]["uri"],
            "Sampler was not retained",
        )
    else:
        load = c.read(root / "LOADED.json")
        info = load["model"]
        check(
            receipt["kind"] == "optimizer_load"
            and load["state"] == receipt["state"]
            and info["model_data"]["model_name"] == a.M4
            and info["is_lora"]
            and info["lora_rank"] == 32
            and receipt["sampler"] == f"tinker://{info['model_id']}/sampler_weights/final",
            "Changed restored sampler",
        )
    return dict(
        method=receipt["kind"],
        state_sha256=c.digest(receipt["state"].encode()),
        sampler_sha256=c.digest(receipt["sampler"].encode()),
        loaded_sha256=a.sha256_file(root / "LOADED.json") if "sampler" not in cp else None,
    )


def eval_spec(base, bound, key, sampler):
    return dict(
        base,
        mode="generate",
        n=1,
        run_id=base["run_id"] + "_" + key,
        evaluation=bound["evaluations"][key],
        sampler_path=sampler,
    )


def recorded_calls(root, key, ev, seed):
    """Verify all submitted and returned lengths against the accepted raw rows."""
    by_seed = {}
    got = {}
    for v in a.t.jsonl(root / (key + ".calls.jsonl")):
        k = v["seed"]
        if "prefill" in v:
            check(k not in by_seed and 0 < v["prefill"] <= 4096, "Duplicate sampling submission")
            by_seed[k] = v["prefill"]
        else:
            check(k in by_seed and k not in got and 0 <= v["sample"] <= 4096, "Duplicate or invalid reply")
            got[k] = v["sample"]
    check(by_seed.keys() == got.keys() == set(range(seed, seed + ev["questions"])), "Missing sample calls")
    with (root / key / "generation/raw.jsonl").open("rb") as f:
        for k, line in zip(range(seed, seed + ev["questions"]), f, strict=True):
            row = json.loads(line)
            check(
                row["sampling_seed"] == k
                and len(row["token_ids"]) == got[k]
                and len(row["prompt_token_ids"]) == by_seed[k],
                "Response length or seed mismatch",
            )
    return a.sha256_file(root / (key + ".calls.jsonl"))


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
        check(
            plan["patch"] == revision and plan["approval"] == rec.review(revision, plan["approval"]),
            "Recovery approval mismatch",
        )
        if i:
            meta = c.read(root / "PROOF.json")
            fault, lost = rec.audit_fault(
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
                check(
                    plan["ledger"]["discard"] == prevkey
                    and plan["ledger"]["job"] == funds.branch_key(n, i),
                    "Wrong retry ledger key",
                )
                extra[f"VOID_TRAIN_{i}.jsonl"] = lost
            else:
                check(plan["ledger"]["job"] == prevkey, "Lost successful fit charge")
            if plan["action"] == "restore":
                restored = verify_restored(root, meta)
            phase = fault["phase"]
        else:
            check(plan["fault"] is None and plan["ledger"]["job"] == n, "Unexpected initial fault")
            phase = None
        for key, value in rec.next_sources(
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
