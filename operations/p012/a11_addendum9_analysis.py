"""P012 Addendum 9 §§2.5–2.7. Use verified compact rows, never raw prompts.

Each <case>/<epoch>/row.json has task, model, draw, arm, lr, epoch, val_correct
(out of 500), greedy (ID -> 0 or 1), and, for final GSM8K checkpoints only,
sampled (ID -> number correct out of eight). A <case>/baseline.json has task,
model and val_correct. Only completed task/model blocks can be analyzed.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

PROTOCOL = "29c90cacc67c09bf7a72e7457857d9a206b43e03"
REPORTS = Path("reports/p012_20261111")
DRAWS = (20261203, 20261204, 20261205)
LI, QI = MODELS = ("llama_instruct", "qwen_instruct")
GRIDS = {"gsm8k": (1e-6, 3e-6, 1e-5), "math": (3e-7, 1e-6, 3e-6)}
OUTER = {"gsm8k": (3e-7, 3e-5), "math": (1e-7, 1e-5)}
N = {"gsm8k": 1319, "math": 5000}
ARMS = ("L", "P", "K8", "R")
EPOCHS = {a: (2, 4, 8, 16) if a == "R" else (2,) for a in ARMS}
PAIRS = (("P", "R"), ("P", "L"), ("L", "R"), ("K8", "R"), ("P", "K8"),
         ("L", "R*"), ("P", "R*"), ("L", "R@2"))
SEED = 20261217
REPLICATES = 10000


def checked_count(n):
    if type(n) is not int or not 0 <= n <= 500:
        raise ValueError("Holdout count must be an integer from 0 to 500")
    return n


def best(counts):
    return min(counts, key=lambda lr: (-counts[lr], lr))


def outer_rate(task, counts):
    """First draw, original grid and final epoch only. Never expand twice."""
    if task not in GRIDS or len(counts) != 3:
        raise ValueError("Need exactly the original three validation counts")
    counts = {float(r): v for r, v in counts.items()}
    if set(counts) != set(GRIDS[task]):
        raise ValueError("Need exactly the original three validation counts")
    lo, _, hi = GRIDS[task]
    rate = best({r: checked_count(n) for r, n in counts.items()})
    return dict(zip((lo, hi), OUTER[task])).get(rate)


def selections(task, validation):
    """Only counts keyed by (draw, arm, rate, epoch) can enter selection."""
    primary, shared, decisions, expected = {}, {}, {}, set()
    for arm in ARMS:
        final = EPOCHS[arm][-1]
        initial = {r: validation[DRAWS[0], arm, r, final] for r in GRIDS[task]
                   if (DRAWS[0], arm, r, final) in validation}
        extra = outer_rate(task, initial)
        rates = sorted((*initial, extra)) if extra else sorted(initial)
        expected.update((d, arm, r, e) for d in DRAWS for r in rates for e in EPOCHS[arm])
        decisions[arm] = {"draw": DRAWS[0], "initial_val_correct": initial,
                          "added_rate": extra, "rates": rates, "epoch": final}
    if set(validation) != expected:
        raise ValueError(f"Incomplete or unregistered grid: {len(expected-validation.keys())} missing, "
                         f"{len(validation.keys()-expected)} extra")
    for n in validation.values():
        checked_count(n)
    for arm in ARMS:
        final = EPOCHS[arm][-1]
        rates = decisions[arm]["rates"]
        totals = {r: sum(validation[d, arm, r, final] for d in DRAWS) for r in rates}
        common_rate = best(totals)
        for d in DRAWS:
            selected = best({r: validation[d, arm, r, final] for r in rates})
            primary[d, arm] = (d, arm, selected, final)
            shared[d, arm] = (d, arm, common_rate, final)
            if arm == "R":
                primary[d, "R@2"] = (d, arm, selected, 2)
                primary[d, "R*"] = min(((d, arm, r, e) for r in rates for e in EPOCHS[arm]),
                                       key=lambda key: (-validation[key], key[3], key[2]))
    return decisions, primary, shared


def bootstrap(delta, denominator=1, *, seed=SEED):
    """Question-paired bootstrap on integer differences, including sums over draws.

    Scaling the sums after resampling implements per-question averaging exactly,
    even at a zero or 3-point cutoff. S1 uses the historical seed and unit divisor.
    """
    import numpy as np
    delta = np.asarray(delta, dtype=np.float64)
    if seed != SEED and denominator != 1:
        raise ValueError("Historical S1 uses one greedy label per question")
    if (delta.ndim != 1 or not len(delta) or denominator not in (1, 3, 8, 24)
            or not np.isfinite(delta).all() or np.abs(delta).max() > denominator
            or not np.equal(delta, np.trunc(delta)).all()):
        raise ValueError("Expected integer paired differences")
    rng = np.random.Generator(np.random.PCG64(seed))
    n = len(delta)
    stats = np.empty(REPLICATES, dtype=np.float64)
    for i in range(0, REPLICATES, 128):
        chunk = stats[i:i+128]
        idx = rng.integers(0, n, size=(len(chunk), n))
        totals = delta[idx].sum(axis=1)
        chunk[:] = totals / n * 100 if seed != SEED else totals * 100 / (n * denominator)
    lo, hi = np.quantile(stats, [.025, .975], method="linear")
    point = float(delta.mean()*100 if seed != SEED else delta.sum()*100 / (n*denominator))
    return {"n_questions": n, "delta_pp": point, "lower95_pp": float(lo), "upper95_pp": float(hi),
            "abs_delta_at_least_3pp": abs(point) >= 3, "ci_excludes_zero": bool(lo > 0 or hi < 0),
            "draws_sha256": sha256(stats.astype("<f8").tobytes()).hexdigest()}


def classify(stats, deltas):
    same = all(x > 0 for x in deltas) or all(x < 0 for x in deltas)
    if same and stats["abs_delta_at_least_3pp"] and stats["ci_excludes_zero"]:
        return "clear"
    if -3 < stats["lower95_pp"] and stats["upper95_pp"] < 3:
        return "equivalent"
    return "indeterminate"


def contrast(differences, scale):
    by_draw = {d: bootstrap(differences[d], scale) for d in DRAWS}
    totals = [sum(group) for group in zip(*(differences[d] for d in DRAWS), strict=True)]
    pooled = bootstrap(totals, scale*len(DRAWS))
    verdict = classify(pooled, [row["delta_pp"] for row in by_draw.values()])
    return {"by_draw": by_draw, "pooled": {**pooled, "classification": verdict}}


def metric_view(rows, choices, ids, metric):
    scale = 8 if metric == "sampled" else 1
    scores, missing, contrasts = {}, {}, {}
    for arm in (*ARMS, "R*", "R@2"):
        if (DRAWS[0], arm) not in choices:
            continue
        valid = {d: rows[choices[d, arm]][metric] for d in DRAWS if metric in rows[choices[d, arm]]}
        counts = {d: sum(labels.values()) for d, labels in valid.items()}
        scores[arm] = {"accuracy_pct": {d: 100*n/(len(ids)*scale) for d, n in counts.items()}}
        if len(valid) == 3:
            lo, hi = min(counts.values()), max(counts.values())
            scores[arm].update(mean_pct=100*sum(counts.values())/(3*len(ids)*scale),
                               min_pct=100*lo/(len(ids)*scale), max_pct=100*hi/(len(ids)*scale),
                               range_pp=100*(hi-lo)/(len(ids)*scale))
    for high, low in PAIRS:
        key = f"{high}_minus_{low}"
        if low not in scores:
            continue
        available = {}
        for d in DRAWS:
            a, b = rows[choices[d, high]], rows[choices[d, low]]
            if metric in a and metric in b:
                available[d] = [int(a[metric][q])-int(b[metric][q]) for q in ids]
        if len(available) == 3:
            contrasts[key] = contrast(available, scale)
        else:
            # No sampled intermediate R endpoints are authorized by §2.4.
            missing[key] = sorted(set(DRAWS) - available.keys())
            contrasts[key] = {"by_draw": {d: bootstrap(v, scale) for d, v in available.items()},
                              "pooled": None}
    return {"arms": scores, "contrasts": contrasts, "unavailable_intermediate_sampling": missing}


def bound(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("Changed historical evidence: " + path.name)
    return json.loads(data)


def historical(reports, task, model):
    """Original sample, two training seeds, reported separately as requested in §2.6.6."""
    if task == "math":
        source = "amendment11_addendum8_results_v1/m2/ANALYSIS.json"
        digest = "de8f5916432e8a9e268e7d4240af1a4b6d6ff7ba0075b09b6d6c2cab0fc7909a"
        tables = {"greedy": bound(reports/source, digest)["models"][model]}
    elif model == LI:
        source = "amendment11_addendum6_results_v1/ANALYSIS.json"
        digest = "157e49825320b94be125c0b60db08411d159cc6657525ff52cf944a975ccc117"
        tables = {k: v["h3_pooled"] for k, v in bound(reports/source, digest)["metrics"].items()}
    else:
        source = "amendment11_addendum7_results_v1/h5/ANALYSIS.json"
        digest = "ecce4841c0607f497e3f45bc454d40e3b1390529dfb6eea0545c9427c2478daf"
        tables = bound(reports/source, digest)["models"][model]
    results = {}
    for metric in ("greedy", "sampled"):
        if metric in tables:
            seeds = [29] if model == QI and metric == "sampled" else [17, 29]
            arms = tables[metric]["arms"]
            results[metric] = {"training_seeds": seeds,
                               "crossfit_accuracy_pct": {a: arms[a]["crossfit_accuracy_pct"] for a in ARMS}}
    return {"reference": source, "sha256": digest, "pooled_with_new_draws": False, **results}


def check_rows(task, rows):
    ids = sorted(next(iter(rows.values()))["greedy"])
    if len(ids) != N[task]:
        raise ValueError("Wrong test question count")
    wanted = set(ids)
    for (_, a, _, e), row in rows.items():
        sample = task == "gsm8k" and e == EPOCHS[a][-1]
        if sample != ("sampled" in row):
            raise ValueError("Sampling required only on GSM8K final checkpoints")
        if row["greedy"].keys() != wanted or any(
                type(x) not in (bool, int) or x not in (0, 1) for x in row["greedy"].values()):
            raise ValueError("Invalid or unpaired greedy labels")
        if sample and (row["sampled"].keys() != wanted or any(
                type(x) is not int or not 0 <= x <= 8 for x in row["sampled"].values())):
            raise ValueError("Invalid or unpaired sample counts")
    return ids


def block(task, model, rows, baseline, reports):
    baseline = checked_count(baseline)
    counts = {key: row["val_correct"] for key, row in rows.items()}
    decisions, main, shared = selections(task, counts)
    ids = check_rows(task, rows)
    metrics = ("greedy", "sampled") if task == "gsm8k" else ("greedy",)

    def view(choices):
        rates = {}
        for (d, label), key in choices.items():
            _, arm, lr, epoch = key
            pool = decisions[arm]["rates"]
            rates.setdefault(label, {})[d] = dict(lr=lr, epoch=epoch, val_correct=counts[key],
                                                   is_lowest=lr == pool[0], at_boundary=lr in (pool[0], pool[-1]))
        return {"selection": rates, **{metric: metric_view(rows, choices, ids, metric) for metric in metrics}}

    result = {"expansion": decisions, "primary": view(main), "shared_rate": view(shared),
              "untuned_val_correct": baseline, "no_net_gain": baseline >= max(counts[k] for k in main.values()),
              "original_draw": historical(reports, task, model)}
    # Compute descriptive test optima only after both validation-based selections are fixed.
    compared = {}
    for arm in ARMS:
        by_draw = {}
        for d in DRAWS:
            final = EPOCHS[arm][-1]
            correct = {r: sum(rows[d, arm, r, final]["greedy"].values()) for r in decisions[arm]["rates"]}
            rate = main[d, arm][2]
            by_draw[d] = {"test_best_lr": best(correct), "agrees": best(correct) == rate,
                          "test_tied_best": sorted(k for k, v in correct.items() if v == max(correct.values()))}
        compared[arm] = by_draw
    matches = sum(row["agrees"] for v in compared.values() for row in v.values())
    result["test_comparison_descriptive"] = {"arms": compared, "matches": matches, "total": 12,
                                             "fraction": matches / 12}
    result["all_endpoints"] = [{"draw": d, "arm": a, "lr": lr, "epoch": e, "val_correct": counts[d, a, lr, e],
                                **{m+"_pct": 100*sum(row[m].values())/(len(ids)*(8 if m == "sampled" else 1))
                                   for m in metrics if m in row}} for (d, a, lr, e), row in sorted(rows.items())]
    if (task, model) == ("gsm8k", QI):
        result["s1_fixed_L_abs_diff_pp"] = {
            d: abs(100*sum(rows[d, "L", 1e-5, 2]["greedy"].values())/len(ids)-ref)
            for d, ref in zip(DRAWS, (70.05, 67.70, 67.85))}
    return result


def predictions(blocks):
    """Null means a required student/task block is still pending."""
    out = dict.fromkeys(("C1-"+c for c in "abcdefghijklmno"), None)

    def pooled(b, pair, metric="greedy"):
        return b["primary"][metric]["contrasts"][pair]["pooled"]

    def positive(b, pair):
        stat = pooled(b, pair)
        return stat["classification"] == "clear" and stat["delta_pp"] > 0

    def ranges(group):
        return [b["primary"]["greedy"]["arms"][a]["range_pp"] for b in group.values() for a in ARMS]

    gsm, math = (blocks.get(t, {}) for t in ("gsm8k", "math"))
    if len(gsm) == 2:
        for c, pair in zip("abc", ("P_minus_R", "K8_minus_R", "P_minus_L")):
            out["C1-"+c] = all(positive(b, pair) for b in gsm.values())
        out["C1-d"] = all(pooled(b, "L_minus_R")["classification"] != "clear" for b in gsm.values())
        out["C1-e"] = all(pooled(b, pair)["classification"] == pooled(b, pair, "sampled")["classification"]
                          for b in gsm.values() for pair in ("P_minus_R", "P_minus_L"))
        out["C1-m"] = max(ranges(gsm)) >= 3
    if LI in math:
        b = math[LI]
        out["C1-f"] = positive(b, "P_minus_R") and positive(b, "L_minus_R")
        out["C1-g"] = pooled(b, "P_minus_L")["classification"] == "equivalent"
        out["C1-h"] = pooled(b, "L_minus_R*")["delta_pp"] < 3
    if QI in math:
        b = math[QI]
        lowest = b["primary"]["selection"]
        out["C1-i"] = sum(sum(row["is_lowest"] for row in lowest[a].values()) >= 2 for a in ARMS) >= 3
        out["C1-j"] = all(b["primary"]["greedy"]["arms"][a]["max_pct"] < 51.92 for a in ARMS)
        out["C1-k"] = positive(b, "L_minus_R")
        pr = pooled(b, "P_minus_R")
        out["C1-l"] = pr["delta_pp"] >= 3 and pr["ci_excludes_zero"]
    if len(math) == 2:
        out["C1-n"] = max(ranges(math)) < 2
    if QI in gsm:
        out["C1-o"] = max(gsm[QI]["s1_fixed_L_abs_diff_pp"].values()) <= 1.5
    return out


def analyze(rows, baselines, reports=REPORTS):
    groups = defaultdict(dict)
    for row in rows:
        t, m = row["task"], row["model"]
        key = row["draw"], row["arm"], row["lr"], row["epoch"]
        if t not in GRIDS or m not in MODELS or key in groups[t, m] or row.get("seed", 17) != 17:
            raise ValueError("Unknown, duplicate or non-seed-17 endpoint")
        groups[t, m][key] = row
    if not groups:
        raise ValueError("No completed checkpoints to analyze")
    blocks = {}
    for (task, model), entries in sorted(groups.items()):
        b = block(task, model, entries, baselines[task][model], Path(reports))
        blocks.setdefault(task, {})[model] = b
    matches = sum(b["test_comparison_descriptive"]["matches"] for g in blocks.values() for b in g.values())
    return {"protocol": PROTOCOL, "training_seed": 17, "redraws": DRAWS,
            "bootstrap": {"seed": SEED, "replicates": REPLICATES, "generator": "PCG64",
                          "unit": "question", "ordering": "sorted question ID", "quantile": "linear"},
            "limitations": ["The 4096-problem draws overlap substantially, reducing variation across draws.",
                            "Intervals measure test-question uncertainty conditional on the three draws.",
                            "Intermediate R checkpoints have no sampled evaluation."],
            "blocks": blocks, "predictions": predictions(blocks),
            "descriptive_match_fraction": matches/(12*len(groups))}


def s1_replay(reports=REPORTS):
    """Rebuild the historical result from verified labels with its original seed."""
    from operations.p012.a11_gsm8k_analysis import packet, parents, outcomes
    from analysis.p012_registered import POLICY
    import numpy as np
    if np.__version__ != POLICY["numpy_version"]:
        raise ValueError("Replay requires the registered NumPy version")
    digest = "17f4211bde58d9c56b5fb3652fa872aa1e0a2b6dbb4fb91b88baf316c25cc2bb"
    reference = bound(reports/"amendment11_s1_s17_v1/S1_ANALYSIS.json", digest)
    sources = {}

    def labels(path):
        sources[str(path.relative_to(reports))] = sha256(path.read_bytes()).hexdigest()
        values = outcomes(path)
        if len(values) != 1319:
            raise ValueError("Incomplete S1 endpoint")
        return values

    def compare(a, b):
        if a.keys() != b.keys():
            raise ValueError("Unpaired S1 IDs")
        return bootstrap([a[q]-b[q] for q in sorted(a)], seed=POLICY["seed"])

    results, additional = {}, {}
    for model in ("llama_base", QI):
        root = reports / f"tier1_{model}_gsm8k_s17_v1"
        original = root/"L_evidence.zip"
        orig_parents = parents(original)
        base = labels(original)
        if model == QI:
            p = labels(root/"P_evidence.zip")
        samples = {}
        for d in ("original", *DRAWS):
            if d == "original":
                data = base
            else:
                path = packet(reports, "s1", model, f"p512_k1_e2_draw{d}")
                data = labels(path)
            correct = sum(data.values())
            sample = samples[str(d)] = {"correct": correct, "total": len(data), "accuracy_pct": 100*correct/len(data)}
            if d != "original":
                sample.update(overlap_with_original=len(orig_parents & parents(path)),
                              contrast_vs_original=compare(data, base))
            if model == QI:
                additional[str(d)] = compare(p, data)
        values = [s["accuracy_pct"] for s in samples.values()]
        spread = max(values)-min(values)
        results[model] = {"samples": samples, "range_pp": spread, "within_4pp": spread <= 4}
    result = {"group": "s1", "seed": 17, "results": results,
              "additional_paired_contrasts": {"qwen_instruct_main_P_minus_subset_L": additional}}
    if result != reference or sha256((json.dumps(result, indent=2)+"\n").encode()).hexdigest() != digest:
        raise ValueError("S1 replay differs from the immutable analysis")
    return {"matched": True, "byte_identical": True, "reference_sha256": digest, "sources": sources,
            "numpy": np.__version__, "replicates": REPLICATES, "s1_bootstrap_seed": POLICY["seed"],
            "c1_bootstrap_seed": SEED, "recomputed": result}


def directory(path, task=None, model=None):
    def read(pattern):
        for file in sorted(path.glob(pattern)):
            row = json.loads(file.read_text())
            if (task is None or task == row["task"]) and (model is None or model == row["model"]):
                yield row
    baselines = {}
    for row in read("*/baseline.json"):
        group = baselines.setdefault(row["task"], {})
        if row["model"] in group:
            raise ValueError("Duplicate untuned endpoint")
        group[row["model"]] = row["val_correct"]
    return analyze(read("*/*/row.json"), baselines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--s1-replay", action="store_true")
    mode.add_argument("--directory", type=Path)
    parser.add_argument("--task", choices=GRIDS)
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = s1_replay() if args.s1_replay else directory(args.directory, args.task, args.model)
    with args.output.open("x") as dest:
        dest.write(json.dumps(data, indent=2, allow_nan=False)+"\n")
