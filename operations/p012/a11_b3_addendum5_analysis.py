"""Recompute Addendum 5 LogiQA contrasts from the seven-field public choice records."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from analysis.p012_registered import bootstrap_delta
from operations.p012.a11_b3_output_tokens import FIELDS
from operations.p012.a11_b3_results import UNBOXED, evaluate

ROOT = Path("reports/p012_20261111/amendment11_b3_addendum5_v1")
A_PAIRS = (("P", "L"), ("R", "L"), ("P", "R"))
B_PAIRS = (("S2", "P"), ("S4", "P"), ("S4", "L"), ("S2", "S4"))


def checked_rows(raw):
    rows = [json.loads(line) for line in raw.splitlines()]
    letters = {"A", "B", "C", "D"}
    recognized = {"explicit_letter", "exact_option_text"}
    for row in rows:
        k, length = row["recognition_category"], row["output_tokens"]
        if (set(row) != FIELDS | {"output_tokens"} or row["draw"] != 0 or row["gold"] not in letters
                or row["strict_prediction"] not in letters | {None} or row["recognized_letter"] not in letters | {None}
                or k not in UNBOXED | {"valid_box", "invalid_box", "length_limit"}
                or (k in recognized) != (row["recognized_letter"] is not None)
                or (k == "valid_box" and row["strict_prediction"] is None)
                or type(length) is not int or not 0 <= length <= 4096 or (k == "length_limit" and length != 4096)):
            raise ValueError("Unexpected public LogiQA row")
    scores, outcomes = evaluate(rows)
    ended = {r["id"] for r in rows if r["recognition_category"] != "length_limit"}
    total_tokens = sum(r["output_tokens"] for r in rows)
    scores.update(strict_accuracy_pct_among_finished=100 * scores["strict_correct"] / len(ended) if ended else None,
                  tolerant_accuracy_pct_among_finished=100 * scores["tolerant_correct"] / len(ended) if ended else None,
                  mean_output_tokens=total_tokens / len(rows), total_output_tokens=total_tokens)
    return scores, outcomes, ended, [(row["id"], row["gold"]) for row in rows]


def endpoint(root, arm, seed):
    if seed == 17 and arm in ("L", "P", "R"):
        meta = json.loads((root / "seed17/TOKEN_MANIFEST.json").read_bytes())[arm]
        old = root.parent / "amendment11_b3_corrected_qwen_s17_v1" / (arm + ".json")
        original = json.loads(old.read_bytes())
        if (meta["old_choices_sha256"], meta["private_raw_sha256"]) != (original["choices_sha256"], original["private_raw_sha256"]):
            raise ValueError("Historical evidence binding differs")
        raw = (root / "seed17" / meta["file"]).read_bytes()
        scores, labels, ended, order = checked_rows(raw)
        if any(scores[k] != v for k, v in original["scores"].items()):
            raise ValueError("Historical B3 score differs")
    else:
        packet = root / f"seed{seed}" / (arm + ".zip")
        with ZipFile(packet) as z:
            meta = json.loads(z.read("RESULTS.json"))
            raw = z.read("evaluation/CHOICES.jsonl")
        scores, labels, ended, order = checked_rows(raw)
        if meta["scores"] != scores or (meta["arm"], meta["training_seed"]) != (arm, seed):
            raise ValueError("Follow-up B3 score, arm or training seed differs")
    if sha256(raw).hexdigest() != meta["choices_sha256"]:
        raise ValueError("Public choice hash differs")
    return {"scores": scores, "labels": labels, "finished": ended, "order": order,
            "choices_sha256": meta["choices_sha256"], "private_raw_sha256": meta["private_raw_sha256"]}


def contrast(pairs, keys, metric):
    if not keys:
        raise ValueError("Empty paired comparison")
    keys = sorted(keys)
    values = [sum(int(hi["labels"][metric][k]) - int(lo["labels"][metric][k]) for hi, lo in pairs) / len(pairs)
              for k in keys]
    return dict(questions=len(keys), **bootstrap_delta(values))


def paired_report(pairs, keys):
    complete = set(keys)
    for hi, lo in pairs:
        complete &= hi["finished"] & lo["finished"]
    return {label: {metric: contrast(pairs, subset, metric) for metric in ("strict", "tolerant")}
            for label, subset in (("all", keys), ("finished_in_both_arms_at_every_included_seed", complete))}


def significant(value):
    return abs(value["delta_pp"]) >= 3 and value["ci_excludes_zero"]


def analyze(root, block):
    cells = ([(seed, arm) for seed in (17, 29) for arm in ("L", "P", "R")] if block == "A"
             else [(17, arm) for arm in (("L", "P", "S2", "S4") if block == "B" else ("L", "P", "R"))])
    results = {(seed, arm): endpoint(root, arm, seed) for seed, arm in cells}
    order = results[17, "L"]["order"]
    if len(order) != 1572 or any(cell["order"] != order for cell in results.values()):
        raise ValueError("Question order or gold differs across B3 endpoints")
    ids = [k for k, _ in order]
    comparisons = {}
    for hi, lo in (B_PAIRS if block == "B" else A_PAIRS):
        pair = hi + "_minus_" + lo
        first = [(results[17, hi], results[17, lo])]
        group = {"seed17": paired_report(first, ids)}
        if block == "A":
            second = [(results[29, hi], results[29, lo])]
            group["seed29"] = paired_report(second, ids)
            group["two_seed_mean"] = paired_report(first + second, ids)
            a = group["seed17"]["all"]["strict"]["delta_pp"]
            b = group["seed29"]["all"]["strict"]["delta_pp"]
            group["strict_same_sign"] = a * b > 0
            group["two_seed_strict_significant"] = group["strict_same_sign"] and significant(group["two_seed_mean"]["all"]["strict"])
        comparisons[pair] = group
    if block == "A":
        p, r, pr = [comparisons[k] for k in ("P_minus_L", "R_minus_L", "P_minus_R")]
        predictions = {
            "A-1": p["seed29"]["all"]["strict"]["delta_pp"] > 0,
            "A-2": p["two_seed_strict_significant"],
            "A-3": r["seed29"]["all"]["strict"]["delta_pp"] > 0,
            "A-4": r["two_seed_strict_significant"] and r["two_seed_mean"]["all"]["strict"]["delta_pp"] > 0,
            "A-5": pr["two_seed_strict_significant"],
            "A-6": 100 * results[29, "L"]["scores"]["length_limit"] >= 5 * len(ids),
        }
    elif block == "B":
        diff = {k: d["seed17"]["all"]["strict"] for k, d in comparisons.items()}
        predictions = {"B-1": not significant(diff["S2_minus_P"]), "B-2": not significant(diff["S4_minus_P"]),
                       "B-3": diff["S4_minus_L"]["delta_pp"] >= 3 and diff["S4_minus_L"]["ci_excludes_zero"],
                       "B-4": diff["S2_minus_S4"]["delta_pp"] >= 0}
    else:
        predictions = {}
    return {"block": block, "primary_metric": "strict", "question_count": len(ids),
            "finished_subset": "Intersection of completed responses for both arms at every seed included in that comparison.",
            "endpoints": {f"{arm}_s{seed}": {k: cell[k] for k in ("scores", "choices_sha256", "private_raw_sha256")}
                          for (seed, arm), cell in results.items()}, "paired_contrasts": comparisons, "predictions": predictions}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("block", choices=("seed17", "A", "B"))
    cli.add_argument("--root", type=Path, default=ROOT)
    arg = cli.parse_args()
    print(json.dumps(analyze(arg.root, arg.block), indent=2))
