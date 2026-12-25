"""Offline Note 1 analysis from verified compact records. No model or network calls.

analyze(rows, c1_rows=(), m2_rows=()) takes three iterables of dictionaries.

* rows contains task, model, draw, arm, lr and epoch as in an Addendum 9
  checkpoint. For untuned M1 use arm="base", lr=0, epoch=0 and one of the
  three draw IDs. Supply identity="original" or "sha256_replay". Replays
  require identical weights_sha256 and original_weights_sha256, each a digest
  or a complete {shard_name: digest} mapping from the evidence verifier.
  Missing or mismatched identity excludes that record and is reported.
  m1={"train": totals, "held": totals}, where totals has target_tokens,
  correct and loss_sum. Supply the split totals from checked per-example
  records. m3={test_question_id: 0 or 1} for one MATH draw per question.
  The two metrics may arrive separately for the same checkpoint.
* c1_rows are unchanged C1 row.json records. Only validation counts select L.
* m2_rows has one summary per (task, model), with validation mapping the
  three prompt names to counts out of 500, selected, and test_correct.
  The test result must be for the validation winner. Omit it while pending.

Unresolved predictions are null, including conjunctive predictions that still
lack a required setting. The CLI takes a JSON object with these same keys.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re

from operations.p012 import a11_addendum9_analysis as c1

LR = 3e-6
DRAWS = c1.DRAWS
PROMPTS = ("omi2", "li_release_math", "custom")
SETTINGS = tuple((t, m) for t in c1.GRIDS for m in c1.MODELS)
FIELDS = ("task", "model", "draw", "arm", "lr", "epoch")
PREDICTIONS = {"N1-a": 0.80, "N1-b": 0.80, "N1-c": 0.75,
               "N2-a": 0.75, "N2-b": 0.40, "N3-a": 0.75, "N3-b": 0.85}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def describe(key):
    return dict(zip(FIELDS, key, strict=True))


def coordinate(row):
    task, model, d, a, lr, e = key = tuple(row[k] for k in FIELDS)
    require((task, model) in SETTINGS and d in DRAWS and type(d) is int and type(e) is int,
            "Unexpected student, task, draw or epoch")
    require((a == "base" and lr == 0 and e == 0) or
            (a in c1.ARMS and lr in c1.GRIDS[task] + c1.OUTER[task] and e in c1.EPOCHS[a]),
            "Unregistered arm, learning rate or snapshot")
    require(row.get("training_seed", 17) == 17, "Wrong C1 training seed")
    return key


def valid_hash(value):
    def digest(s):
        return isinstance(s, str) and re.fullmatch("[a-f0-9]{64}", s) is not None
    return digest(value) or (isinstance(value, dict) and bool(value) and all(
        isinstance(name, str) and bool(name) and digest(v) for name, v in value.items()))


def identity_status(row):
    """Compare the actual model weights, never a loss trace or a score proxy."""
    kind = row.get("identity")
    actual = row.get("weights_sha256")
    expected = row.get("original_weights_sha256")
    if kind not in ("original", "sha256_replay"):
        return "unverified_identity"
    if kind == "original" and actual is None and expected is None:
        return "original"
    if kind == "original" and expected is None and valid_hash(actual):
        return "original"
    if not valid_hash(actual) or not valid_hash(expected):
        return "missing_or_invalid_weight_digest"
    return kind if actual == expected else "weight_digest_mismatch"


def totals(parts):
    """Sum counts and loss first. Never take an unweighted mean of file accuracies."""
    n = hits = 0
    losses = []
    for part in parts:
        tokens, correct, loss = (part[k] for k in ("target_tokens", "correct", "loss_sum"))
        require(type(tokens) is int and tokens > 0 and type(correct) is int and 0 <= correct <= tokens,
                "Invalid M1 token counts")
        require(type(loss) in (int, float) and math.isfinite(loss) and loss >= 0,
                "Invalid M1 token loss")
        n += tokens
        hits += correct
        losses.append(loss)
    require(n > 0, "No observed M1 tokens")
    loss = math.fsum(losses)
    return dict(target_tokens=n, correct=hits, loss_sum=loss, accuracy_pct=100*hits/n, loss_per_token=loss/n)


def only_bits(values, task, question_ids):
    require(isinstance(values, dict) and len(values) == c1.N[task]
            and all(type(x) in (int, bool) and x in (0, 1) for x in values.values()),
            "Expected one binary outcome for every test question")
    if task in question_ids:
        require(question_ids[task] == values.keys(), "Test IDs are not paired")
    else:
        question_ids[task] = set(values)


def collect(rows, question_ids):
    m1, m3, included, excluded = {}, {}, [], []
    known = {}
    for row in rows:
        key = coordinate(row)
        metrics = [k for k in ("m1", "m3") if row.get(k) is not None]
        status = identity_status(row)
        receipt = dict(**describe(key), metrics=metrics, identity=row.get("identity"), status=status)
        if status not in ("original", "sha256_replay"):
            excluded.append(receipt)
            continue
        require(metrics, "Need at least one Note 1 measurement")
        actual = row.get("weights_sha256")
        if actual is not None:
            require(known.setdefault(key, actual) == actual, "M1 and M3 use different weights")
            receipt["weights_sha256"] = actual
        if status == "sha256_replay":
            receipt["original_weights_sha256"] = row["original_weights_sha256"]
        if "m1" in metrics:
            require(key not in m1, "Duplicate M1 endpoint")
            require(set(row["m1"]) == {"train", "held"}, "Need both M1 splits")
            m1[key] = {s: totals([row["m1"][s]]) for s in ("train", "held")}
        if "m3" in metrics:
            t, _, _, arm, lr, e = key
            require(t == "math" and lr == LR and arm in c1.ARMS and e == c1.EPOCHS[arm][-1],
                    "M3 requires a final MATH checkpoint at 3e-6")
            require(key not in m3, "Duplicate M3 endpoint")
            only_bits(row["m3"], t, question_ids)
            m3[key] = row["m3"]
        included.append(receipt)
    return m1, m3, {"included": included, "excluded": excluded}


def training(m1, c1_index):
    # The three-rate core, all untuned draws, and observed external rates.
    expected = {(t, m, d, a, lr, e) for t, m in SETTINGS for d in DRAWS for a in c1.ARMS
                for lr in c1.GRIDS[t] for e in c1.EPOCHS[a]}
    expected.update((t, m, d, "base", 0, 0) for t, m in SETTINGS for d in DRAWS)
    for t, m, _, a, lr, _ in set(c1_index) | set(m1):
        if a != "base" and lr in c1.OUTER[t]:
            expected.update((t, m, d, a, lr, e) for d in DRAWS for e in c1.EPOCHS[a])
    by_draw = [{**describe(k), **m1[k]} for k in sorted(m1)]
    grouped = defaultdict(dict)
    for (t, m, d, a, lr, e), row in m1.items():
        grouped[t, m, a, lr, e][d] = row
    aggregate, per_setting = {}, []
    for key, group in sorted(grouped.items()):
        if set(group) == set(DRAWS):
            aggregate[key] = {s: totals(group[d][s] for d in DRAWS) for s in ("train", "held")}

    def at_least(row, threshold):
        if row:
            return 100*row["train"]["correct"] >= threshold*row["train"]["target_tokens"]
        return None

    for t, m in SETTINGS:
        l = aggregate.get((t, m, "L", LR, 2))
        r8 = aggregate.get((t, m, "R", LR, 8))
        r16 = aggregate.get((t, m, "R", LR, 16))
        below = None
        if l and r16:
            x, y = r16["held"], l["held"]
            below = x["correct"]*y["target_tokens"] < y["correct"]*x["target_tokens"]
        per_setting.append(dict(task=t, model=m, conditions={"N1-a": at_least(l, 85),
                            "N1-b": at_least(r8, 97), "N1-c": below}))
    preds = {}
    for name in ("N1-a", "N1-b", "N1-c"):
        flags = [r["conditions"][name] for r in per_setting]
        preds[name] = all(flags) if None not in flags else None
    pooled = [dict(task=t, model=m, arm=a, lr=r, epoch=e, **row) for (t, m, a, r, e), row in aggregate.items()]
    report = {"by_draw": by_draw, "pooled": pooled, "per_setting": per_setting,
              "missing_core_and_known_extensions": [describe(k) for k in sorted(expected-m1.keys())]}
    return report, preds


def select_prompt(validation):
    require(set(validation) == set(PROMPTS), "Need all three prompt counts")
    return max(PROMPTS, key=lambda p: c1.checked_count(validation[p]))


def primary_l(task, model, c1_index):
    """C1 §2.5 and §2.6.1 restricted to L, with no access to the test labels."""
    original = set(c1.GRIDS[task])
    by_draw = {d: {lr: c1.checked_count(row["val_correct"]) for (t, m, draw, a, lr, _), row in c1_index.items()
                   if (t, m, draw, a) == (task, model, d, "L")} for d in DRAWS}
    first = by_draw[DRAWS[0]]
    if not original <= first.keys():
        return None
    extra = c1.outer_rate(task, {r: first[r] for r in original})
    rates = original | ({extra} if extra else set())
    require(all(counts.keys() <= rates for counts in by_draw.values()), "Untriggered L rate")
    if not all(counts.keys() == rates for counts in by_draw.values()):
        return None
    return {d: c1.best(counts) for d, counts in by_draw.items()}


def prompts(m2_rows, c1_index):
    results, preds = {}, {"N2-a": None, "N2-b": None}
    for row in m2_rows:
        t, m = key = row["task"], row["model"]
        require(key in SETTINGS and key not in results, "Unknown or duplicate prompt setting")
        validations = row["validation"]
        winner = select_prompt(validations)
        require(row["selected"] == winner, "Prompt choice differs from the frozen validation rule")
        n, count = c1.N[t], row.get("test_correct")
        result = results[key] = dict(task=t, model=m, validation=validations, selected=winner,
                                     test_correct=count, test_questions=n, test_accuracy_pct=None, primary_L=None)
        if count is None:
            continue
        require(type(count) is int and 0 <= count <= n, "Invalid test count")
        result["test_accuracy_pct"] = 100*count/n
        primary = (t, m) == ("math", c1.LI)
        if primary:
            preds["N2-a"] = 100*count >= 25*n
        selected = primary_l(t, m, c1_index)
        if selected is None:
            continue
        hits = sum(sum(c1_index[t, m, d, "L", r, 2]["greedy"].values()) for d, r in selected.items())
        diff = hits-len(DRAWS)*count
        denom = n*len(DRAWS)
        result["primary_L"] = dict(selected_rates=selected, correct=hits, observations=denom,
                                   pooled_accuracy_pct=100*hits/denom, minus_untuned_pp=100*diff/denom)
        if primary:
            preds["N2-b"] = 100*diff >= 3*denom
    return {"settings": list(results.values()), "missing": [dict(task=t, model=m) for t, m in SETTINGS
            if (t, m) not in results or results[t, m]["test_correct"] is None]}, preds


def sampling(m3, ids):
    by_model, missing = {}, []
    preds = {"N3-a": None, "N3-b": None}
    order = sorted(ids)
    for model in c1.MODELS:
        arms, contrasts = {}, {}
        values = {}
        for a in c1.ARMS:
            hits = {}
            for d in DRAWS:
                key = ("math", model, d, a, LR, c1.EPOCHS[a][-1])
                if key not in m3:
                    missing.append(describe(key))
                    continue
                values[d, a] = m3[key]
                hits[d] = sum(m3[key].values())
            arms[a] = {"correct": hits, "accuracy_pct": {d: 100*x/len(order) for d, x in hits.items()},
                       "pooled_pct": 100*sum(hits.values())/(3*len(order)) if len(hits) == 3 else None}
        for high, low in c1.PAIRS[:5]:
            name = high+"_minus_"+low
            diffs = {d: [int(values[d, high][i])-int(values[d, low][i]) for i in order]
                     for d in DRAWS if (d, high) in values and (d, low) in values}
            if len(diffs) < 3:
                contrasts[name] = {"by_draw": {d: c1.bootstrap(v) for d, v in diffs.items()}, "pooled": None}
                continue
            contrasts[name] = c1.contrast(diffs, 1)
            # A generic C1 classification adds a sign-consistency rule. Note 1
            # instead uses its own thresholds below, with the same CI machinery.
            pooled = contrasts[name]["pooled"]
            pooled.pop("classification")
            if model == c1.LI:
                numerator = 100*sum(sum(v) for v in diffs.values())
                denom = 3*len(order)
                if name == "L_minus_R":
                    preds["N3-a"] = numerator >= 3*denom and pooled["ci_excludes_zero"]
                if name == "P_minus_L":
                    preds["N3-b"] = abs(numerator) <= 3*denom
        by_model[model] = {"arms": arms, "contrasts": contrasts}
    return {"by_model": by_model, "missing": missing}, preds


def analyze(rows, c1_rows=(), m2_rows=()):
    question_ids, c1_index = {}, {}
    for row in c1_rows:
        key = coordinate(row)
        require(key not in c1_index and key[3] != "base", "Unexpected C1 row")
        c1.checked_count(row["val_correct"])
        only_bits(row["greedy"], row["task"], question_ids)
        c1_index[key] = row
    m1, m3, provenance = collect(rows, question_ids)
    tokens, n1 = training(m1, c1_index)
    prompt_report, n2 = prompts(m2_rows, c1_index)
    sample_report, n3 = sampling(m3, question_ids.get("math", set()))
    return {"c1_protocol": c1.PROTOCOL, "fixed_rate": LR, "draws": DRAWS, "prompt_priority": PROMPTS,
            "bootstrap": {"seed": c1.SEED, "replicates": c1.REPLICATES, "generator": "PCG64",
                          "unit": "paired test question", "pooled": "mean over three draws before resampling",
                          "quantile": "linear", "confidence": 0.95},
            "identity": provenance, "m1": tokens, "m2": prompt_report, "m3": sample_report,
            "predictions": {**n1, **n2, **n3}, "registered_confidence": PREDICTIONS}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = analyze(**json.loads(args.input.read_bytes()))
    with args.output.open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
