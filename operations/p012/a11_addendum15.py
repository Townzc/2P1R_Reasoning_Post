"""Run or replay a registered Addendum 15 cell. Only the run action may contact the model."""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
import threading
from contextlib import contextmanager
from decimal import Decimal as D

from operations.p012 import a11_addendum11_ledger as ledger
from operations.p012 import a11_addendum13 as t6
from operations.p012 import a11_addendum15_registry as r
from operations.p012.a11_addendum11_pilot_data import Stop
from operations.p012.a11_addendum15_registry import a, c, check, fingerprint, rel


def packet():
    from operations.p012.a11_addendum15_analysis import predictions

    c.anchored(r.PARENT, r.DEPS)
    old = r.historical()
    bases = {t: {k: r.prior_counts(t, k)[1] for k in r.ARMS} for t in r.TASKS}
    requests = [r.template(j) for j in r.plan().values()]
    policy = dict(
        priority=list(t6.NAMES),
        priority_review=t6.PACKET.name,
        priority_target=r.PARENT,
        order=list(r.plan()),
        cancelled=["T7"],
        accounting="Existing admissions.sqlite, actual uncached token charges, 1.5 times each Qwen forecast",
        cap_usd=280,
        deadline_exclusive="2027-01-04T00:00:00-08:00",
        unit_prices_per_million=r.PRICES,
        rules=[
            "Step 1 may overlap after ordered admission. Step 2 follows four releases. Step 3 is serial.",
            "Require both T6 outcomes and independent T8 acceptance.",
            "The lower rate wins a validation tie. There is one seed 29 job per task and allocation.",
            "Outstanding holds can delay a launch. Only settled usage can exclude a job for budget.",
        ],
        historical_cut=r.PARENT,
        historical_results_sha256=old,
        validation=bases,
    )
    files = {
        "REQUESTS.json": rel.encode(requests),
        "ORDER.json": rel.encode(policy),
        "PREDICTIONS.json": rel.encode(predictions()),
    }
    return c.freeze(
        files,
        r.CODE + r.DEPS,
        parent=r.PARENT,
        protocol=c.source(r.PROTOCOL, r.DOCUMENT),
        review="VERDICT_ADDENDUM15.json",
    )


def verify(release):
    files = packet()
    c.verify_files(r.REVIEW, files)
    c.anchored(
        release, [*r.CODE, *r.DEPS, *(r.REVIEW / k for k in [*files, "README.md", "CPU_TESTS.json"])]
    )
    c.git("merge-base", "--is-ancestor", r.PARENT, release)
    return list(r.plan())


def prior_t6():
    jobset = t6.verify(r.PARENT)
    releases = {}
    for n in t6.NAMES:
        p = t6.OUT / "exclusions" / (n + ".json")
        if p.exists():
            item = t6.decline(n, jobset[0][n], c.read(p))
            check(
                item["gate"] == t6.gate(n, r.PARENT, jobset[0][n], item["gate"]["review"])
                and not (t6.OUT / n).exists(),
                "Invalid predecessor exclusion",
            )
            releases[n] = c.published(p)
        else:
            _, releases[n] = t6.cell(n, jobset, r.PARENT)
    return releases


def gate(req, release, choice, first, proof=None):
    old = (
        None
        if proof is None
        else dict(path=proof["audit_file"], revision=proof["revision"], sha256=proof["sha256"])
    )
    verdict = c.approval(15, release, record=old)
    verdict["audit_file"] = verdict.pop("path")
    return dict(
        run_id=req["run_id"],
        release=release,
        review=verdict,
        previous_T6=first,
        request_sha256=fingerprint(req),
        selection=choice,
        cap_usd=280,
    )


def decision(paid, held, reserve):
    check(min(paid, held) >= 0 and paid + held <= r.CAP and reserve > 0, "Invalid ledger")
    return "exclude" if paid + reserve > r.CAP else "wait" if paid + held + reserve > r.CAP else "admit"


def exclusion(n):
    return r.OUT / "exclusions" / (n + ".json")


def shortfall(item, req, g):
    check(
        item["run_id"] == req["run_id"]
        and item["gate"] == g
        and item["reason"] == "not executed (budget)"
        and item["limit_usd"] == 280
        and item["reserve_usd"] == req["reserve_usd"]
        and decision(D(item["settled_usd"]), D(item["outstanding_usd"]), D(item["reserve_usd"]))
        == "exclude",
        "False budget exclusion",
    )


def safe(folder, files):
    check(not any(p.is_symlink() for p in (folder, *folder.parents)), "Linked output")
    for k, b in files.items():
        check(
            not (folder / k).is_symlink() and not rel.SENSITIVE.search(b) and not rel.PRIVATE.search(b),
            "Unsafe evidence",
        )
    for k, b in files.items():
        rel.pub.store(folder / k, b)


def prior_steps(req, release, first, s):
    previous = list(r.plan())[: list(r.plan()).index(req["run_id"])]
    ledger_rows = {k: (D(h), p) for k, h, p in s["jobs"]}
    for key in t6.NAMES:
        if not (t6.OUT / "exclusions" / (key + ".json")).exists():
            check(
                D(ledger_rows[t6.key(key)][1])
                == D(c.read(t6.OUT / key / "RESULT.json")["uncached_upper_usd"]),
                "T6 unsettled",
            )
    for key in previous:
        if req["stage"] == 1 and not exclusion(key).exists():
            check(
                key in ledger_rows and ledger_rows[key][0] == D(r.template(r.job(key))["reserve_usd"]),
                "Step 1 order changed",
            )
        else:
            previous_record = public(key, release, first)
            if previous_record is not None:
                check(
                    D(ledger_rows[key][1]) == D(previous_record["accounting"]["upper_usd"]),
                    "Previous T8 result unsettled",
                )
            else:
                check(key not in ledger_rows, "Reserved exclusion")


def admit(req, release, first, g):
    n = req["run_id"]
    with t6.reviewed.serial():
        check(g == gate(req, release, g["selection"], first), "Changed review")
        check(
            ledger.now() < a.DEADLINE and ledger.CAP == r.CAP and ledger.prices(a.M4) == r.PRICES,
            "Deadline or prices changed",
        )
        s = t6.account.snapshot(r.CAP)
        prior_steps(req, release, first, s)
        paid, held = D(s["uncached_completed_and_t0_usd"]), D(s["reserved_usd"])
        check(held == 0 or req["stage"] == 1, "Wait for all previous settlements")
        check(
            not any(k == n for k, _, _ in s["jobs"])
            and not (a.RUNS / n).exists()
            and not (r.OUT / n).exists()
            and not exclusion(n).exists(),
            "Closed or reserved job",
        )
        fc = D(req["forecast_usd"])
        reserve = fc * r.MARGIN
        check(reserve == D(req["reserve_usd"]), "Invalid hold")
        result = decision(paid, held, reserve)
        if result == "exclude":
            item = dict(
                run_id=n,
                gate=g,
                reason="not executed (budget)",
                limit_usd=280,
                settled_usd=str(paid),
                outstanding_usd=str(held),
                reserve_usd=str(reserve),
            )
            shortfall(item, req, g)
            safe(exclusion(n).parent, {exclusion(n).name: rel.encode(item)})
            return None
        check(result == "admit", "Wait for open holds")
        check(ledger.reserve(n, fc), "Ledger changed or deadline reached")
        return reserve if req["stage"] == 1 else r.CAP - paid


class Envelope:
    """Limit in-flight requests without changing the SDK inputs or the reviewed sampler."""

    def __init__(self, limit, training):
        self.limit = limit
        self.total = training
        self.lock = threading.Lock()
        check(0 <= training <= limit, "Training cost outside admitted envelope")

    def change(self, delta):
        with self.lock:
            check(
                0 <= self.total + delta <= self.limit,
                "Token ceiling reached. Preserve partial evidence and hold.",
            )
            self.total += delta

    def client(self, original):
        meter = self

        class Client:
            def __getattr__(self, name):
                return getattr(original, name)

            def sample(self, prompt, *, num_samples, sampling_params):
                check(num_samples == 1 and sampling_params.max_tokens == 4096, "Changed sample limit")
                ceiling = a.cost(dict(train=0, prefill=prompt.length, sample=4096), r.PRICES)
                meter.change(ceiling)
                future = original.sample(prompt, num_samples=num_samples, sampling_params=sampling_params)

                class Reply:
                    def result(self):
                        response = future.result()
                        check(len(response.sequences) == 1, "Missing sample")
                        n = len(response.sequences[0].tokens)
                        check(n <= 4096, "Completion exceeds registered limit")
                        meter.change(
                            a.cost(dict(train=0, prefill=prompt.length, sample=n), r.PRICES) - ceiling
                        )
                        return response

                return Reply()

        return Client()


@contextmanager
def environment(meter):
    """Use the T4 loader convention. The optimizer and all sampling arguments pass through unchanged."""
    renderer, generate = a.old.load_renderer, a.old.generate

    def load(req):
        check(
            req["block"] == "T8"
            and req["model"] == a.M4
            and req["learning_rate"] in r.candidates(req["cell"]),
            "Invalid T8 job",
        )
        return renderer(dict(req, learning_rate=a.ORIGINAL[a.M4]))

    def guarded(client, *args, **kwargs):
        return generate(meter.client(client), *args, **kwargs)

    try:
        a.old.load_renderer = load
        a.old.generate = guarded
        yield
    finally:
        a.old.load_renderer = renderer
        a.old.generate = generate


def base_request(bound, g):
    req = a.common(bound, r.PRICES, a.cost(bound["forecast_tokens"], r.PRICES))
    return dict(
        req,
        authority=r.PROTOCOL,
        prediction_commit=r.PROTOCOL,
        accepted_review_commit=g["review"]["revision"],
        submission_commit=g["release"],
    )


def execute(bound, req, g, limit):
    n = req["run_id"]
    root = a.RUNS / n
    root.mkdir(parents=True, exist_ok=False, mode=0o700)
    os.environ["P012_CODE_COMMIT"] = a.SCIENCE
    base = base_request(bound, g)
    a.old.write_json(root / "ADMISSION.json", dict(gate=g, request=req, limit_usd=str(limit)))
    train = dict(base, mode="train", dataset=bound["dataset"], dose=req["dose"])
    spent = dict(train=bound["forecast_tokens"]["train"], prefill=0, sample=0)
    meter = Envelope(limit, a.cost(spent, r.PRICES))
    print(json.dumps(dict(run_id=n, admitted=True, reserve_usd=req["reserve_usd"])), flush=True)
    outcomes = {}
    with environment(meter):
        a.old.run(train, root / "training")
        a.verify_training(train, root / "training", spent["train"])
        sampler = c.read(root / "training/SAMPLER.json")["path"]
        for key, spec in bound["evaluations"].items():
            print(json.dumps(dict(run_id=n, phase=key)), flush=True)
            ev = dict(
                base, mode="generate", n=1, run_id=n + "_" + key, evaluation=spec, sampler_path=sampler
            )
            a.old.run(ev, root / key)
            outcomes[key] = a.score(ev, root / key)
            for k in ("prefill", "sample"):
                spent[k] += outcomes[key][k]
    total = a.cost(spent, r.PRICES)
    check(total == meter.total, "Usage differs from the SDK request envelope")
    a.old.write_json(
        root / "RESULT.json", dict(run_id=n, tokens=spent, upper_usd=str(total), evaluations=outcomes)
    )
    ledger.settle(n, total)
    a.old.write_json(
        root / "COMPLETE.json", dict(success=True, result_sha256=a.sha256_file(root / "RESULT.json"))
    )


def replay(bound, req, g):
    n = req["run_id"]
    root = a.RUNS / n
    check(
        root.is_dir()
        and not root.is_symlink()
        and not any(p.is_symlink() for p in root.rglob("*"))
        and c.read(root / "COMPLETE.json")
        == dict(success=True, result_sha256=a.sha256_file(root / "RESULT.json")),
        "Incomplete T8 run",
    )
    result = c.read(root / "RESULT.json")
    proof = rel.accounting(bound, result)
    admission = c.read(root / "ADMISSION.json")
    limit = D(proof["reserved_usd"]) if req["stage"] == 1 else r.CAP - D(proof["prior_paid_usd"])
    check(
        admission == dict(gate=g, request=req, limit_usd=str(limit))
        and proof["prices_per_million"] == r.PRICES
        and result["run_id"] == n
        and set(result["evaluations"]) == set(bound["evaluations"]),
        "Changed admission",
    )
    base = base_request(bound, g)
    files = {"REQUEST.json": rel.encode(req), "GATE.json": rel.encode(g)}
    train, sampler = rel.training(root, bound, base, files)
    tok, renderer = a.old.load_renderer(dict(base, learning_rate=a.ORIGINAL[a.M4]))
    tokens = dict(train=train, prefill=0, sample=0)
    results = {}
    for key, spec in bound["evaluations"].items():
        ev = dict(base, mode="generate", n=1, run_id=n + "_" + key, evaluation=spec, sampler_path=sampler)
        observed, results[key], files[key + ".jsonl"] = rel.evaluation(root / key, ev, tok, renderer)
        check(observed == result["evaluations"][key], "Raw replay differs")
        for k in ("prefill", "sample"):
            tokens[k] += observed[k]
    check(tokens == result["tokens"] and a.cost(tokens, r.PRICES) <= limit, "Incorrect usage")
    files["RESULT.json"] = rel.encode(
        dict(
            run_id=n,
            usage=tokens,
            accounting=proof,
            evaluations=results,
            files_sha256={k: c.digest(b) for k, b in files.items()},
        )
    )
    return files


def validate(req, z, folder):
    n = req["run_id"]
    hashes = z["files_sha256"]
    keys = req["evaluations"]
    check(
        z["run_id"] == n
        and set(z["evaluations"]) == set(keys)
        and set(hashes) == {"TRAIN.jsonl", "GATE.json", "REQUEST.json", *(k + ".jsonl" for k in keys)}
        and all(a.sha256_file(folder / k) == v for k, v in hashes.items()),
        "Result hash or endpoint mismatch",
    )
    dose = req["dose"]
    training = a.t.jsonl(folder / "TRAIN.jsonl")
    order = [
        i for e in range(dose["epochs"]) for i in a.old.epoch_order(dose["distinct_rows"], req["seed"], e)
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
            and all(sum(v[k] for v in rows) == ev[k] for k in ("correct", "normal", "boxed"))
            and ev["accuracy"] == ev["correct"] / size
            and ev["normal_correct"] == sum(v["normal"] and v["correct"] for v in rows),
            "Evaluation mismatch",
        )
        for k, field in (("prefill", "prompt_tokens"), ("sample", "output_tokens")):
            check(ev[k] == sum(v[field] for v in rows), "Token count mismatch")
            tokens[k] += ev[k]
    bill = z["accounting"]
    paid, held, hold, used = (
        D(bill[k]) for k in ("prior_paid_usd", "prior_reserved_usd", "reserved_usd", "upper_usd")
    )
    check(
        z["usage"] == tokens
        and a.cost(tokens, r.PRICES) == used
        and bill["prices_per_million"] == r.PRICES
        and D(bill["forecast_usd"]) == D(req["forecast_usd"])
        and hold == D(req["reserve_usd"]) == r.MARGIN * D(req["forecast_usd"])
        and bill["cap_usd"] == 280
        and decision(paid, held, hold) == "admit"
        and (used <= hold if req["stage"] == 1 else held == 0 and paid + used <= r.CAP),
        "Published usage or cap mismatch",
    )


def public(n, release, first, published=True):
    req, choice = r.resolve(n, release)
    root = r.OUT / n
    if exclusion(n).exists():
        item = c.read(exclusion(n))
        check(not root.exists(), "Excluded and executed")
        shortfall(item, req, gate(req, release, choice, first, item["gate"]["review"]))
        if published:
            c.git("merge-base", "--is-ancestor", release, c.published(exclusion(n)))
        return None
    g = c.read(root / "GATE.json")
    check(
        g == gate(req, release, choice, first, g["review"]) and c.read(root / "REQUEST.json") == req,
        "Changed selection or release",
    )
    z = c.read(root / "RESULT.json")
    validate(req, z, root)
    if published:
        rev = c.published(root / "RESULT.json", [root / k for k in z["files_sha256"]])
        c.git("merge-base", "--is-ancestor", release, rev)
    return z


def main(action, release, run_id=None):
    order = verify(release)
    if action == "verify":
        return dict(verified=True, order=order)
    if action == "inputs":
        a.verify_sources()
        for n in order:
            req = r.template(r.job(n))
            for lr in req["allowed_rates"]:
                r.private_binding(dict(req, learning_rate=lr))
        return dict(
            verified_inputs=len(order),
            variants=sum(len(r.template(j)["allowed_rates"]) for j in r.plan().values()),
        )
    if action == "select":
        return {n: r.resolve(n, release)[1] for n in order if r.job(n)["stage"] == 3}
    first = prior_t6()
    if action == "analyze":
        from operations.p012 import a11_addendum15_analysis as analysis

        return analysis.publish(release, first)
    n = run_id
    r.job(n)
    if action == "public":
        return public(n, release, first)
    check(action in ("run", "replay"), "Invalid action")
    a.verify_sources()
    req, choice = r.resolve(n, release)
    bound = r.private_binding(req)
    lock_dir = ledger.ROOT / "a15"
    lock_dir.mkdir(parents=True, exist_ok=True)
    with (lock_dir / (n + ".lock")).open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "run":
            c.refresh()
            g = gate(req, release, choice, first)
            limit = admit(req, release, first, g)
            if limit is None:
                return dict(run_id=n, executed=False, reason="not executed (budget)")
            execute(bound, req, g, limit)
        else:
            record = c.read(a.RUNS / n / "ADMISSION.json")
            g = gate(req, release, choice, first, record["gate"]["review"])
        safe(r.OUT / n, replay(bound, req, g))
        return public(n, release, first, published=False)


if __name__ == "__main__":
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "action", choices=("verify", "inputs", "run", "replay", "public", "select", "analyze")
    )
    cli.add_argument("release")
    cli.add_argument("run_id", nargs="?")
    args = cli.parse_args()
    try:
        print(json.dumps(main(**vars(args)), allow_nan=False), flush=True)
    except Exception as exc:  # noqa: BLE001 - no SDK response bodies on stdout
        raise SystemExit(
            "Stopped. " + (str(exc) if isinstance(exc, (Stop, a.Stop)) else type(exc).__name__)
        ) from None
