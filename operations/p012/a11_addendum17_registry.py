"""Four fixed T8 recipes on the approved second draw. Never optimize on that draw."""

from __future__ import annotations

import json
import re
from decimal import Decimal as D
from pathlib import Path

from operations.p012 import a11_addendum16_registry as prior
from operations.p012.a11_addendum15 import a, c, check, fingerprint, ledger, r, rel

PROPOSAL = "a3469d46c9fca078c975dc0d894a2165ccefdec0"
PROTOCOL = "audit/claude/20261228b/P012_AMENDMENT_11_ADDENDUM_17.md"
BASE = "327ef10039d08947fcbb508e04b90a3195db8ea2"
T8 = "d7a1c259debbb8719d5d8622c73dbc9533d6606d"
ACCEPT = "cc3cbc43e7344646805370253b45b2837745d143"
ACCEPT_FILE = "audit/claude/20261228a/VERDICT_T8_FINAL.json"
VERDICT = "VERDICT_ADDENDUM17.json"
OLD = r.OUT
ANALYSIS = OLD / "analysis/ANALYSIS.json"
ANALYSIS_SHA = "0942a99248d3fa1da502b3bde1d3952c1f6d8ffb23ae2f020765d97c026c9676"
PACKET = c.ROOT / "amendment11_addendum17_review_v1"
OUT = c.ROOT / "amendment11_addendum17_results_v1"
HERE = ledger.ROOT / "a17"
DRAW = 20261203
CAP = prior.CAP
OPENING = D("281.313119047")
N = {"math": 2500, "gsm8k": 1319}
RATE = {"R": 4.905e-6, "L": 1.635e-4}
TRAIN = {
    "math": "52178c588659e54869708f55af9d4c22fa472e3585c052312be92af2e808e92b",
    "gsm8k": "5fc82310c8a78fec3ef47927b1c69a0e04ff83a570d87d652c029fde63fa0efb",
}
TEST = {
    "math": "2ce17d3946e98d3784c714dd8337369099199939b7b2ea565ae8108e1fab4273",
    "gsm8k": "5a9a4e2cae969a72cf7a71f6ce66059039c0f9e694ef689ab7d5fc86080f3176",
}
FULL_MATH = "19019b07cca9bedc519149cef9fad8765cc40cb0fc1129b28485dab0d750848d"
INPUTS = {"math": 220382, "gsm8k": 129988}
OVERLAP = {"math": 35, "gsm8k": 30}
LENGTHS = {
    "math": "b3e099bab0d24256de4d46571de77ad1ce9cde429e8499015d9d131b10c5cf2b",
    "gsm8k": "2e8b1eea09d73bb7f3c27c8ab21b4924b69ae36beb0773be95119913c7bf75e1",
}
# The adapter uses the existing short-run stage, with no original, selectable or long jobs.
FIRST, CONFIRM, LONG = (), (), prior.LONG


def name(task, arm):
    return f"a11_17_t8_4b_{task}_{arm.lower()}_d{DRAW}_s17"


def plan():
    return {
        name(t, k): {
            "run_id": name(t, k),
            "block": "T8",
            "stage": 4,
            "model": a.M4,
            "kind": "main",
            "task": t,
            "cell": k,
            "seed": 17,
            "learning_rate": RATE[k],
        }
        for k in RATE
        for t in N
    }


ORDER = tuple(plan())


def job(n):
    check(n in ORDER, "Unregistered second-draw run")
    return plan()[n]


def rates(arm):
    return (RATE[arm],)


def math_odd(blob):
    check(c.digest(blob) == FULL_MATH, "MATH source changed")
    lines = blob.splitlines(keepends=True)
    check(
        len(lines) == 5000 and all(line.strip() for line in lines),
        "Incomplete MATH source",
    )
    selected = b"".join(lines[::2])
    check(c.digest(selected) == TEST["math"], "Wrong MATH subset")
    return selected


def data():
    check(a.sha256_file(a.c1.DATA) == a.c1.DATA_SHA, "Changed C1 registration")
    tasks = c.read(a.c1.DATA)["tasks"]
    result = {}
    for task, size in N.items():
        source = tasks[task]["draws"][str(DRAW)]["files"]["p512_k1.jsonl"]
        check(
            source["sha256"] == TRAIN[task]
            and source["rows"] == source["parents"] == 512,
            "Wrong C1 draw",
        )
        result[task] = {
            "draw": DRAW,
            "relative_to_c1_data": f"{task}/{DRAW}/p512_k1.jsonl",
            "train_sha256": TRAIN[task],
            "train_bytes": source["bytes"],
            "rows": 512,
            "input_tokens_per_pass": INPUTS[task],
            "lengths_sha256": LENGTHS[task],
            "parents_shared_with_first_draw": OVERLAP[task],
            "test_sha256": TEST[task],
            "original_test_sha256": FULL_MATH if task == "math" else TEST[task],
            "test_rows": size,
            "positions": "1,3,...,4999" if task == "math" else "1,...,1319",
        }
    return result


def reference(task, arm, seed):
    if seed == 29:
        return OLD / r.name(3, task, arm)
    check(seed == 17, "Unknown reference seed")
    if arm == "R":
        return OLD / prior.source(task, prior.MID)
    return rel.BASE / f"a11_11_t4_4b_{task}_l_lr1635em7_s17"


def baseline_files():
    paths = [ANALYSIS, a.c1.DATA]
    for task in N:
        for arm in RATE:
            for seed in (17, 29):
                folder = reference(task, arm, seed)
                paths.extend(
                    folder / key
                    for key in ("REQUEST.json", "RESULT.json", "greedy.jsonl")
                )
    return paths


def baseline():
    """Bind selections to the reviewed analysis. Never select again."""
    c.anchored(T8, baseline_files())
    c.check_verdict(
        json.loads(c.git("cat-file", "blob", ACCEPT + ":" + ACCEPT_FILE)), T8
    )
    check(a.sha256_file(ANALYSIS) == ANALYSIS_SHA, "Wrong T8 analysis")
    prior_results = c.read(ANALYSIS)
    check(prior_results["execution_patch"] == BASE, "Wrong T8 runner")
    for task in N:
        for arm, rate in RATE.items():
            selected = prior_results["selected"][task][arm]
            check(selected["selected"] == rate, "Unapproved learning rate")
            for seed in (17, 29):
                root = reference(task, arm, seed)
                req = c.read(root / "REQUEST.json")
                res = c.read(root / "RESULT.json")
                check(
                    req["seed"] == seed
                    and req["model"] == a.M4
                    and req["task"] == task
                    and req["cell"] == arm
                    and req["learning_rate"] == rate
                    and req["run_id"] == res["run_id"] == root.name
                    and req["evaluations"]["greedy"]["input_sha256"]
                    == data()[task]["original_test_sha256"]
                    and req["dataset_sha256"] != TRAIN[task]
                    and selected[f"seed{seed}"]["correct"]
                    == res["evaluations"]["greedy"]["correct"]
                    and all(
                        a.sha256_file(root / k) == res["files_sha256"][k]
                        for k in ("REQUEST.json", "greedy.jsonl")
                    ),
                    "Prior T8 evidence differs",
                )
    return {
        "analysis_sha256": ANALYSIS_SHA,
        "results": T8,
        "runner": BASE,
        "verdict": {
            "audit_file": ACCEPT_FILE,
            "revision": ACCEPT,
            "sha256": c.source(ACCEPT, ACCEPT_FILE)["sha256"],
        },
    }


def estimate(task, arm):
    usage = c.read(reference(task, arm, 29) / "RESULT.json")["evaluations"]["greedy"]
    factor = 2 if task == "math" else 1
    return dict(
        train=INPUTS[task] * a.grid_dose(arm)["epochs"],
        **{k: (usage[k] + factor - 1) // factor for k in ("prefill", "sample")},
    )


def template(n):
    j = job(n)
    t, k = j["task"], j["cell"]
    source = reference(t, k, 29)
    req = c.read(source / "REQUEST.json")
    check(
        req["learning_rate"] == RATE[k]
        and req["seed"] == 29
        and req["model"] == a.M4
        and req["task"] == t
        and req["cell"] == k
        and req["dose"] == a.grid_dose(k)
        and set(req["evaluations"]) == {"greedy"}
        and req["code_sha256"] == a.OLD_SHA,
        "Wrong original recipe",
    )
    tokens = estimate(t, k)
    amount = a.cost(tokens, r.PRICES)
    req["evaluations"]["greedy"].update(seed=17, input_sha256=TEST[t])
    req.update(
        j,
        protocol=PROPOSAL,
        dataset_sha256=TRAIN[t],
        draw=DRAW,
        forecast_reference=source.name,
        allowed_rates=list(rates(k)),
        rate_rule="fixed from first draw",
        forecast_tokens=tokens,
        forecast_usd=str(amount),
        reserve_usd=str(amount * r.MARGIN),
    )
    return req


def forecast(paid=OPENING):
    items = []
    for n in ORDER:
        req = template(n)
        fee, hold = D(req["forecast_usd"]), D(req["reserve_usd"])
        items.append(
            {
                "run_id": n,
                "forecast_usd": str(fee),
                "reserve_usd": str(hold),
                "peak_usd": str(paid + hold),
                "headroom_usd": str(CAP - paid - hold),
            }
        )
        paid += fee
    return {
        "cells": items,
        "increment_usd": str(sum(D(x["forecast_usd"]) for x in items)),
        "cumulative_usd": str(paid),
        "cap_usd": int(CAP),
        "peak_usd": str(max(D(x["peak_usd"]) for x in items)),
    }


def inspect_data(task, bound, *, prepare=False):
    """Use the T4 renderer and the exact bytes from C1, with no service client."""
    entry = data()[task]
    train = a.t.PRIVATE / "a11/addendum9/data" / entry["relative_to_c1_data"]
    spec = {"path": str(train), "sha256": TRAIN[task]}
    rows = a.old.read_rows(spec)
    parents = {row["parent_id"] for row in rows}
    previous = {row["parent_id"] for row in a.old.read_rows(bound["dataset"])}
    check(
        not train.is_symlink()
        and len(rows) == len(parents) == 512
        and all(x["task"] == task for x in rows)
        and len(previous & parents) == OVERLAP[task],
        "Changed training parents",
    )
    eval_spec = bound["evaluations"]["greedy"].copy()
    check(
        eval_spec["task"] == task
        and eval_spec["sha256"] == entry["original_test_sha256"],
        "Wrong test source",
    )
    if task == "math":
        source = Path(eval_spec["path"])
        subset = math_odd(source.read_bytes())
        dest = HERE / "math_odd2500.jsonl"
        check(
            not any(p.is_symlink() for p in (dest, *dest.parents)), "Linked MATH file"
        )
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with dest.open("xb") as out:
                out.write(subset)
        check(
            dest.is_file() and dest.read_bytes() == subset,
            "Expected the odd-numbered MATH questions",
        )
        eval_spec.update(path=str(dest), sha256=TEST[task])
    tests = a.old.read_rows(eval_spec)
    check(len(tests) == len({q["id"] for q in tests}) == N[task], "Incomplete test")
    tok, renderer = a.old.load_renderer(
        {"model": a.M4, "asset": bound["asset"], "learning_rate": a.ORIGINAL[a.M4]}
    )
    widths = []
    for row in rows:
        d, v = a.old.rendered_datum(row, tok, renderer)
        check(
            d.model_input.length == len(v["input_token_ids"]) - 1,
            "Shifted length changed",
        )
        widths.append([d.model_input.length, v["prompt_tokens"], v["target_tokens"]])
    check(
        sum(w[0] for w in widths) == INPUTS[task]
        and c.digest(rel.encode(widths)) == LENGTHS[task],
        "Training token counts changed",
    )
    return spec, {"greedy": eval_spec}


def binding(req, *, prepare=False):
    """Compare every inherited setting against the locked T4 request before handoff."""
    n = req["run_id"]
    check(req == template(n), "Second-draw request changed")
    j = job(n)
    original = r.parent(j)
    bound = a.binding(original)
    train, tests = inspect_data(j["task"], bound, prepare=prepare)
    bound.update(
        job=j,
        dataset=train,
        evaluations=tests,
        forecast_tokens=req["forecast_tokens"].copy(),
    )
    restored = rel.request_summary(bound, False)
    restored.update(
        reviewed_parent_commit=restored.pop("review_commit"),
        protocol=PROPOSAL,
        source_run=original["run_id"],
        **{
            key: req[key]
            for key in (
                "draw",
                "forecast_reference",
                "allowed_rates",
                "rate_rule",
                "forecast_usd",
                "reserve_usd",
            )
        },
    )
    check(restored == req, "Private and registered recipes differ")
    return bound


def review(revision, record=None):
    """The latest audit verdict must unconditionally accept this exact new packet."""
    c.full(revision)
    if record is None:
        rev = (
            c.git(
                "log", "-1", "--format=%H", c.AUDIT, "--", "audit/claude/*/" + VERDICT
            )
            .decode()
            .strip()
        )
        check(bool(rev), "Awaiting Addendum 17 review")
        paths = (
            c.git(
                "diff-tree",
                "--root",
                "--no-commit-id",
                "--no-renames",
                "--name-only",
                "-r",
                c.full(rev),
            )
            .decode()
            .splitlines()
        )
        matches = [p for p in paths if p.endswith("/" + VERDICT)]
        check(len(matches) == 1, "Ambiguous verdict")
        path = matches[0]
        check(
            c.git("cat-file", "blob", c.AUDIT + ":" + path)
            == c.git("cat-file", "blob", rev + ":" + path),
            "Review withdrawn",
        )
    else:
        rev, path = record["revision"], record["audit_file"]
    check(
        re.fullmatch(r"audit/claude/[0-9a-z]+/" + re.escape(VERDICT), path),
        "Invalid Addendum 17 review path",
    )
    proof = c.source(rev, path)
    proof["audit_file"] = proof.pop("path")
    decision = json.loads(c.git("cat-file", "blob", rev + ":" + path))
    c.check_verdict(decision, revision)
    check(
        decision.get("packet", PACKET.name) == PACKET.name, "Different reviewed packet"
    )
    check(record is None or proof == record, "Review changed")
    return proof


def resolve(n, first, revision, proof=None):
    req = template(n)
    check(
        first["analysis_sha256"] == ANALYSIS_SHA and first["results"] == T8,
        "Wrong original comparison",
    )
    return req, {
        "run_id": n,
        "release": revision,
        "review": review(revision, proof),
        "previous_T8": first,
        "request_sha256": fingerprint(req),
        "draw": DRAW,
        "cap_usd": int(CAP),
    }
