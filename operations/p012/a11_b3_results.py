"""Recompute the Addendum 3 endpoint metrics and conditional contrasts from choice records."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile

from analysis.p012_registered import bootstrap_delta, differences

UNBOXED = {"explicit_letter", "exact_option_text", "unresolved", "conflicting"}


def evaluate(rows):
    strict, tolerant = {}, {}
    finished = valid_box = unboxed = 0
    for row in rows:
        key, category = row["id"], row["recognition_category"]
        if row["draw"] != 0 or key in strict or category not in UNBOXED | {"valid_box", "invalid_box", "length_limit"}:
            raise ValueError("Expected distinct greedy responses with a registered recognition category")
        ended = category != "length_limit"
        strict[key] = ended and row["strict_prediction"] == row["gold"]
        tolerant[key] = strict[key] or (category in {"explicit_letter","exact_option_text"} and row["recognized_letter"] == row["gold"])
        finished += ended
        valid_box += category == "valid_box"
        unboxed += category in UNBOXED
    count = len(strict)
    if count != 1572:
        raise ValueError("Expected all 1,572 LogiQA test questions")
    metrics = {"total": count, "strict_correct": sum(strict.values()), "strict_accuracy_pct": 100 * sum(strict.values()) / count,
               "tolerant_correct": sum(tolerant.values()), "tolerant_accuracy_pct": 100 * sum(tolerant.values()) / count,
               "finished": finished, "finished_valid_box": valid_box, "finished_unboxed": unboxed, "length_limit": count-finished,
               "valid_box_pct_among_finished": 100 * valid_box / finished if finished else None}
    return metrics, {"strict": strict, "tolerant": tolerant}


def analysis(directory):
    scores, labels = {}, {}
    for arm in ("L", "P", "R", "S2", "S4"):
        path = directory / (arm + ".zip")
        if path.is_file():
            with ZipFile(path) as z:
                rows = map(json.loads, z.read("evaluation/CHOICES.jsonl").splitlines())
                scores[arm], labels[arm] = evaluate(rows)
                if scores[arm] != json.loads(z.read("RESULTS.json"))["scores"]:
                    raise ValueError(f"Archived {arm} metrics disagree with the question-level records")
    result = {"rule": "P012 A11 B3 Addendum 3 corrected screen", "original_B3-0": False, "seed": 17,
              "primary_metric": "strict", "scores": scores}
    if set(("L","P","R")) - set(scores):
        return result
    contrasts = {}
    for hi, lo in (("P","L"), ("R","L"), ("S2","P"), ("S4","P"), ("S4","S2")):
        if hi in labels and lo in labels:
            contrasts[hi + "_minus_" + lo] = {
                metric: bootstrap_delta(differences(labels[hi][metric], labels[lo][metric])) for metric in ("strict", "tolerant")
            }
    format_pass = all(scores[a]["finished"] > 0 and 100 * scores[a]["finished_valid_box"] >= 95 * scores[a]["finished"]
                      for a in ("L", "P", "R"))
    metrics = ["strict"] if format_pass else ["strict","tolerant"]
    gain = all(contrasts["P_minus_L"][m]["delta_pp"] >= 3 and contrasts["P_minus_L"][m]["ci_excludes_zero"] for m in metrics)
    harm = all(contrasts["R_minus_L"][m]["delta_pp"] <= -3 and contrasts["R_minus_L"][m]["ci_excludes_zero"] for m in metrics)
    useful = 100 * scores["L"]["strict_correct"] >= 46 * scores["L"]["total"]
    length_pass = all(10 * scores[a]["length_limit"] <= scores[a]["total"] for a in ("L","P"))
    result.update(paired_contrasts=contrasts, decision_metrics=metrics,
                  predictions={"B3-1": gain,"B3-2": harm,"B3-3": format_pass,"B3-4": useful,"B3-5": length_pass},
                  train_S2_S4=gain and useful)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(analysis(parser.parse_args().directory), indent=2))
