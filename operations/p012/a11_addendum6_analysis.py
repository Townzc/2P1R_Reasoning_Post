"""Addendum 6 analysis from released question-level evidence. No generation or scoring."""

import argparse
from itertools import combinations
import json
from pathlib import Path

from experiments.p012 import a11_addendum6 as reg, a11_grid as grid
from experiments.p012.a11_grid_data import read
from operations.p012.a11_addendum4_analysis import PAIRS, fractional_contrast, pct, select_rate
from operations.p012.a11_addendum6_evidence import load_packets


def mean_questions(vectors, order):
    if not vectors or any(set(v) != set(order) for v in vectors):
        raise ValueError("Unpaired question IDs")
    return {q: sum(v[q] for v in vectors) / len(vectors) for q in order}


def apply_rates(table, order, odd, even):
    return {q: table[odd if i % 2 else even][q] for i, q in enumerate(order)}


def fit(tables, order):
    """All seeds use the same opposite-fold rates, selected on their per-question mean."""
    common = sorted(set.intersection(*(set(t) for t in tables.values())))
    if not common or len(set(order)) != len(order) or len(order) < 2:
        raise ValueError("Need common completed rates and two nonempty folds")
    means = {r: mean_questions([t[r] for t in tables.values()], order) for r in common}
    odd, even = select_rate(means, order[::2]), select_rate(means, order[1::2])
    best = select_rate(means, order)
    fitted = {s: apply_rates(t, order, odd, even) for s, t in tables.items()}
    upper = {s: t[best] for s, t in tables.items()}
    info = {"common_rates": common, "selection": {"odd_questions": len(order[::2]), "even_questions": len(order[1::2]),
            "selected_on_odd_applied_to_even": odd, "selected_on_even_applied_to_odd": even},
            "crossfit_accuracy_pct": pct(mean_questions(list(fitted.values()), order)),
            "full_test_upper_bound": {"selected_on_all": best, "accuracy_pct": pct(means[best])}}
    return fitted, upper, info


def verdict(stats, seed_points):
    threshold = stats["abs_delta_at_least_3pp"] and stats["ci_excludes_zero"]
    if len(seed_points) == 1:
        return "threshold_met" if threshold else "below_threshold"
    if set(seed_points) != {17, 29}:
        raise ValueError("Unexpected training seeds")
    if threshold and seed_points[17] * seed_points[29] > 0:
        return "clear"
    if -3 < stats["lower95_pp"] and stats["upper95_pp"] < 3:
        return "equivalent"
    return "indeterminate"


def contrast(high, low, order):
    if high.keys() != low.keys():
        raise ValueError("Unpaired training seeds")
    stats = fractional_contrast(mean_questions(list(high.values()), order), mean_questions(list(low.values()), order))
    points = {s: 100 * sum(high[s][q] - low[s][q] for q in order) / len(order) for s in high}
    return {**stats, "seed_delta_pp": points, "classification": verdict(stats, points)}


def compare_tables(tables, order, pairs=PAIRS):
    fitted, upper, info = {}, {}, {}
    for label, seeds in tables.items():
        fitted[label], upper[label], info[label] = fit(seeds, order)
    cross, bounds, fixed = {}, {}, {}
    for a, b in pairs:
        name = f"{a}_minus_{b}"
        cross[name] = contrast(fitted[a], fitted[b], order)
        bounds[name] = contrast(upper[a], upper[b], order)
        for rate in sorted(set(info[a]["common_rates"]) & set(info[b]["common_rates"])):
            high = {s: t[rate] for s, t in tables[a].items()}
            low = {s: t[rate] for s, t in tables[b].items()}
            fixed.setdefault(rate, {})[name] = contrast(high, low, order)
    return {"arms": info, "crossfit_contrasts": cross, "fixed_rate_contrasts": fixed,
            "full_test_selected_contrasts_descriptive": bounds}


def core_tables(scores, greedy, failures, model, seeds, metric):
    tables = {}
    for label in reg.SHAPES:
        anchor = model == reg.ANCHOR
        initial = reg.H3_RATES if anchor else reg.H4_RATES
        trigger_rates = (1e-6, 3e-6) if anchor else initial
        counts = {r: sum(greedy[model, label, 17, r].values()) for r in trigger_rates}
        extra = reg.expansion("h3" if anchor else "h4", counts)
        tables[label] = {}
        for s in seeds:
            rates = list(initial)
            if anchor and s == 17 and metric == "greedy":
                rates.append(3e-5)
            if extra is not None and (model, label, s, extra) not in failures:
                rates.append(extra)
            elif extra is not None and (anchor or extra != reg.HIGH):
                raise ValueError("Only H4 upper-bound nonfinite loss may remove a rate")
            tables[label][s] = {r: scores[model, label, s, r] for r in rates}
    return tables


def t1_tables(scores, metric, order):
    lines = {}
    for line, labels in {"problem_solution": ("P", "S2", "S4", "K8"),
                         "problem_epoch": ("P", "E4", "E8", "R")}.items():
        tables = {}
        for label in labels:
            rates = (3e-6,) if metric == "sampled" and label not in reg.SHAPES else (3e-6, 1e-5)
            tables[label] = {17: {r: scores[reg.ANCHOR, label, 17, r] for r in rates}}
        lines[line] = compare_tables(tables, order, tuple(combinations(labels, 2)))
    return lines


def available(fn):
    try:
        return fn()
    except KeyError as exc:
        return {"pending": str(exc.args[0])}


def predictions(greedy, order, views):
    a = reg.ANCHOR
    def acc(model, label, seed, rate):
        return pct(greedy[model, label, seed, rate])
    def diff(label, r1, r2):
        return acc(a, label, 17, r1) - acc(a, label, 17, r2)
    def cls(group, pair, metric="greedy"):
        return views[metric][group]["crossfit_contrasts"][pair]["classification"]
    def fixed_clear(pair):
        high, low = pair.split("_minus_")
        high_points = {s: greedy[a, high, s, 1e-5] for s in (17, 29)}
        low_points = {s: greedy[a, low, s, 1e-5] for s in (17, 29)}
        return contrast(high_points, low_points, order)["classification"] == "clear"
    def best(model, label):
        return views["greedy"]["h4_" + model]["arms"][label]["full_test_upper_bound"]["selected_on_all"]
    def untrained_llama():
        c = contrast({17: greedy[a, "L", 17, 3e-6]}, {17: greedy[a, "U", 17, 0]}, order)
        return c["delta_pp"] >= 3 and c["ci_excludes_zero"]
    def t1_range():
        x = [acc(a, lab, 17, 3e-6) for lab in ("P", "S2", "S4", "K8")]
        return max(x) - min(x) <= 3.5
    def all_known(values):
        return all(list(values))

    b, q = reg.OTHERS
    tests = {
        "H3-a": lambda: diff("L", 3e-6, 1e-6) > 0, "H3-b": lambda: diff("R", 1e-6, 3e-6) >= 0,
        "H3-c": lambda: all_known(abs(diff(lab, 1e-6, 3e-6)) <= 3 for lab in ("P", "K8")),
        "H3-d": lambda: acc(a, "K8", 29, 3e-6) - acc(a, "P", 29, 3e-6) >= -3,
        "H3-e": lambda: cls("h3_pooled", "P_minus_L") == "clear",
        "H3-f": lambda: cls("h3_pooled", "P_minus_K8") != "clear",
        "H3-g": lambda: cls("h3_pooled", "P_minus_K8", "sampled") == "equivalent",
        "H3-h": lambda: cls("h3_pooled", "L_minus_R") != "clear",
        "H3-i": lambda: cls("h3_pooled", "P_minus_R") == "clear",
        "H3-j": lambda: cls("h3_pooled", "K8_minus_R") == "clear",
        "H3-k": lambda: all_known(fixed_clear(pair) for pair in ("P_minus_K8", "L_minus_R")),
        "U1-a": untrained_llama,
        "U1-b": lambda: acc(q, "U", 17, 0) < max(acc(q, "L", 17, r) for r in reg.H4_RATES),
        "T1-a": t1_range, "T1-b": lambda: acc(a, "S4", 17, 1e-5) - acc(a, "K8", 17, 1e-5) >= 3,
        "T1-c": lambda: acc(a, "P", 17, 3e-6) - acc(a, "E8", 17, 3e-6) <= 6,
        "H4-a": lambda: sum(best(b, label) >= 1e-5 for label in reg.SHAPES) >= 3,
        "H4-b": lambda: cls("h4_" + b, "P_minus_L") == "threshold_met",
        "H4-c": lambda: cls("h4_" + b, "P_minus_K8") == "threshold_met",
        "H4-d": lambda: cls("h4_" + b, "K8_minus_R") == "threshold_met",
        "H4-e": lambda: sum(best(q, label) <= 3e-6 for label in reg.SHAPES) >= 3,
        "H4-f": lambda: cls("h4_" + q, "P_minus_K8") == "below_threshold",
        "H4-g": lambda: cls("h4_" + q, "P_minus_R") == "threshold_met",
        "H4-h": lambda: all_known(acc(q, lab, 17, 3e-5) < acc(q, lab, 17, 1e-5) for lab in reg.SHAPES),
    }
    return {name: available(test) for name, test in tests.items()}


def u1(scores, order):
    references = {}
    for model in (reg.ANCHOR, "qwen_instruct"):
        for coord, trained in scores.items():
            m, label, seed, rate = coord
            if m == model and seed == 17 and label in reg.SHAPES and (m, "U", 17, 0) in scores:
                references[f"{m}_{label}_{rate:g}_minus_untuned"] = contrast({17: trained}, {17: scores[m, "U", 17, 0]}, order)
    return references


def analyze(order, scores, diagnostics, failures):
    views = {}
    for metric, values in scores.items():
        v = {}
        for label, model, seeds in (("h3_pooled", reg.ANCHOR, (17, 29)), ("h3_seed17", reg.ANCHOR, (17,)),
                                    ("h3_seed29", reg.ANCHOR, (29,)),
                                    *(("h4_" + m, m, (17,)) for m in reg.OTHERS)):
            if metric == "sampled" and model != reg.ANCHOR:
                v[label] = {"scope": "greedy_only"}
            else:
                v[label] = available(lambda: compare_tables(core_tables(values, scores["greedy"], failures, model, seeds, metric), order))
        v["t1"] = available(lambda: t1_tables(values, metric, order))
        v["u1_trained_minus_untuned"] = u1(values, order)
        views[metric] = v
    return {"protocol": reg.data.PROTOCOL, "endpoints": diagnostics, "metrics": views,
            "scientific_failures": list(failures.values()), "predictions": predictions(scores["greedy"], order, views)}


def h2_replay(reports):
    from operations.p012.a11_addendum4_analysis import greedy
    from experiments.p012.a11_grid_data import checked
    refs = read(reg.REVIEW / "SOURCES.json")["greedy"]
    table, files, previous, order = {}, {}, {}, None
    for label, shape in reg.SHAPES.items():
        table[label] = {17: {}}
        for r in (3e-6, 1e-5, 3e-5):
            a = grid.Arm("h3", reg.ANCHOR, "gsm8k", *shape, lr=r)
            ref = refs[reg.key(a, 17)]
            path = checked(reports / ref["archive"], ref["sha256"])
            ids, values = greedy(path)
            if order is not None and ids != order:
                raise ValueError("Frozen H2 order differs")
            order = ids
            table[label][17][r] = values
            files[reg.key(a, 17)] = {**ref, "correct": sum(values.values())}
        sources = read(reg.REVIEW / "SOURCES.json")["training_recipes"]
        original = sources[reg.recipe_key(a)]
        ids, previous[label] = greedy(checked(reports / original["archive"], original["sha256"]))
        if ids != order:
            raise ValueError("Original platform and H2 test orders differ")
    report = compare_tables(table, order)
    fields = ("n_questions", "delta_pp", "lower95_pp", "upper95_pp", "ci_excludes_zero", "abs_delta_at_least_3pp", "draws_sha256")
    def legacy(cs):
        return {k: {f: v[f] for f in fields} for k, v in cs.items()}
    computed = {"crossfit_selections": {k: v["selection"] for k, v in report["arms"].items()},
                "crossfit_accuracy_pct": {k: v["crossfit_accuracy_pct"] for k, v in report["arms"].items()},
                "full_test_selected_upper_bounds": {k: v["full_test_upper_bound"] for k, v in report["arms"].items()},
                "crossfit_contrasts": legacy(report["crossfit_contrasts"]),
                "full_test_selected_contrasts_descriptive": legacy(report["full_test_selected_contrasts_descriptive"]),
                "same_rate_contrasts": {str(r): legacy(cs) for r, cs in report["fixed_rate_contrasts"].items()},
                "new_minus_old_at_1e-5": legacy({label: contrast({17: rates[17][1e-5]}, {17: previous[label]}, order)
                                                 for label, rates in table.items()})}
    path = reports / "amendment11_h2_s17_v1/H2_ANALYSIS.json"
    reference = read(path)
    if any(value != reference[k] for k, value in computed.items()):
        raise ValueError("Addendum 6 replay differs from published H2 analysis")
    from experiments.p012.evaluation import sha256_file
    return {"matched": True, "endpoints": files, "questions_per_endpoint": len(order),
            "reference_sha256": sha256_file(path), **computed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--h2-replay", action="store_true")
    mode.add_argument("--index", type=Path)
    parser.add_argument("--references", type=Path, default=grid.REPORT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = h2_replay(args.references) if args.h2_replay else analyze(*load_packets(
        args.references, read(args.index), args.index.parent))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
