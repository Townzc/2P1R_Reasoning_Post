"""Cross-fitted LogiQA comparisons from the B3 seven-field choice schema."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from experiments.p012 import a11_b4 as b4
from experiments.p012.a11_grid_data import read
from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_b3_addendum5_analysis as b3
from operations.p012.a11_addendum6_analysis import compare_tables, available
from operations.p012.a11_addendum6_evidence import within
from operations.p012.a11_addendum7_analysis import positive, unresolved, edges

PAIRS = (("P", "L"), ("P", "R"), ("R", "L"))
METRICS = ("strict", "tolerant")
ARMS = (*b4.MAIN, "S4")


def baseline():
    return {(arm, seed, 1e-5): b3.endpoint(b3.ROOT, arm, seed)
            for arm in ARMS for seed in ((17, 29) if arm != "S4" else (17,))}


def order_of(data):
    order = data["L", 17, 1e-5]["order"]
    if len(order) != 1572 or any(v["order"] != order for v in data.values()):
        raise ValueError("Test order or gold letters differ from the published B3 file")
    return [q for q, _ in order]


def public_endpoint(c, path, meta):
    raw = path.read_bytes()
    scores, labels, ended, order = b3.checked_rows(raw)
    if (scores != meta["scores"] or sha256(raw).hexdigest() != meta["choices_sha256"]
            or (c.arm, c.rate, c.seed) != (meta["arm"], meta["learning_rate"], meta["training_seed"])
            or meta["training_file_sha256"] != c.check()["data"]["sha256"]
            or meta["evaluation_input_sha256"] != c.check()["evaluation_sha256"]
            or not re.fullmatch("[0-9a-f]{64}", meta["private_raw_sha256"])):
        raise ValueError("B4 public choices or identity differ")
    return {"scores": scores, "labels": labels, "finished": ended, "order": order,
            "choices_sha256": meta["choices_sha256"], "private_raw_sha256": meta["private_raw_sha256"]}


def read_index(path):
    data = baseline()
    for key, row in read(path)["endpoints"].items():
        if row["status"] in {"pending_review", "invalidated"}:
            continue
        if row["status"] != "accepted":
            raise ValueError("Unexpected review status")
        c, = [x for x in b4.registered() if key == f"{x.name}_s{x.seed}"]
        meta = read(within(path.parent, row["evidence"]["metrics"]))
        if row["science_commit"] != meta["science_commit"] or not re.fullmatch("[0-9a-f]{40}", meta["science_commit"]):
            raise ValueError("B4 scientific checkout differs")
        data[c.arm, c.seed, c.rate] = public_endpoint(c, within(path.parent, row["evidence"]["choices"]), meta)
    order_of(data)
    return data


def tables(data, order, metric, arms, seeds, pairs):
    values = {arm: {seed: {r: v["labels"][metric] for (a, s, r), v in data.items() if a == arm and s == seed}
                    for seed in seeds} for arm in arms}
    return compare_tables(values, order, pairs)


def replay():
    data = baseline()
    order = order_of(data)
    reference = b3.ROOT / "A_ANALYSIS.json"
    historical = read(reference)
    if b3.analyze(b3.ROOT, "A") != historical:
        raise ValueError("B3 two-seed analysis no longer reproduces")
    checked = {}
    for metric in METRICS:
        for seeds, name in (((17,), "seed17"), ((29,), "seed29"), ((17, 29), "two_seed_mean")):
            v = tables(data, order, metric, b4.MAIN, seeds, PAIRS)
            for pair, stats in v["crossfit_contrasts"].items():
                old = historical["paired_contrasts"][pair][name]["all"][metric]
                if any(stats[k] != x for k, x in old.items() if k != "questions"):
                    raise ValueError("New cross-fitting path differs at the original single rate")
            checked.setdefault(metric, {})[name] = v["crossfit_contrasts"]
    return {"matched": True, "reference_sha256": sha256_file(reference), "questions": len(order),
            "endpoints": historical["endpoints"], "contrasts_at_1e-5": checked,
            "original_including_finished_subsets_reproduced": True}


def triggers(data):
    out = {}
    for arm in b4.MAIN:
        counts = {r: v["scores"]["strict_correct"] for (a, s, r), v in data.items() if a == arm and s == 17}
        if set(counts) == {1e-5, *b4.NEW}:
            rate = b4.second_rate(counts)
            out[arm] = {"strict_correct": counts, "selected_seed29_rate": rate}
            if any(a == arm and s == 29 and r not in (1e-5, rate) for a, s, r in data):
                raise ValueError("Untriggered B4-4 cell")
        elif any(a == arm and s == 29 and r != 1e-5 for a, s, r in data):
            raise ValueError("B4-4 requires four completed seed-17 results for that arm")
    return out


def decisions(data, strict):
    def count(arm, rate):
        return data[arm, 17, rate]["scores"]["strict_correct"]
    def complete(arm):
        for r in ((1e-6, 3e-6, 1e-5) if arm == "S4" else (1e-6, 3e-6, 1e-5, 3e-5)):
            count(arm, r)
        return strict["arms"][arm]["full_test_upper_bound"]["selected_on_all"]
    def comparison(a, b):
        complete(a)
        complete(b)
        return strict["crossfit_contrasts"][a + "_minus_" + b]
    tests = {
        "B4-a": lambda: complete("P") in (3e-6, 1e-5),
        "B4-b": lambda: positive(comparison("P", "L")),
        "B4-c": lambda: positive(comparison("P", "R")),
        "B4-d": lambda: positive(comparison("R", "L")),
        "B4-e": lambda: unresolved(comparison("S4", "P")),
        "B4-f": lambda: 100*(count("P", 1e-5) - count("P", 3e-5)) >= 3*1572,
        "B4-g": lambda: data["L", 17, 3e-6]["scores"]["length_limit"] < 132,
    }
    return {k: available(fn) for k, fn in tests.items()}


def analyze(data):
    order = order_of(data)
    conditional = triggers(data)
    metrics = {}
    for metric in METRICS:
        one = tables(data, order, metric, ARMS, [17], (*PAIRS, ("S4", "P"), ("S4", "L")))
        two = tables(data, order, metric, b4.MAIN, [17, 29], PAIRS)
        metrics[metric] = {"seed17": one, "two_seed_common_rates": two,
                           "edge_limits": {"seed17": edges(one), "two_seed": edges(two)}}
    rows = {f"{a}_s{s}_{r:g}": {k: v[k] for k in ("scores", "choices_sha256", "private_raw_sha256")}
            for (a, s, r), v in data.items()}
    return {"primary": "strict", "endpoints": rows, "questions": len(order), "metrics": metrics,
            "conditional": conditional, "predictions": decisions(data, metrics["strict"]["seed17"])}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument("--b3-replay", action="store_true")
    modes.add_argument("--index", type=Path)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = replay() if args.b3_replay else analyze(read_index(args.index))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
