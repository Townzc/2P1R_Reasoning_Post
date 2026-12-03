"""Reconcile B1 primary scores and the four seed-17 predictions from released evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from analysis.p012_registered import POLICY, bootstrap_delta, differences


def release(path, *, baseline_protocol=False):
    with zipfile.ZipFile(path) as archive:
        result = json.loads(archive.read("scores/SUMMARY.json" if baseline_protocol else "RESULTS.json"))
        manifest = json.loads(archive.read("scores/MANIFEST.json"))
        buf = archive.read("scores/labels.jsonl")
        if hashlib.sha256(buf).hexdigest() != manifest["labels_sha256"]:
            raise ValueError(f"Label binding failed: {path.name}")
        key = "correct" if baseline_protocol else "correct_exact_or_math_verify"
        labels = {}
        for row in map(json.loads, buf.splitlines()):
            if row["id"] in labels or row["draw"] != 0 or type(row[key]) is not bool:
                raise ValueError("B1 needs a single resolved label per question")
            labels[row["id"]] = row[key]
        if len(labels) != 5000:
            raise ValueError("Unexpected full MATH denominator")
        if baseline_protocol:
            if result["accuracy"] != sum(labels.values()) / len(labels):
                raise ValueError("Reference score mismatch")
            return result, labels
        raw = archive.read("evaluation/inputs.jsonl")
        if hashlib.sha256(raw).hexdigest() != manifest["input_sha256"]:
            raise ValueError("Frozen input changed")
        inputs = [json.loads(line) for line in raw.splitlines()]
        subset = {row["id"] for row in inputs if row["math500_id"] is not None}
        if len(subset) != 500 or len(inputs) != len(labels) or {r["id"] for r in inputs} != set(labels):
            raise ValueError("MATH-500 binding mismatch")
        for name, outcomes in (("full_primary",labels),("math500_primary",{k:labels[k] for k in subset})):
            rec = result[name]
            if (rec["correct"],rec["total"]) != (sum(outcomes.values()),len(outcomes)):
                raise ValueError("Report does not reproduce the exact-or-math-verify scores")
        if result["primary_metric"] != "li_exact_or_math_verify":
            raise ValueError("Unexpected scoring protocol")
        return result, labels


def analyze(runs, reference):
    suffixes = {"base":"base","L":"p512_k1_e2","P":"p4096_k1_e2","R":"p512_k1_e16"}
    result = {"seed":17,"paired_bootstrap":{k:POLICY[k] for k in ("replicates","seed","generator","numpy_version","quantile_method","unit","order","policy_freeze_commit")},
              "interval_interpretation":"Pointwise 95% paired question bootstrap, conditional on the single observed training seed 17.","models":{}}
    deltas = {}
    for model in ("qwen_instruct","llama_instruct"):
        endpoints, labels = {}, {}
        for arm, suffix in suffixes.items():
            name = f"b1_{model}_math_{suffix}"
            archive = runs / f"a11_{name}_s17_v1_greedy_v1" / "evidence.zip"
            if not archive.is_file():
                archive = runs / f"a11_{name}_s17_v1_greedy_v1.zip"
            rec, labels[arm] = release(archive)
            if rec["arm"] != name:
                raise ValueError("Inconsistent B1 arm")
            endpoints[arm] = {key:rec[key] for key in ("full_primary","math500_primary","train","generation","evaluation_wall_seconds_including_scoring","git")}
        deltas[model] = {name:bootstrap_delta(differences(labels[hi],labels[lo])) for name,hi,lo in (("P-L","P","L"),("R-L","R","L"),("P-base","P","base"))}
        if model == "qwen_instruct":
            _, original = release(reference/"tier1_qwen_instruct_math_s17_v1/L_evidence.zip",baseline_protocol=True)
            deltas[model]["L-original_L"] = bootstrap_delta(differences(labels["L"], original))
        result["models"][model] = {"endpoints":endpoints,"contrasts":deltas[model]}
    tests = {
        "B1-a":any(v["P-L"]["delta_pp"] >= 3 and v["P-L"]["ci_excludes_zero"] for v in deltas.values()),
        "B1-b":deltas["qwen_instruct"]["L-original_L"]["delta_pp"] >= 5,
        "B1-c":all(v["R-L"]["delta_pp"] <= -3 and v["R-L"]["ci_excludes_zero"] for v in deltas.values()),
        "B1-d":abs(deltas["qwen_instruct"]["P-base"]["delta_pp"]) <= 4,
    }
    result["predictions"] = tests
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs",type=Path)
    parser.add_argument("references",type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.runs,args.references),indent=2))
