"""Frozen Addendum 8 decisions and paired intervals from verified question labels."""
import argparse
import json
from pathlib import Path

from experiments.p012 import a11_addendum8 as reg, a11_grid as grid
from experiments.p012.a11_grid_data import read
from operations.p012 import a11_addendum7_evidence as prior
from operations.p012.a11_addendum4_analysis import pct
from operations.p012.a11_addendum6_analysis import available, compare_tables, contrast
from operations.p012.a11_addendum7_analysis import edges, positive, table

PREVIOUS = "amendment11_addendum7_results_v1"
EPOCHS = (2, 4, 8, 16)


def m1_labels(reports):
    root = reports / PREVIOUS
    order, scores, info = prior.load("m1", reports, read(root / "M1_INDEX.json"), root)
    if len(order) != 5000 or info != read(root / "m1/ANALYSIS.json")["endpoints"]:
        raise ValueError("M1 labels or diagnostics differ from the release")
    return order, scores["greedy"], info


def view(order, scores, model, seeds, rates):
    v = compare_tables(table(scores, model, reg.SHAPES, seeds, rates), order)
    return {**v, "edge_limits": edges(v)}


def m1_replay(reports):
    order, scores, info = m1_labels(reports)
    path = reports / PREVIOUS / "m1/ANALYSIS.json"
    models = {m: view(order, scores, m, [17], sorted(reg.prev.RATES)) for m in reg.MODELS}
    if json.loads(json.dumps(models)) != read(path)["models"]:
        raise ValueError("M1 rates, estimates, bootstrap draws or classifications differ")
    return {"matched": True, "reference_sha256": grid.sha256_file(path), "questions": len(order),
            "endpoints": len(info), "models": models}


def cleared(index, root, block):
    if index["protocol"] != reg.PROTOCOL:
        raise ValueError("Wrong protocol")
    cells = {reg.key(a, reg.seed_for(a)): a for a in reg.registered(grid.Arm) if a.group == block}
    for key, row in index["endpoints"].items():
        if row["block"] != block:
            continue
        if key not in cells or row["status"] != "accepted" or row["science_commit"] != row["launch"]["target_commit"]:
            raise ValueError("Unexpected or uncleared endpoint")
        a = cells[key]
        if set(row["evidence"]) != ({"greedy", "sampled"} if reg.samples(a) else {"greedy"}):
            raise ValueError("Unexpected evaluations")
        paths = {metric: prior.within(root, ref) for metric, ref in row["evidence"].items()}
        yield a, key, prior.unpack(a, reg.seed_for(a), paths, row["science_commit"], reg)


def m2(order, scores):
    if len(order) != 5000:
        raise ValueError("M2 requires all MATH questions")
    models, close, top = {}, 0, 0
    for m in reg.MODELS:
        v = view(order, scores, m, [17, 29], reg.RATES)
        v["seed17_1e-5_descriptive_pct"] = {lab: pct(scores[m, lab, 17, 1e-5]) for lab in reg.SHAPES}
        v["by_cell"] = {}
        for lab in reg.SHAPES:
            row = v["by_cell"][lab] = {}
            for r in reg.RATES:
                counts = {s: sum(scores[m, lab, s, r].values()) for s in (17, 29)}
                gap = counts[29] - counts[17]
                row[r] = {"correct": counts, "accuracy_pct": {s: c/50 for s, c in counts.items()},
                          "seed29_minus_17_pp": gap/50, "within_2pp": abs(gap) <= 100}
                close += abs(gap) <= 100
                if m == "qwen_instruct":
                    top = max(top, counts[29])
        models[m] = v
    llama, qwen = [models[m]["crossfit_contrasts"] for m in reg.MODELS]
    preds = {
        "M2-a": positive(llama["L_minus_R"]), "M2-b": llama["P_minus_L"]["classification"] == "equivalent",
        "M2-c": llama["P_minus_K8"]["classification"] == "equivalent", "M2-d": positive(qwen["L_minus_R"]),
        "M2-e": qwen["P_minus_L"]["classification"] == "equivalent",
        "M2-f": all(positive(v[k]) for v in (llama, qwen) for k in ("P_minus_R", "K8_minus_R")),
        "M2-g": close >= 13, "M2-h": top <= 2596 - 150,
    }
    return {"models": models, "within_2pp_out_of_16": close, "qwen_untuned_pct": 51.92,
            "qwen_seed29_max_pct": top/50, "predictions": preds}


def ladder(order, scores, rate):
    if set(scores) != set(EPOCHS) or len(set(order)) != len(order):
        raise ValueError("Need four paired epoch endpoints")
    counts = {e: sum(scores[e].values()) for e in EPOCHS}
    stats = {f"E{e}_minus_{lab}": contrast({17: scores[e]}, {17: scores[anchor]}, order)
             for e in (4, 8) for anchor, lab in ((2, "L"), (16, "R"))}
    return {"rate": rate, "seed": 17, "questions": len(order), "correct": counts,
            "accuracy_pct": {e: pct(scores[e]) for e in EPOCHS},
            "strictly_decreasing": all(counts[x] > counts[y] for x, y in zip(EPOCHS, EPOCHS[1:])),
            "contrasts": stats}


def e2_predictions(rows):
    math = [rows["math"][m] for m in reg.MODELS]
    close = sum(100*abs(row["correct"][e] - row["correct"][2]) <= 3*row["questions"]
                for row in rows["gsm8k"].values() for e in (4, 8))
    return {"gsm8k_within_3pp_out_of_6": close,
            "predictions": {"E2-a": math[0]["strictly_decreasing"], "E2-b": math[1]["strictly_decreasing"],
                            "E2-c": all(200*(v["correct"][2] - v["correct"][4]) >= 3*v["questions"] for v in math),
                            "E2-g": close >= 5}}


def numeric(block, reports, index, root):
    order, old, endpoints = m1_labels(reports)
    if block == "m2":
        for a, key, (ids, labels, diag) in cleared(index, root, block):
            if ids != order:
                raise ValueError("M2 question order mismatch")
            old[a.model, prior.label(a), 29, a.lr] = labels["greedy"]
            endpoints[key] = diag
        return {"endpoints": endpoints, **available(lambda: m2(order, old))}
    inputs, orders, info = {}, {"math": order}, {}
    for task, m, rate in reg.E2:
        group = "m1" if task == "math" else "h3" if m == reg.ANCHOR else "h4"
        values = inputs[task, m] = {}
        for lab in ("L", "R"):
            a = grid.Arm(group, m, task, *reg.SHAPES[lab], lr=rate)
            key = reg.key(a, 17)
            if task == "math":
                values[a.e], info[key] = old[m, lab, 17, rate], endpoints[key]
            else:
                ids, labels, info[key] = prior.historical(reports, a)
                if orders.setdefault(task, ids) != ids:
                    raise ValueError("Historical question order mismatch")
                values[a.e] = labels["greedy"]
    for a, key, (ids, labels, diag) in cleared(index, root, block):
        if orders[a.task] != ids:
            raise ValueError("E2 question order mismatch")
        inputs[a.task, a.model][a.e], info[key] = labels["greedy"], diag
    rows = {"math": {}, "gsm8k": {}}
    for task, m, rate in reg.E2:
        values = inputs[task, m]
        if set(values) == set(EPOCHS):
            rows[task][m] = ladder(orders[task], values, rate)
    if sum(map(len, rows.values())) != 5:
        return {"endpoints": info, "tables": rows, "pending": "Incomplete numeric ladders"}
    return {"endpoints": info, "tables": rows, **e2_predictions(rows)}


def analyze(block, index, reports=grid.REPORT):
    return {"protocol": reg.PROTOCOL, "block": block, **numeric(block, reports, read(index), index.parent)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--m1-replay", action="store_true")
    mode.add_argument("--block", choices=("m2", "e2"))
    parser.add_argument("--index", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.block and not args.index:
        parser.error("Supply the published index")
    result = m1_replay(grid.REPORT) if args.m1_replay else analyze(args.block, args.index)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
