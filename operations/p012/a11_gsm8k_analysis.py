"""Reproduce the G1, S1 and H1 seed-17 analyses from their public GSM8K packets."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import zipfile

from operations.p012.a11_e1_analysis import summary
from reports.p012_20261111.amendment11_minimum_review_v1.compute_d import contrast, outcomes


# The prediction table frozen in Amendment 11, section 4 (0b9ade5f).
PREDICTORS = ("first_formula", "new_solution_equals_new_problem", "second_formula")
G1_PREDICTIONS = {
    (1024, 2): (24.12, 26.11, 26.05),
    (1024, 8): (30.22, 36.19, 31.69),
    (2048, 4): (32.21, 36.19, 34.60),
    (2048, 8): (35.26, 41.23, 37.42),
}


def packet(reports, group, student, cell):
    directory = reports / f"amendment11_{group}_s17_v1"
    pattern = f"a11_{group}_{student}_gsm8k_{cell}_s17_v[12]_greedy_v[12].zip"
    matches = sorted(directory.glob(pattern))
    if len(matches) != 1:
        raise ValueError(f"Expected one successful endpoint for {cell}, found {len(matches)}")
    return matches[0]


def g1(reports):
    endpoints = []
    errors = {name: [] for name in PREDICTORS}
    original = outcomes(reports / "tier1_llama_base_gsm8k_s17_v1/L_evidence.zip")
    for (p, k), values in G1_PREDICTIONS.items():
        predictions = dict(zip(PREDICTORS, values))
        labels = outcomes(packet(reports, "g1", "llama_base", f"p{p}_k{k}_e2"))
        assert len(labels) == 1319 and labels.keys() == original.keys()
        score = summary(labels)
        endpoints.append({"p": p, "k": k, "predictions": predictions, **score})
        for predictor, prediction in predictions.items():
            errors[predictor].append(score["accuracy_pct"] - prediction)

    metrics = {}
    for predictor, residuals in errors.items():
        n = len(residuals)
        metrics[predictor] = {
            "mae_pp": sum(abs(v) for v in residuals) / n,
            "rmse_pp": math.sqrt(sum(v * v for v in residuals) / n),
            "over_5pp": sum(abs(v) > 5 for v in residuals),
            "within_4pp": sum(abs(v) <= 4 for v in residuals),
        }
    second = metrics["second_formula"]
    return {
        "endpoints": endpoints, "signed_errors_pp": errors, "predictors": metrics,
        "G1-a": second["within_4pp"] == len(endpoints),
        "G1-b": all(second["rmse_pp"] < metrics[name]["rmse_pp"] for name in PREDICTORS[:2]),
    }


def parents(path):
    with zipfile.ZipFile(path) as archive:
        rows = archive.read("training/inputs/examples.jsonl")
        dataset = json.loads(archive.read("training/MANIFEST.json"))["dataset"]
    assert hashlib.sha256(rows).hexdigest() == dataset["sha256"]
    ids = {json.loads(row)["parent_id"] for row in rows.splitlines()}
    assert len(ids) == len(rows.splitlines()) == dataset["rows"] == 512
    return ids


def s1(reports):
    results = {}
    for student in ("llama_base", "qwen_instruct"):
        original = reports / f"tier1_{student}_gsm8k_s17_v1/L_evidence.zip"
        original_outcomes = outcomes(original)
        assert len(original_outcomes) == 1319
        original_parents = parents(original)
        samples = {"original": summary(original_outcomes)}
        for redraw in (20261203, 20261204, 20261205):
            path = packet(reports, "s1", student, f"p512_k1_e2_draw{redraw}")
            labels = outcomes(path)
            samples[str(redraw)] = {
                **summary(labels), "overlap_with_original": len(parents(path) & original_parents),
                "contrast_vs_original": contrast(labels, original_outcomes),
            }
        scores = [sample["accuracy_pct"] for sample in samples.values()]
        spread = max(scores) - min(scores)
        results[student] = {"samples": samples, "range_pp": spread, "within_4pp": spread <= 4}
    return results


def h1(reports):
    results = {}
    for rate, suffix in (("3e-6", "3em06"), ("3e-5", "3em05")):
        p = outcomes(packet(reports, "h1", "llama_instruct", f"p4096_k1_e2_lr{suffix}"))
        r = outcomes(packet(reports, "h1", "llama_instruct", f"p512_k1_e16_lr{suffix}"))
        paired = contrast(p, r)
        assert paired["n_questions"] == 1319
        results[rate] = {
            "P": summary(p), "R": summary(r), "P_minus_R": paired,
            "passed": paired["delta_pp"] >= 3 and paired["ci_excludes_zero"],
        }
    return results


def additional_contrasts(group, reports):
    if group == "g1":
        main = outcomes(packet(reports, "g1", "llama_base", "p2048_k8_e2"))
        augmented = outcomes(packet(reports, "d_g1", "llama_base", "p16384_k1_e2"))
        return {"main_p2048_k8_minus_augmented_p16384_k1": contrast(main, augmented)}

    if group == "s1":
        tier1 = reports / "tier1_qwen_instruct_gsm8k_s17_v1"
        main_p = outcomes(tier1 / "P_evidence.zip")
        files = {"original": tier1 / "L_evidence.zip"}
        for redraw in (20261203, 20261204, 20261205):
            files[str(redraw)] = packet(reports, "s1", "qwen_instruct", f"p512_k1_e2_draw{redraw}")
        return {"qwen_instruct_main_P_minus_subset_L": {
            name: contrast(main_p, outcomes(path)) for name, path in files.items()
        }}

    tier1 = reports / "tier1_llama_instruct_gsm8k_s17_v1"
    low_rate_r = outcomes(packet(reports, "h1", "llama_instruct", "p512_k1_e16_lr3em06"))
    return {
        "R_3e-6_minus_L_1e-5": contrast(low_rate_r, outcomes(tier1 / "L_evidence.zip")),
        "P_minus_R_at_1e-5": contrast(outcomes(tier1 / "P_evidence.zip"), outcomes(tier1 / "R_evidence.zip")),
    }


if __name__ == "__main__":
    groups = {"g1": g1, "s1": s1, "h1": h1}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=groups)
    parser.add_argument("--reports", type=Path, default=Path("reports/p012_20261111"))
    args = parser.parse_args()
    print(json.dumps({"group": args.group, "seed": 17, "results": groups[args.group](args.reports),
                      "additional_paired_contrasts": additional_contrasts(args.group, args.reports)}, indent=2))
