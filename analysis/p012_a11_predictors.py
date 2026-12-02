"""A11 section 6, using the registered outcome reader on original A8 endpoints."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import fmean
import zipfile

from .p012_registered import bound_file, digest, outcomes

ROOT = Path("reports/p012_20261111")
CELLS = {"L": (512, 1, 2), "P": (4096, 1, 2), "K8": (512, 8, 2), "R": (512, 1, 16)}
GROUPS = {"A": "llama_base_gsm8k", "B": "llama_instruct_gsm8k",
          "C": "qwen_instruct_gsm8k", "T": "tinker_4b_math"}
CLAUDE = {"formula": [20, 2.10, 2.67], "c=b": [22, 1.74, 2.33], "nearest": [20, 3.37, 5.03]}


def read(path):
    return json.loads(Path(path).read_text())


def endpoint(raw, labels, count, expected_ids):
    archive = Path(raw["archive"])
    if archive != Path(labels["archive"]):
        raise ValueError("Mismatched endpoint archives")
    if "archive_sha256" in raw and digest(archive) != raw["archive_sha256"]:
        raise ValueError("Archive digest mismatch")
    with zipfile.ZipFile(archive) as z:
        ids = []
        for spec in [raw, labels]:
            checksum = hashlib.sha256()
            records = []  # Only scored label fields are retained here.
            with z.open(spec["member"]) as f:
                for line in f:
                    checksum.update(line)
                    item = json.loads(line)
                    if spec is raw:
                        if item["draw"] != 0:
                            raise ValueError("Expected greedy output")
                        ids.append(item["id"])
                    else:
                        records.append({k: item[k] for k in ("id", "draw", "correct", "needs_judge") if k in item})
            if checksum.hexdigest() != spec["sha256"]:
                raise ValueError("Endpoint member digest mismatch")
        values = outcomes(records, ids)
    if len(values) != count or (expected_ids and expected_ids != set(ids)):
        raise ValueError("Frozen question set mismatch")
    expected_ids.update(ids)
    return {"correct": sum(values.values()), "n": count, "accuracy_pp": 100 * sum(values.values()) / count,
            "archive": str(archive), "raw_sha256": raw["sha256"], "labels_sha256": labels["sha256"]}


def calibrations(group, folder, ids):
    result = {}
    if group != "T":
        anchor = read(folder / "REGISTERED_ANCHORS.json")
        restoration = {r["restore_path"]: r["public_source"] for r in anchor["public_source_locations"]}
    for cell in CELLS:
        rows = []
        for seed in ("17", "29"):
            if group == "T":
                index = read(ROOT / f"tinker_lora_4b_math_seed{seed}_complete_v1/RESULTS.json")
                table, prefix = ("cells", "source") if seed == "17" else ("rows", "result")
                entry = next(r for r in index[table] if r["cell"] == cell)
                src = Path(entry[prefix + "_path"])
                expected_hash = entry[prefix + "_sha256"]
                if digest(src) != expected_hash:
                    src = src.with_name("RESULTS_before8a8fac5c.json")
                src = bound_file({"path": str(src), "sha256": expected_hash})
                evidence = read(src)
                archive = str(src.parent / "evidence.zip")
                raw = {"archive": archive, "member": "evaluation/generation/raw.jsonl", "sha256": evidence["raw_sha256"]}
                labels = {"archive": archive, "member": "scores/labels.jsonl", "sha256": evidence["labels_sha256"]}
            else:
                info = anchor["inputs"]["by_seed"][seed][cell]
                raw, labels = [dict(restoration[info[k]["path"]], sha256=info[k]["sha256"]) for k in ("raw", "labels")]
            rows.append(endpoint(raw, labels, 5000 if group == "T" else 1319, ids) | {"seed": int(seed)})
        result[cell] = {"accuracy_pp": fmean(r["accuracy_pp"] for r in rows), "endpoints": rows}
    return result


def predictors(dose, calibration):
    p, k, e = dose
    a = calibration["L"]["accuracy_pp"]
    b, c, s = [(calibration[name]["accuracy_pp"] - a) / 3 for name in ("P", "K8", "R")]
    common = a + b * math.log2(p / 512) + s * math.log2(e / 2)
    distances = {key: sum(abs(math.log2(x / y)) for x, y in zip(dose, anchor, strict=True))
                 for key, anchor in CELLS.items()}
    nearest = [key for key in distances if distances[key] == min(distances.values())]
    return {"formula": common + c * math.log2(k), "c=b": common + b * math.log2(k),
            "c=s": common + s * math.log2(k), "constant_L": a, "constant_P": calibration["P"]["accuracy_pp"],
            "nearest": fmean(calibration[n]["accuracy_pp"] for n in nearest)}, nearest


def aggregate(rows):
    result = {}
    for name in rows[0]["predictions"]:
        errors = [r["predictions"][name] - r["accuracy_pp"] for r in rows]
        result[name] = {"n": len(rows), "hits": sum(abs(x) <= r["band_pp"] for x, r in zip(errors, rows)),
                        "mae_pp": fmean(map(abs, errors)), "rmse_pp": math.sqrt(fmean(x*x for x in errors)),
                        "over_5pp": sum(abs(x) > 5 for x in errors)}
    return result


def analyze():
    rows, calibration = [], {}
    ids_by_task = {"math": set(), "gsm8k": set()}
    for group, setting in GROUPS.items():
        folder = ROOT / f"amendment8_{group}_results_review_v1"
        task = "math" if group == "T" else "gsm8k"
        ids = ids_by_task[task]
        calibration[group] = calibrations(group, folder, ids)
        frozen = read(folder / "A8_PREDICTIONS.json")[setting]["rows"]
        records = read(folder / "ENDPOINTS.json")["endpoints"]
        if len(records) != {"A": 10, "B": 7, "C": 5, "T": 4}[group]:
            raise ValueError("Incomplete group")
        for record, expected in zip(records, frozen, strict=True):
            proof = record["public_evidence"]
            item = endpoint(proof["raw"], proof["labels"], len(ids), ids)
            dose = expected["cell"]
            pred, nearest = predictors(dose, calibration[group])
            if expected != record["prediction"]["prediction"] or any(
                not math.isclose(pred[k], expected[field], abs_tol=1e-10)
                for k, field in [("formula", "pred"), ("c=b", "alt_N"), ("c=s", "alt_P")]):
                raise ValueError("Raw calibrators disagree with the frozen predictions: " + record["run_id"])
            rows.append(item | {"group": group, "run_id": record["run_id"], "dose": dose, "predictions": pred,
                                "nearest_anchors": nearest, "band_pp": 2.5 if task == "math" else 4.0})
    total = aggregate(rows)
    differences = {k: {"expected": target, "recomputed": [total[k]["hits"], round(total[k]["mae_pp"], 2),
                    round(total[k]["rmse_pp"], 2)]} for k, target in CLAUDE.items()}
    audit_tables = {}
    table_residuals = []
    for group, source in zip("ABCT", ("20261114j", "20261114k", "20261115a", "20261115b"), strict=True):
        path, = Path("audit/claude", source).glob("*.md")
        audit_tables[group] = {"path": str(path), "sha256": digest(path)}
        lines = [line for line in path.read_text().splitlines() if re.match(r"^\| " + group + r"\d{2} \| \(", line)]
        group_rows = [r for r in rows if r["group"] == group]
        for line, row in zip(lines, group_rows, strict=True):
            fields = [field.strip().strip("*") for field in line.strip("|").split("|")]
            hit_column = next(i for i, field in enumerate(fields) if field in ("是", "否"))
            printed = float(fields[hit_column + 1].replace("−", "-"))
            residual = row["accuracy_pp"] - row["predictions"]["c=b"]
            if fields[0].lower() != row["run_id"].split("_")[1] or abs(printed - residual) > 0.005000001:
                raise ValueError("Published c=b residual differs beyond printing precision")
            row["audit_table_c_equals_b_residual_pp"] = printed
            table_residuals.append(printed)
    printed_rmse = math.sqrt(fmean(r*r for r in table_residuals))
    explained = (round(printed_rmse, 2) == CLAUDE["c=b"][2]
                 and differences["c=b"]["recomputed"][:2] == CLAUDE["c=b"][:2]
                 and all(v["expected"] == v["recomputed"] for k, v in differences.items() if k != "c=b"))
    return {"review_tables": audit_tables, "c_equals_b_rmse_from_printed_residuals": printed_rmse,
            "difference_reconciled_from_published_tables": explained, "plan": "0b9ade5f0b75b8154d2571ab9c800d17d0e8ed1a", "pooled": total,
            "by_group": {g: aggregate([r for r in rows if r["group"] == g]) for g in GROUPS},
            "claude_comparison": differences, "agrees_at_reported_precision": all(
                v["expected"] == v["recomputed"] for v in differences.values()),
            "endpoints": rows, "calibration": calibration}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = analyze()
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(json.dumps(result["pooled"], indent=2))
    if not (result["agrees_at_reported_precision"] or result["difference_reconciled_from_published_tables"]):
        raise SystemExit("Reconcile the differences before proceeding.")
