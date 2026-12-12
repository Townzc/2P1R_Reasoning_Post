"""Registered Addendum 7 decisions from immutable question labels, with no new model calls."""
import argparse
from itertools import combinations
import json
from math import log2, sqrt
from pathlib import Path

from experiments.p012 import a11_addendum7 as reg, a11_grid as grid
from experiments.p012.a11_grid_data import read
from operations.p012 import a11_addendum6_analysis as previous, a11_addendum7_evidence as evidence
from operations.p012.a11_addendum4_analysis import pct, select_rate
from operations.p012.a11_addendum6_analysis import contrast, compare_tables

SEEDS = (17, 29)
RATES = sorted(reg.RATES)
FROZEN_F1 = dict(zip(reg.F1, (
    (52.83, 52.83, 54.40), (52.75, 48.05, 54.28), (55.22, 55.22, 54.40),
    (53.58, 53.58, 54.40), (55.93, 53.58, 54.40), (57.46, 52.75, 54.40),
), strict=True))
COEFFICIENTS = {"a": 49.697, "b": 1.567, "c": 1.529, "s": -0.821}


def table(values, model, labels, seeds, rates):
    return {lab: {s: {r: values[model, lab, s, r] for r in rates} for s in seeds} for lab in labels}


def positive(stat):
    return stat["classification"] in {"clear", "threshold_met"} and stat["delta_pp"] > 0


def unresolved(stat):
    return stat["classification"] not in {"clear", "threshold_met"}


def h4_replay(reports):
    order, scores, info = evidence.load("h4", reports)
    reference = reports / evidence.PREVIOUS / "ANALYSIS.json"
    expected = read(reference)["metrics"]["greedy"]
    views = {}
    for m in reg.OTHERS:
        name = "h4_" + m
        result = compare_tables(table(scores["greedy"], m, reg.SHAPES, [17], reg.prior.H4_RATES), order)
        if json.loads(json.dumps(result)) != expected[name]:
            raise ValueError("H4 fold selections, estimates, draw digests or intervals differ")
        views[name] = result
    return {"matched": True, "reference_sha256": grid.sha256_file(reference), "seed": 17,
            "questions": len(order), "endpoints": info, "greedy": views}


def edges(views):
    result = {}
    for label, row in views["arms"].items():
        rates = row["common_rates"]
        rate = row["full_test_upper_bound"]["selected_on_all"]
        if rate in (min(rates), max(rates)):
            result[label] = {"rate": rate, "edge": "lower" if rate == min(rates) else "upper"}
    return result


def h5(order, scores):
    g, s = scores["greedy"], scores["sampled"]
    views, shared, lower = {}, 0, 0
    for model in reg.OTHERS:
        pooled = table(g, model, reg.SHAPES, SEEDS, RATES)
        one = table(s, model, reg.SHAPES, [29], RATES)
        view = {"greedy": compare_tables(pooled, order), "sampled": compare_tables(one, order)}
        view["edge_limits"] = {metric: edges(view[metric]) for metric in ("greedy", "sampled")}
        best = {lab: {seed: select_rate(vals, order) for seed, vals in rows.items()} for lab, rows in pooled.items()}
        view["best_by_seed"] = best
        shared += sum(row[17] == row[29] for row in best.values())
        view["seed17_3e-5_descriptive_pct"] = {lab: pct(g[model, lab, 17, 3e-5]) for lab in reg.SHAPES}
        view["sampled_minus_greedy_pp"] = {
            lab: {r: pct(one[lab][29][r]) - pct(pooled[lab][29][r]) for r in RATES} for lab in reg.SHAPES}
        lower += sum(delta < 0 for row in view["sampled_minus_greedy_pp"].values() for delta in row.values())
        views[model] = view
    b, q = reg.OTHERS
    bg, qg = [views[m]["greedy"]["crossfit_contrasts"] for m in (b, q)]
    bs, qs = [views[m]["sampled"]["crossfit_contrasts"] for m in (b, q)]
    decisions = {
        "H5-a": positive(bg["P_minus_K8"]), "H5-b": unresolved(bg["L_minus_R"]),
        "H5-c": positive(qg["P_minus_K8"]), "H5-d": qg["P_minus_K8"]["classification"] == "equivalent",
        "H5-e": positive(qg["K8_minus_R"]), "H5-f": all(positive(v["P_minus_R"]) for v in (bg, qg)),
        "H5-g": unresolved(qg["L_minus_R"]), "H5-h": shared >= 6,
        "H5-i": positive(bs["P_minus_K8"]), "H5-j": positive(qs["P_minus_K8"]),
        "H5-k": unresolved(qs["L_minus_R"]), "H5-l": lower >= 20,
    }
    return {"models": views, "same_best_out_of_8": shared, "sampled_lower_out_of_24": lower, "predictions": decisions}


def formula(p, k, e, a, b, c, s):
    return a + b*log2(p/512) + c*log2(k) + s*log2(e/2)


def f1(order, scores):
    def get(metric, name):
        return scores[metric][reg.ANCHOR, name, 17, 3e-6]
    rows = {}
    for (p, k, e), targets in FROZEN_F1.items():
        lab = f"p{p}_k{k}_e{e}"
        actual = pct(get("greedy", lab))
        errors = {name: actual - pred for name, pred in zip(("formula", "repeat", "nearest"), targets)}
        rows[lab] = {"shape": [p, k, e], "greedy_pct": actual, "sampled_pct": pct(get("sampled", lab)),
                     "formula_from_coefficients_pct": formula(p, k, e, **COEFFICIENTS),
                     "frozen_predictions_pct": dict(zip(errors, targets)), "errors_pp": errors,
                     "hit": abs(errors["formula"]) <= 4}
    def rmse(items, names):
        return {n: sqrt(sum(row["errors_pp"][n]**2 for row in items) / len(items)) for n in names}
    full = rmse(list(rows.values()), ("formula", "repeat", "nearest"))
    multiple = rmse([row for row in rows.values() if row["shape"][1] > 1], ("formula", "repeat", "nearest"))
    test = contrast({17: get("sampled", "p4096_k4_e2")}, {17: get("sampled", "P")}, order)
    decisions = {"F1-a": sum(row["hit"] for row in rows.values()) >= 5, "F1-b": rows["p4096_k1_e1"]["hit"],
                 "F1-c": full["formula"] < full["nearest"], "F1-d": multiple["formula"] < multiple["repeat"],
                 "F1-e": test["delta_pp"] > 0 and test["ci_excludes_zero"]}
    return {"cells": rows, "coefficients": COEFFICIENTS, "rmse_pp": full, "rmse_k_gt_1_pp": multiple,
            "sampled_4096_4_minus_P": test, "predictions": decisions}


def t2(order, scores):
    views = {}
    labs = ("P", "S2", "S4", "K8")
    for m in reg.OTHERS:
        values = table(scores["greedy"], m, labs, [17], (3e-6, 1e-5))
        views[m] = compare_tables(values, order, tuple(combinations(labs, 2)))
        views[m]["edge_limits"] = edges(views[m])
    b, q = [views[m]["crossfit_contrasts"] for m in reg.OTHERS]
    decisions = {"T2-a": unresolved(b["P_minus_S2"]), "T2-b": b["S4_minus_K8"]["delta_pp"] >= 0,
                 "T2-c": unresolved(q["P_minus_S2"]), "T2-d": positive(q["P_minus_S4"])}
    return {"models": views, "predictions": decisions}


def m1(order, scores):
    g = scores["greedy"]
    left, right = reg.ANCHOR, "qwen_instruct"
    views, decisions, best, maximum = {}, {}, [], 0
    if len(order) != 5000:
        raise ValueError("M1 needs 5,000 questions")
    def correct(model, label, rate):
        return sum(g[model, label, 17, rate].values())
    for model in (left, right):
        inputs = table(g, model, reg.SHAPES, [17], RATES)
        decisions[model] = {}
        for lab, seeds in inputs.items():
            counts = {r: correct(model, lab, r) for r in RATES}
            triggered = reg.upper_open(counts)
            decisions[model][lab] = {"correct": counts, "open_3e-5": triggered}
            if triggered:
                seeds[17][3e-5] = g[model, lab, 17, 3e-5]
            elif (model, lab, 17, 3e-5) in g:
                raise ValueError("Untriggered M1 upper endpoint")
            if model == right:
                maximum = max(maximum, *(sum(v.values()) for v in seeds[17].values()))
        v = compare_tables(inputs, order)
        v["edge_limits"] = edges(v)
        views[model] = v
        best.extend(row["full_test_upper_bound"]["selected_on_all"] for row in v["arms"].values())
    llama, qwen = [views[m]["crossfit_contrasts"] for m in (left, right)]
    def gap(rate):
        return correct(right, "L", rate) - correct(right, "R", rate)
    predictions = {
        "M1-a": correct(left, "R", 3e-6) - correct(left, "R", 1e-5) >= 150,
        "M1-b": unresolved(llama["P_minus_L"]), "M1-c": unresolved(llama["L_minus_R"]),
        "M1-d": positive(llama["P_minus_R"]), "M1-e": maximum <= 2596 - 150,
        "M1-f": unresolved(qwen["P_minus_L"]), "M1-g": gap(1e-5) - gap(3e-6) >= 200,
        "M1-h": sum(rate < 1e-5 for rate in best) >= 6,
    }
    return {"models": views, "upper_bound_decisions": decisions, "best_below_1e-5_out_of_8": sum(r < 1e-5 for r in best),
            "qwen_untuned_pct": 51.92, "qwen_best_trained_pct": maximum/50, "predictions": predictions}


BLOCKS = {"h5": h5, "f1": f1, "t2": t2, "m1": m1}


def analyze(block, index, reports=grid.REPORT):
    order, scores, info = evidence.load(block, reports, read(index), index.parent)
    result = previous.available(lambda: BLOCKS[block](order, scores))
    return {"protocol": reg.data.PROTOCOL, "block": block, "endpoints": info, **result}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--h4-replay", action="store_true")
    mode.add_argument("--block", choices=BLOCKS)
    p.add_argument("--index", type=Path)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.block and not args.index:
        p.error("Need the published result index for the selected block")
    result = h4_replay(grid.REPORT) if args.h4_replay else analyze(args.block, args.index)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
