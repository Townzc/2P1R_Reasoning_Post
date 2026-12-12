"""LogiQA continuation, rate selection and registered decisions from public choices only."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

from experiments.p012 import a11_l2 as reg, a11_logiqa as b3
from experiments.p012.a11_grid_data import read
from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_addendum7_b4_analysis as old
from operations.p012.a11_addendum6_analysis import available
from operations.p012.a11_addendum6_evidence import within
from operations.p012.a11_addendum7_analysis import positive, edges
from operations.p012.a11_addendum8_analysis import PREVIOUS, ladder

ROOT = b3.REPORT / PREVIOUS / "b4"
MAIN, METRICS, PAIRS = reg.b4.MAIN, old.METRICS, old.PAIRS


def b4_data():
    return old.read_index(ROOT / "B4_4_INDEX.json")


def compare(data, order, arms, seeds, pairs):
    return {metric: old.tables(data, order, metric, arms, seeds, pairs) for metric in METRICS}


def replay():
    data = b4_data()
    order = old.order_of(data)
    path = ROOT / "b4_4/ANALYSIS.json"
    historical = read(path)
    if json.loads(json.dumps(old.analyze(data))) != historical:
        raise ValueError("B4 final analysis differs")
    for label, seeds, arms, pairs in (("seed17", [17], old.ARMS, (*PAIRS, ("S4", "P"), ("S4", "L"))),
                                      ("two_seed_common_rates", [17, 29], MAIN, PAIRS)):
        for m, v in compare(data, order, arms, seeds, pairs).items():
            if json.loads(json.dumps(v)) != historical["metrics"][m][label]:
                raise ValueError("LogiQA comparison differs")
    return {"matched": True, "reference_sha256": sha256_file(path), "questions": len(order), "endpoints": len(data),
            "metrics": historical["metrics"], "conditional": historical["conditional"], "predictions": historical["predictions"]}


def load(path, logiqa_e2):
    index = read(path)
    if index["protocol"] != reg.PROTOCOL:
        raise ValueError("Unexpected protocol")
    cells = {f"{c.name}_s{c.seed}": c for c in reg.registered() if (c.block == "e2_logiqa") == logiqa_e2}
    data = {}
    order = old.baseline()["L", 17, 1e-5]["order"]
    for key, row in index["endpoints"].items():
        c = cells[key]
        meta = read(within(path.parent, row["evidence"]["metrics"]))
        choices = within(path.parent, row["evidence"]["choices"])
        c = replace(c, device=meta["physical_index"])
        if (row["status"] != "accepted" or row["block"] != c.block
                or row["science_commit"] != row["launch"]["target_commit"]
                or row["science_commit"] != meta["science_commit"] or meta["model"] != b3.MODELS[c.family]
                or meta["revision"] != b3.model_spec(c.family)["revision"]
                or meta["training_steps"] != c.check()["dose"]["expected_updates"]
                or meta["training_run_id"] not in {replace(c, attempt=n).train_dir.name for n in (1, 2)}):
            raise ValueError("Uncleared or misbound LogiQA evidence")
        v = old.public_endpoint(c, choices, meta)
        if v["order"] != order:
            raise ValueError("LogiQA question order or answer key differs")
        if c.block == "l2_1" and c.arm == "P":
            v["gate"] = reg.gate([json.loads(line) for line in choices.read_bytes().splitlines()])
        data[c.arm, c.seed, c.rate] = v
    return data


def summary(data):
    return {f"{a}_s{s}_{r:g}": {k: v[k] for k in ("scores", "choices_sha256", "private_raw_sha256")}
            for (a, s, r), v in data.items()}


def e2(data):
    baseline = old.baseline()
    order = old.order_of(baseline)
    result = {"primary": "strict", "questions": len(order)}
    points = {e: (baseline if e in (2, 16) else data)[a, 17, 1e-5]
              for e, a in ((2, "L"), (4, "E4"), (8, "E8"), (16, "R"))}
    result["endpoints"] = summary({(a, 17, 1e-5): points[e] for e, a in ((2, "L"), (4, "E4"), (8, "E8"), (16, "R"))})
    for m in METRICS:
        result[m] = ladder(order, {e: v["labels"][m] for e, v in points.items()}, 1e-5)
    c = result["strict"]["correct"]
    p = baseline["P", 17, 1e-5]
    result["P_1e-5_reference"] = summary({("P", 17, 1e-5): p})
    result["predictions"] = {"E2-d": min(c[4], c[8]) >= c[2], "E2-e": 100*(c[8]-c[2]) >= 2*len(order),
                             "E2-f": max(c[4], c[8]) <= p["scores"]["strict_correct"]}
    return result


def rate_choices(data):
    out = {}
    for a in MAIN:
        counts = {r: v["scores"]["strict_correct"] for (arm, s, r), v in data.items() if arm == a and s == 17}
        if set(counts) == set(reg.RATES):
            selected = reg.second_rate(counts)
            out[a] = {"seed17_strict_correct": counts, "selected_seed29_rate": selected}
        else:
            selected = None
        if any(arm == a and s == 29 and r != selected for arm, s, r in data):
            raise ValueError("Untriggered L2-4 endpoint")
    return out


def predictions(data, strict, conditional, qwen):
    cross = strict["crossfit_contrasts"]
    common = {(a, 17, r) for a in MAIN for r in reg.RATES}
    if not common <= data.keys() or not common <= qwen.keys():
        raise ValueError("Need all nine shared seed-17 settings")
    return {"L2-a": positive(cross["P_minus_L"]), "L2-b": positive(cross["P_minus_R"]),
            "L2-c": cross["R_minus_L"]["delta_pp"] > 0,
            "L2-d": conditional["P"]["selected_seed29_rate"] in (1e-5, 3e-5),
            "L2-e": all(data[k]["scores"]["strict_correct"] < qwen[k]["scores"]["strict_correct"] for k in common),
            "L2-f": data["L", 17, 1e-5]["scores"]["length_limit"] >= data["P", 17, 1e-5]["scores"]["length_limit"]}


def l2(data):
    order = old.order_of(data)
    gate = data["P", 17, 1e-5]["gate"]
    initial = {("L", 17, 1e-5), ("P", 17, 1e-5)}
    if not gate["continue"] and data.keys() != initial:
        raise ValueError("Continuation after a failed P gate")
    preds = {"L2-0": gate["continue"]}
    arms = [a for a in MAIN if any(k[0] == a and k[1] == 17 for k in data)]
    pairs = [(a, b) for a, b in PAIRS if a in arms and b in arms]
    one = compare(data, order, arms, [17], pairs)
    conditional = rate_choices(data)
    metrics = {m: {"seed17": v, "edge_limits": {"seed17": edges(v)}} for m, v in one.items()}
    result = {"primary": "strict", "questions": len(order), "gate": gate, "endpoints": summary(data),
              "conditional": conditional, "metrics": metrics, "predictions": preds}
    if not gate["continue"]:
        return {**result, "stopped": "L2-1 P gate failed", "not_adjudicated": [f"L2-{s}" for s in "abcdef"]}
    if len(conditional) == len(MAIN):
        qwen = b4_data()
        preds.update(predictions(data, one["strict"], conditional, qwen))
        result["seed17_qwen_strict_correct"] = {a: {r: qwen[a, 17, r]["scores"]["strict_correct"]
                                                  for r in reg.RATES} for a in MAIN}
        if all((a, 29, v["selected_seed29_rate"]) in data for a, v in conditional.items()):
            for m, v in compare(data, order, MAIN, [17, 29], PAIRS).items():
                metrics[m]["two_seed_common_rates"] = v
                metrics[m]["edge_limits"]["two_seed"] = edges(v)
    return result


def analyze(path, block):
    data = load(path, block == "e2_logiqa")
    return {"protocol": reg.PROTOCOL, "block": block, **available(lambda: e2(data) if block == "e2_logiqa" else l2(data))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--b4-replay", action="store_true")
    mode.add_argument("--block", choices=("e2_logiqa", "l2_1", "l2_2", "l2_3", "l2_4"))
    parser.add_argument("--index", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.block and not args.index:
        parser.error("Supply the published result index")
    result = replay() if args.b4_replay else analyze(args.index, args.block)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
