"""Qwen scale comparisons using the registered paired greedy and eight-draw estimators."""
import argparse
import json
from pathlib import Path

from experiments.p012 import a11_grid as grid, a11_s5 as reg, a11_addendum8 as numeric
from experiments.p012.a11_grid_data import read
from operations.p012 import a11_addendum7_analysis as previous, a11_addendum7_evidence as evidence
from operations.p012.a11_addendum4_analysis import pct
from operations.p012.a11_addendum6_analysis import compare_tables, available
from operations.p012.a11_addendum7_analysis import edges, positive, unresolved
from operations.p012.a11_addendum8_analysis import PREVIOUS, cleared

METRICS = ("greedy", "sampled")
MIDDLE = "qwen_instruct"


def fitted(order, points, seed=17):
    return compare_tables({a: {seed: rates} for a, rates in points.items()}, order)


def h5_replay(reports):
    root = reports / PREVIOUS
    path = root / "h5/ANALYSIS.json"
    order, scores, info = evidence.load("h5", reports, read(root / "H5_INDEX.json"), root)
    old = read(path)
    expected = old["models"][MIDDLE]
    result = previous.h5(order, scores)["models"][MIDDLE]
    if json.loads(json.dumps(result)) != expected or info != old["endpoints"]:
        raise ValueError("H5 labels, selections, contrasts, estimates or intervals differ")
    values = scores["sampled"]
    sampled = fitted(order, {a: {r: values[MIDDLE, a, 29, r] for r in previous.RATES} for a in numeric.SHAPES}, 29)
    if json.loads(json.dumps(sampled)) != expected["sampled"]:
        raise ValueError("S5 single-seed estimator disagrees with H5")
    return {"matched": True, "reference_sha256": grid.sha256_file(path), "questions": len(order),
            "verified_qwen_endpoints": sum(MIDDLE in k for k in info), MIDDLE: result}


def h4_reference(reports):
    scores, endpoints, order = {}, {}, None
    for a, shape in numeric.SHAPES.items():
        scores[a] = {}
        for rate in numeric.prev.prior.H4_RATES:
            arm = grid.Arm("h4", MIDDLE, "gsm8k", *shape, lr=rate)
            ids, values, info = evidence.historical(reports, arm)
            if order is not None and order != ids:
                raise ValueError("H4 question IDs differ")
            order = ids
            scores[a][rate] = values["greedy"]
            endpoints[numeric.key(arm, 17)] = info
    greedy = fitted(order, scores)
    ref = reports / evidence.PREVIOUS / "ANALYSIS.json"
    if json.loads(json.dumps(greedy)) != read(ref)["metrics"]["greedy"]["h4_qwen_instruct"]:
        raise ValueError("Published H4 reference differs")
    return order, {"seed": 17, "reference_sha256": grid.sha256_file(ref), "greedy": greedy,
                   "edge_limits": edges(greedy), "endpoints": endpoints}


def predictions(models):
    small, mid, large = (models[m]["greedy"]["crossfit_contrasts"] for m in (reg.SMALL, MIDDLE, reg.LARGE))
    s, b = (models[m]["sampled"]["crossfit_contrasts"] for m in (reg.SMALL, reg.LARGE))
    chosen = models[reg.LARGE]["greedy"]["arms"]
    return {
        "S5-a": positive(small["P_minus_L"]), "S5-b": positive(small["P_minus_R"]),
        "S5-c": positive(small["K8_minus_R"]), "S5-d": positive(large["P_minus_R"]),
        "S5-e": positive(large["K8_minus_R"]), "S5-f": unresolved(large["P_minus_L"]),
        "S5-g": small["P_minus_L"]["delta_pp"] > mid["P_minus_L"]["delta_pp"] > large["P_minus_L"]["delta_pp"],
        "S5-h": all(unresolved(v["L_minus_R"]) for v in (small, large)),
        "S5-i": all(positive(v[k]) == positive(w[k]) for v, w, k in
                    ((s, small, "P_minus_L"), (s, small, "P_minus_R"), (b, large, "P_minus_R"))),
        "S5-j": models[reg.SMALL]["untuned_greedy_pct"] < 45 and models[reg.LARGE]["untuned_greedy_pct"] > 65,
        "S5-k": sum(row["full_test_upper_bound"]["selected_on_all"] <= 3e-6 for row in chosen.values()) >= 3,
    }


def model_view(model, order, points, untuned, slow):
    decisions = {}
    for lab, rows in points["greedy"].items():
        rates = reg.RATES[:2] if slow else reg.RATES
        counts = {r: sum(rows[r].values()) for r in rates}
        added = reg.boundary(model, lab, counts, slow)
        decisions[lab] = {"greedy_correct": counts, "extra_rate": added}
        expected = set(rates) | ({added} if added else set())
        for metric in METRICS:
            actual = set(points[metric][lab])
            if actual - expected:
                raise ValueError("Untriggered S5 cell")
            if expected - actual:
                raise KeyError((model, lab, sorted(expected - actual)))
    view = {metric: fitted(order, points[metric]) for metric in METRICS}
    view["edge_limits"] = {metric: edges(view[metric]) for metric in METRICS}
    view["untuned_greedy_pct"] = pct(untuned)
    view["crossfit_greedy_minus_untuned_pp"] = {
        lab: row["crossfit_accuracy_pct"] - pct(untuned) for lab, row in view["greedy"]["arms"].items()}
    view["pct_by_rate"] = {m: {a: {r: pct(v) for r, v in data.items()}
                               for a, data in points[m].items()} for m in METRICS}
    view["boundary_decisions"] = decisions
    return view


def analyze(path, reports=grid.REPORT):
    order, reference = h4_reference(reports)
    index = read(path)
    points = {m: {k: {a: {} for a in numeric.SHAPES} for k in METRICS} for m in reg.REPOS}
    bases, info, trial = {}, {}, None
    for a, key, (ids, values, diag) in cleared(index, path.parent, "s5"):
        if ids != order:
            raise ValueError("S5 and H4 question orders differ")
        info[key] = diag
        if not a.p:
            bases[a.model] = values["greedy"]
            continue
        lab = evidence.label(a)
        for metric in METRICS:
            points[a.model][metric][lab][a.lr] = values[metric]
        if a.model == reg.LARGE and lab == "P" and a.lr == 3e-6:
            row = index["endpoints"][key]
            trial = reg.trial_timing(*(evidence.within(path.parent, row["evidence"][k]) for k in METRICS),
                                     a, row["science_commit"])
    models = {MIDDLE: reference}
    for m in reg.REPOS:
        if m == reg.LARGE and trial is None:
            models[m] = {"pending": "3B time trial"}
        else:
            models[m] = available(lambda: model_view(m, order, points[m], bases[m],
                                                      m == reg.LARGE and trial["two_rates_only"]))
    return {"protocol": numeric.PROTOCOL, "block": "s5", "questions": len(order), "primary": "greedy",
            "endpoints": info, "time_trial": trial, "models": models, **available(lambda: {"predictions": predictions(models)})}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--h5-replay", action="store_true")
    mode.add_argument("--index", type=Path)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = h5_replay(grid.REPORT) if args.h5_replay else analyze(args.index)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
