"""T8 registration and learning-rate selection. Only the seed 17 holdout enters selection."""

from __future__ import annotations

import json
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

from operations.p012 import a11_addendum11_release as rel
from operations.p012 import a11_addendum11_t45_analysis as history
from operations.p012 import a11_addendum11_tinker as a
from operations.p012 import a11_addendum13_common as c
from operations.p012.a11_addendum11_pilot_data import check, fingerprint

PROTOCOL = "85f3785480fa0ca4d29472b0d69373839fb7bde2"
DOCUMENT = "audit/claude/20261226i/P012_AMENDMENT_11_ADDENDUM_15.md"
PARENT = "7430a4a31df872697b22a605b2fbc9370f0c3e81"
REVIEW = c.ROOT / "amendment11_addendum15_review_v1"
OUT = c.ROOT / "amendment11_addendum15_results_v1"
CAP = D("280")
MARGIN = D("1.5")
PRICES = dict(prefill="0.10", sample="0.50", train="0.737")
LOW = 1.635e-5
TASKS = ("gsm8k", "math")
ARMS = "RPL"
N = dict(gsm8k=1319, math=5000)
CODE = [Path("operations/p012/a11_addendum15" + s + ".py") for s in ("", "_registry", "_analysis")] + [
    Path("tests/test_p012_a11_addendum15.py")
]
DEPS = [
    Path("operations/p012/a11_addendum" + s + ".py")
    for s in (
        "13",
        "13_common",
        "11_ledger",
        "11_tinker",
        "11_release",
        "11_t4_prior",
        "11_t45_analysis",
        "11_t1_analysis",
        "11_pilot_data",
        "9_analysis",
        "9_publish",
        "9_evidence",
        "12_note2",
        "12_note2_ledger",
    )
] + [
    Path("experiments/p012/" + s + ".py")
    for s in (
        "a11_addendum9_t12",
        "tinker_lora",
        "training_config",
        "evaluation",
        "scoring",
        "vendor/li_math",
    )
]


def candidates(arm):
    check(arm in tuple(ARMS), "Unknown allocation")
    return tuple(sorted((*history.RATES, *(() if arm == "L" else (LOW,)))))


def choose(arm, counts):
    check(
        set(counts) == set(candidates(arm))
        and all(type(v) is int and 0 <= v <= 500 for v in counts.values()),
        "Incomplete or invalid seed-17 holdout",
    )
    return min(counts, key=lambda lr: (-counts[lr], lr))


def name(step, task, arm):
    suffix = {1: "low_s17", 2: "long_low_s17", 3: "selected_s29"}[step]
    return f"a11_15_t8_4b_{task}_{arm.lower()}_{suffix}"


def plan():
    indices = (
        [(1, t, k) for k in "RP" for t in TASKS]
        + [(2, "math", "R")]
        + [(3, t, k) for t in ("math", "gsm8k") for k in ARMS]
    )
    return {
        name(i, t, k): dict(
            run_id=name(i, t, k),
            block="T8",
            stage=i,
            model=a.M4,
            kind="long" if i == 2 else "main",
            task=t,
            cell=k,
            seed=29 if i == 3 else 17,
            learning_rate=None if i == 3 else LOW,
        )
        for i, t, k in indices
    }


def job(run_id):
    check(run_id in plan(), "Unknown T8 run")
    return plan()[run_id]


def parent(j):
    if j["stage"] == 2:
        return a.schedule("a11_9_t1_long_r_s17")
    return a.schedule(f"a11_11_t4_4b_{j['task']}_{j['cell'].lower()}_lr4905em8_s17")


def fresh_tokens(ref):
    with ZipFile(a.reference(ref)) as z:
        sampled = json.loads(z.read("evaluation/USAGE.json"))["sampling"]
        return dict(
            train=json.loads(z.read("training/USAGE.json"))["training_input_tokens"],
            prefill=sampled["prefill_tokens_uncached_upper"],
            sample=sampled["completion_tokens"],
        )


def adjust(req, j):
    req = deepcopy(req)
    if j["stage"] == 3:
        del req["evaluations"]["holdout500"]
        req["evaluations"]["greedy"]["seed"] = 29
        req["forecast_tokens"] = fresh_tokens(parent(j))
    req.update(j, protocol=PROTOCOL, source_run=parent(j)["run_id"])
    req["allowed_rates"] = list(candidates(j["cell"])) if j["stage"] == 3 else [LOW]
    req["rate_rule"] = (
        "maximize seed 17 holdout500 correct, then minimize rate" if j["stage"] == 3 else "fixed"
    )
    req["reviewed_parent_commit"] = req.pop("review_commit")
    req["forecast_usd"] = str(a.cost(req["forecast_tokens"], PRICES))
    req["reserve_usd"] = str(MARGIN * D(req["forecast_usd"]))
    return req


def template(j):
    old = parent(j)
    path = rel.BASE / old["run_id"] / "REQUEST.json"
    req = c.read(path)
    check(
        all(req[k] == v for k, v in old.items())
        and req["code_sha256"] == a.OLD_SHA
        and req["reviewed_science_commit"] == a.SCIENCE
        and req["thinking"] is False
        and req["rank"] == 32
        and req["dose"] == a.grid_dose(j["cell"]),
        "Changed parent recipe",
    )
    return adjust(req, j)


def private_binding(req):
    """Verify content and row counts in the locked T1/T4 environment, without submitting anything."""
    j = job(req["run_id"])
    check(
        req == dict(template(j), learning_rate=req["learning_rate"])
        and req["learning_rate"] in req["allowed_rates"],
        "Unregistered rate or modified recipe",
    )
    bound = a.binding(parent(j))
    check(
        adjust(rel.request_summary(bound, False), j) == template(j), "Private and public requests differ"
    )
    if j["stage"] == 3:
        del bound["evaluations"]["holdout500"]
        bound["forecast_tokens"] = fresh_tokens(parent(j))
    bound["job"] = dict(j, learning_rate=req["learning_rate"])
    return bound


def old_jobs():
    return [j for j in a.plan() if j["block"] == "T4"] + history.history.plan()


def historical():
    """Freeze the 18 existing holdouts and two long comparators at the pre-T8 data cut."""
    old = old_jobs() + [a.schedule("a11_9_t1_long_" + k + "_s17") for k in "lr"]
    check(len({j["run_id"] for j in old}) == 20, "Wrong prior panel")
    paths = []
    digests = {}
    for j in old:
        key = j["run_id"]
        folder = rel.BASE / key
        result = c.read(folder / "RESULT.json")
        req = c.read(folder / "REQUEST.json")
        check(
            result["run_id"] == key and all(req[k] == v for k, v in j.items()), "Prior request identity"
        )
        files = result["files_sha256"]
        check(
            all(Path(k).name == k and a.sha256_file(folder / k) == v for k, v in files.items()),
            "Prior file changed",
        )
        paths.append(folder / "RESULT.json")
        digests[key] = a.sha256_file(folder / "RESULT.json")
    c.anchored(PARENT, paths)
    return digests


def holdout(folder, j, base):
    """This function opens the request, published digest and validation labels only."""
    req = c.read(folder / "REQUEST.json")
    info = c.read(folder / "RESULT.json")
    path = folder / "holdout500.jsonl"
    hashes = info["files_sha256"]
    check(
        j["seed"] == 17
        and all(req[k] == v for k, v in j.items())
        and info["run_id"] == j["run_id"]
        and hashes["holdout500.jsonl"] == a.sha256_file(path)
        and hashes["REQUEST.json"] == a.sha256_file(folder / "REQUEST.json")
        and req["dataset_sha256"] == base["dataset_sha256"]
        and req["evaluations"]["holdout500"] == base["evaluations"]["holdout500"],
        "Holdout source mismatch",
    )
    rows = a.t.jsonl(path)
    check(
        len(rows) == 500
        and all(
            r["position"] == i + 1 and r["seed"] == 17 + i and type(r["correct"]) is bool
            for i, r in enumerate(rows)
        ),
        "Invalid holdout panel",
    )
    n = sum(r["correct"] for r in rows)
    check(n == info["evaluations"]["holdout500"]["correct"], "Holdout count mismatch")
    return dict(
        run_id=j["run_id"], rate=j["learning_rate"], correct=n, rows_sha256=hashes["holdout500.jsonl"]
    )


def prior_counts(task, arm):
    base = c.read(rel.BASE / parent(dict(stage=1, task=task, cell=arm))["run_id"] / "REQUEST.json")
    rows = [
        holdout(rel.BASE / j["run_id"], j, base)
        for j in old_jobs()
        if j["task"] == task and j["cell"] == arm
    ]
    check(
        len(rows) == 3 and {r["rate"] for r in rows} == set(history.RATES),
        "Incomplete historical holdout",
    )
    return base, rows


def resolve(run_id, release):
    j = job(run_id)
    req = template(j)
    if j["stage"] != 3:
        return req, None
    task, arm = j["task"], j["cell"]
    base, rows = prior_counts(task, arm)
    if arm != "L":
        src = job(name(1, task, arm))
        path = OUT / src["run_id"]
        rev = c.published(
            path / "RESULT.json", [path / x for x in ("REQUEST.json", "holdout500.jsonl", "GATE.json")]
        )
        c.git("merge-base", "--is-ancestor", release, rev)
        check(
            c.read(path / "REQUEST.json") == template(src)
            and c.read(path / "GATE.json")["release"] == release,
            "Wrong validation release",
        )
        rows.append(dict(holdout(path, src, base), release=rev))
    values = {p["rate"]: p["correct"] for p in rows}
    check(len(values) == len(rows), "Duplicate candidate")
    req["learning_rate"] = choose(arm, values)
    return req, dict(
        task=task,
        cell=arm,
        seed=17,
        selected=req["learning_rate"],
        validation=sorted(rows, key=lambda r: r["rate"]),
        request_sha256=fingerprint(req),
    )
