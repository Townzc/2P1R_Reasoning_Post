"""Recompute the D-G1 replication from the public per-question labels."""
import argparse
import json
import math
from pathlib import Path
import zipfile

from analysis.p012_registered import two_seed_contrast
from operations.p012.a11_b1_replication import archive, verify_training
from operations.p012.a11_e1_analysis import summary
from reports.p012_20261111.amendment11_minimum_review_v1.compute_d import contrast, outcomes


def d_g1(reports):
    scores = {}
    labels = {}
    for size in (512, 4096, 16384):
        by_seed = {}
        hashes = set()
        for seed in (17, 29):
            path = archive(reports, "d_g1", "llama_base", "gsm8k", f"p{size}_k1_e2", seed)
            hashes.add(verify_training(path, seed))
            with zipfile.ZipFile(path) as src:
                assert json.loads(src.read("RESULTS.json"))["arm"] == f"d_g1_llama_base_gsm8k_p{size}_k1_e2"
            by_seed[str(seed)] = outcomes(path)
            assert len(by_seed[str(seed)]) == 1319
        assert len(hashes) == 1
        labels[size] = by_seed
        scores[str(size)] = {seed: summary(value) for seed, value in by_seed.items()}

    directory = reports / "amendment11_d_g1_s29_v1"
    freeze = json.loads((directory / "D1_FORECAST.json").read_bytes())
    assert freeze["group"] == "d_g1" and freeze["seed"] == 29
    for size in (512, 4096):
        assert freeze["anchors"][str(size)]["correct"] == scores[str(size)]["29"]["correct"]
    flat = scores["4096"]["29"]["accuracy_pct"]
    slope = (flat - scores["512"]["29"]["accuracy_pct"]) / 3
    predicted = flat + 2 * slope
    assert math.isclose(predicted, freeze["linear_prediction_pct"]["16384"], abs_tol=1e-12)
    observed = scores["16384"]["29"]["accuracy_pct"]
    original = outcomes(reports / "tier1_llama_base_gsm8k_s17_v1/P_evidence.zip")
    d2 = contrast(labels[4096]["29"], original)
    return {
        "scores": scores,
        "D-1_seed29": {"b_pp_per_doubling": slope, "linear_prediction_pct": predicted,
                       "flat_prediction_pct": flat, "observed_pct": observed,
                       "linear_error_pp": abs(observed - predicted), "flat_error_pp": abs(observed - flat),
                       "hit": abs(observed - predicted) <= freeze["registered_half_band_pp"]},
        "D-2_seed29": {"contrast_vs_original_seed17_P": d2, "passed": abs(d2["delta_pp"]) <= 3},
        "16384_minus_512": two_seed_contrast(labels[16384], labels[512]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=Path("reports/p012_20261111"))
    args = parser.parse_args()
    print(json.dumps({"group": "d_g1", "training_seeds": [17, 29], "results": d_g1(args.reports)}, indent=2))
