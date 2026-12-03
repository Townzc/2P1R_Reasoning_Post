"""Summarize the B1 training-seed replication from public packets."""
import argparse
import json
from pathlib import Path
import zipfile

from analysis.p012_registered import two_seed_contrast
from reports.p012_20261111.amendment11_minimum_review_v1.compute_b1 import release


def archive(reports, group, model, task, shape, seed):
    root = reports / f"amendment11_{group}_s{seed}_v1"
    matches = sorted(root.glob(f"a11_{group}_{model}_{task}_{shape}_s{seed}_v[12]_greedy_v[12].zip"))
    if len(matches) != 1:
        raise ValueError(f"Expected one successful {group} {model} {shape} packet for seed {seed}")
    return matches[0]


def verify_training(path, seed):
    with zipfile.ZipFile(path) as src:
        manifest = json.loads(src.read("training/MANIFEST.json"))
        cfg = manifest["effective_config"]
        assert cfg["seed"] == cfg["data_seed"] == seed
        return manifest["dataset"]["sha256"]


def b1(reports):
    results = {}
    shapes = {"L": "p512_k1_e2", "P": "p4096_k1_e2", "R": "p512_k1_e16"}
    for model in ("qwen_instruct", "llama_instruct"):
        labels = {arm: {} for arm in shapes}
        scores = {}
        for arm, shape in shapes.items():
            scores[arm] = {}
            hashes = set()
            for seed in (17, 29):
                path = archive(reports, "b1", model, "math", shape, seed)
                hashes.add(verify_training(path, seed))
                record, labels[arm][str(seed)] = release(path)
                assert record["arm"] == f"b1_{model}_math_{shape}"
                scores[arm][str(seed)] = {key: record[key] for key in ("full_primary", "math500_primary")}
            assert len(hashes) == 1
        # The greedy untrained baseline was already evaluated in the primary run.
        _, base = release(archive(reports, "b1", model, "math", "base", 17))
        pairs = {name: two_seed_contrast(labels[high], labels[low])
                 for name, high, low in (("P-L", "P", "L"), ("R-L", "R", "L"))}
        pairs["P-base"] = two_seed_contrast(labels["P"], {"17": base, "29": base})
        if model == "qwen_instruct":
            original = reports / "tier1_qwen_instruct_math_s17_v1/L_evidence.zip"
            _, main_l = release(original, baseline_protocol=True)
            pairs["L-original_L_seed17"] = two_seed_contrast(labels["L"], {"17": main_l, "29": main_l})
        results[model] = {"scores": scores, "paired_contrasts": pairs}
    return results



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=Path("reports/p012_20261111"))
    args = parser.parse_args()
    print(json.dumps({"group": "b1", "training_seeds": [17, 29], "results": b1(args.reports)}, indent=2))
