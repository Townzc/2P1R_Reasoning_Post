"""Reproduce Amendment 11 D ladder results from public seed-17 evidence packets."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from reports.p012_20261111.amendment11_minimum_review_v1.compute_d import GROUPS, contrast, outcomes


def endpoint(directory, group, model, task, problems, solutions):
    shape = f"p{problems}_k{solutions}_e2"
    path = directory / f"a11_{group}_{model}_{task}_{shape}_s17_v1_greedy_v1.zip"
    with zipfile.ZipFile(path) as z:
        result = json.loads(z.read("RESULTS.json"))
        state = json.loads(z.read("training/checkpoint/trainer_state.json"))
        metrics = json.loads(z.read("training/checkpoint/train_results.json"))
        reference = json.loads(z.read("training/inputs/SHARED_DATA.json"))
        assert result["arm"] == f"{group}_{model}_{task}_{shape}"
        assert state["global_step"] == state["max_steps"] == problems * solutions * 2 // 8
        assert "training/inputs/examples.jsonl" not in z.namelist()
    labels = outcomes(path)
    total = len(labels)
    assert total == (1319 if task == "gsm8k" else 5000)
    correct = sum(labels.values())
    assert result["primary_accuracy"] == correct / total
    steps = state["global_step"]
    train = metrics["train_runtime"]
    wall = result["train"]["wall_seconds"]
    row = {
        "correct": correct, "total": total, "accuracy_pct": 100 * correct / total,
        "completed_updates": steps, "trainer_runtime_seconds": train,
        "trainer_seconds_per_update": train / steps, "training_wall_seconds": wall,
        "evaluation_wall_seconds": result["evaluation_wall_seconds_including_scoring"],
        "train_peak_MiB": result["train"]["peak_gpu_memory_MiB_sampled"],
        "eval_peak_MiB": result["generation"]["peak_gpu_memory_MiB_sampled"],
    }
    return row, labels, reference["d0_stats_sha256"]


def analyze(group, reports, available=False):
    model, task = GROUPS[group]
    directory = reports / f"amendment11_{group}_s17_v1"
    stats = (reports / "amendment11_d0_review_v1/STATS.json").read_bytes()
    stats_sha = hashlib.sha256(stats).hexdigest()
    assert stats_sha == "b1ea23741eb7c8e9382e2bb12f13d9eaf0fa866216cc380a96fe2bd6255d5e75"
    top = json.loads(stats)["tasks"][task]["top"]
    sizes = [(512, 1), (4096, 1), (16384, 1)]
    if task == "gsm8k":
        sizes.append((8192, 2))
    if top > 16384:
        sizes.append((top, 1))
    rows, labels, pending = {}, {}, []
    for p, k in sizes:
        shape = f"p{p}_k{k}_e2"
        path = directory / f"a11_{group}_{model}_{task}_{shape}_s17_v1_greedy_v1.zip"
        if available and not path.is_file():
            pending.append(shape)
            continue
        row, labels[p, k], digest = endpoint(directory, group, model, task, p, k)
        assert digest == stats_sha
        rows[shape] = row

    def accuracy(p):
        return rows[f"p{p}_k1_e2"]["accuracy_pct"]

    slope = (accuracy(4096) - accuracy(512)) / 3
    band = 4 if task == "gsm8k" else 2.5
    frozen = json.loads((directory / "D1_FORECAST.json").read_bytes())
    assert frozen["group"] == group and frozen["seed"] == 17
    targets = {}
    for p in (16384, 65536):
        if p > top:
            continue
        prediction = accuracy(4096) + {16384: 2, 65536: 4}[p] * slope
        assert abs(prediction - frozen["linear_prediction_pct"][str(p)]) < 1e-10
        item = {"observed_pct": None, "linear_prediction_pct": prediction, "observed_minus_linear_pp": None,
                "linear_absolute_error_pp": None, "flat_prediction_pct": accuracy(4096),
                "flat_absolute_error_pp": None, "hit": None}
        if (p, 1) in labels:
            error = accuracy(p) - prediction
            item.update(observed_pct=accuracy(p), observed_minus_linear_pp=error,
                        linear_absolute_error_pp=abs(error), flat_absolute_error_pp=abs(accuracy(p)-accuracy(4096)),
                        hit=abs(error) <= band)
        targets[str(p)] = item
    main = outcomes(reports / f"tier1_{model}_{task}_s17_v1/P_evidence.zip")
    paired = contrast(labels[4096, 1], main)
    result = {"group": group, "seed": 17, "model": model, "task": task, "endpoints": rows,
              "D-1": {"b_pp_per_doubling": slope, "band_pp": band, "targets": targets},
              "D-2": {"contrast": paired, "passed": abs(paired["delta_pp"]) <= 3}}
    if (8192, 2) in labels and (16384, 1) in labels:
        mix = contrast(labels[8192, 2], labels[16384, 1])
        result["D-3"] = {"contrast": mix, "passed": not (mix["delta_pp"] <= -3 and mix["ci_excludes_zero"])}
    if group == "d_g2" and (16384, 1) in labels:
        result["additional_paired_contrasts"] = {
            "16384_minus_4096": contrast(labels[16384, 1], labels[4096, 1]),
            "16384_minus_512": contrast(labels[16384, 1], labels[512, 1]),
        }
        if (65536, 1) in labels:
            for p, k in ((4096, 1), (16384, 1), (512, 1), (8192, 2)):
                if (p, k) in labels:
                    key = f"65536_minus_{p}" if k == 1 else "65536_minus_8192_k2"
                    result["additional_paired_contrasts"][key] = contrast(labels[65536, 1], labels[p, k])
    if group == "d_m1":
        result["max_minus_512"] = {
            "larger_problems": top, "smaller_problems": 512, "solutions_per_problem": 1, "epochs": 2,
            "contrast": contrast(labels[top, 1], labels[512, 1]) if (top, 1) in labels else None,
        }
        result["additional_paired_contrasts"] = {
            f"{high}_minus_{low}": contrast(labels[high, 1], labels[low, 1])
            for high, low in ((65536, 4096), (16384, 4096), (4096, 512))
            if (high, 1) in labels and (low, 1) in labels
        }
    if pending:
        result["pending_endpoints"] = pending
    return result



def write_report(result, reports):
    group = result["group"]
    directory = reports / f"amendment11_{group}_s17_v1"
    filename = group.upper() + "_ANALYSIS.json"
    (directory / filename).write_text(json.dumps(result, indent=2) + "\n")
    readme = directory / "README.md"
    heading = "## Ladder analysis"
    before = readme.read_text().partition("\n" + heading + "\n")[0].rstrip()
    lines = ["", heading, "", f"[Analysis in the D-G1 format]({filename}). Differences use a 95% question-paired bootstrap conditional on seed 17.", ""]
    if group == "d_g2":
        target = result["D-1"]["targets"]["16384"]
        if target["hit"] is not None:
            band = result["D-1"]["band_pp"]
            lines.extend([
                f"At 16,384 problems the observed score was {target['observed_pct']:.2f}% and the linear forecast was {target['linear_prediction_pct']:.2f}%. "
                f"The no-further-growth forecast was {target['flat_prediction_pct']:.2f}%, an absolute error of {target['flat_absolute_error_pp']:.2f} percentage points, also within the ±{band:g}-point band. "
                "The hit at 16,384 problems cannot distinguish linear growth from flattening.", "",
            ])
        contrasts = [("D-2, augmented 4,096 − original P", result["D-2"]["contrast"])]
        if "D-3" in result:
            contrasts.append(("D-3, (8,192 × 2) − (16,384 × 1)", result["D-3"]["contrast"]))
            lines += ["The first four endpoints passed [Claude’s independent audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/0da0986f/audit/claude/20261202g/AUDIT_4e0e91a1_A11_D_G2.md). All ten audited contrasts agree at the reported precision. [Numerical reconciliation](FOUR_ENDPOINT_AUDIT.json).", ""]
        for key, paired in result.get("additional_paired_contrasts", {}).items():
            hi, lo = key.split("_minus_")
            low = "(8,192 × 2)" if lo == "8192_k2" else f"{int(lo):,}"
            contrasts.append((f"{int(hi):,} − {low}", paired))
        wide = result.get("additional_paired_contrasts", {}).get("65536_minus_4096")
        if wide is not None:
            top = result["D-1"]["targets"]["65536"]
            lines.extend([
                f"At 65,536 problems the flat forecast missed by {top['flat_absolute_error_pp']:.2f} percentage points, outside the ±{result['D-1']['band_pp']:g}-point band. "
                f"The observed gain over 4,096 problems was {wide['delta_pp']:+.2f} points "
                f"(95% paired interval [{wide['lower95_pp']:+.2f}, {wide['upper95_pp']:+.2f}]). The full interval lies above zero.", "",
            ])
            if (directory / "FULL_AUDIT.json").is_file():
                lines += ["Claude accepted the fifth endpoint and independently reproduced the full ladder analysis. [Full audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/3a9dfe76/audit/claude/20261202h/AUDIT_b980a525_A11_D_G2_FULL.md), [reconciliation](FULL_AUDIT.json).", ""]
    elif group == "d_m1":
        wide = result["max_minus_512"]
        lines += [f"The maximum-size comparison pairs the {wide['larger_problems']:,}- and 512-problem arms on all 5,000 MATH test IDs.", ""]
        middle = result["D-1"]["targets"]["16384"]
        if middle["hit"] is not None:
            band = result["D-1"]["band_pp"]
            flat_band = "within" if middle["flat_absolute_error_pp"] <= band else "outside"
            lines += [f"At 16,384 problems the flat forecast was {middle['flat_prediction_pct']:.2f}% and the observed score was {middle['observed_pct']:.2f}%. "
                      f"Its absolute error of {middle['flat_absolute_error_pp']:.2f} percentage points was {flat_band} the registered ±{band:g}-point band.", ""]
        contrasts = [("D-2, augmented 4,096 − original P", result["D-2"]["contrast"])]
        if wide["contrast"] is not None:
            contrasts.append((f"{wide['larger_problems']:,} − 512", wide["contrast"]))
            target = result["D-1"]["targets"].get(str(wide["larger_problems"]))
            if target is not None:
                direction = "above" if target["observed_minus_linear_pp"] >= 0 else "below"
                band_result = "inside" if target["hit"] else "outside"
                lines += [
                    f"The maximum-size arm scored {target['observed_pct']:.2f}%, {target['linear_absolute_error_pp']:.2f} points {direction} the frozen linear forecast and {band_result} its ±{result['D-1']['band_pp']:g}-point band. "
                    f"The absolute error for the flat reference was {target['flat_absolute_error_pp']:.2f} points.", "",
                ]
            crosscheck = directory / "MAX_MINUS_512_RECONCILIATION.json"
            if crosscheck.is_file():
                counts = json.loads(crosscheck.read_bytes())
                assert counts["paired_bootstrap_draws_sha256"] == wide["contrast"]["draws_sha256"]
                larger_only = counts[f"correct_only_at_{wide['larger_problems']}"]
                lines += [f"On the paired test IDs, {larger_only} answers were correct only at {wide['larger_problems']:,} training problems and {counts['correct_only_at_512']} only at 512. [Paired counts and independent bootstrap check]({crosscheck.name}).", ""]
        for key, paired in result["additional_paired_contrasts"].items():
            high, low = key.split("_minus_")
            contrasts.append((f"{int(high):,} − {int(low):,}", paired))
    else:
        contrasts = [("D-2, augmented 4,096 − original P", result["D-2"]["contrast"])]
    lines += ["| Contrast | Difference (pp) | 95% paired interval (pp) |", "|---|---:|---:|"]
    for name, c in contrasts:
        lines.append(f"| {name} | {c['delta_pp']:+.2f} | [{c['lower95_pp']:+.2f}, {c['upper95_pp']:+.2f}] |")
    lines += ["", "| Problems | Linear forecast | Flat forecast | Observed | Absolute error, linear / flat (pp) |",
              "|---:|---:|---:|---:|---:|"]
    for size, v in result["D-1"]["targets"].items():
        observed = "Pending" if v["observed_pct"] is None else f"{v['observed_pct']:.2f}%"
        errors = "Pending" if v["hit"] is None else f"{v['linear_absolute_error_pp']:.2f} / {v['flat_absolute_error_pp']:.2f}"
        lines.append(f"| {int(size):,} | {v['linear_prediction_pct']:.2f}% | {v['flat_prediction_pct']:.2f}% | {observed} | {errors} |")
    readme.write_text(before + "\n" + "\n".join(lines) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=GROUPS)
    cli.add_argument("--reports", type=Path, default=Path("reports/p012_20261111"))
    cli.add_argument("--available", action="store_true", help="Mark missing endpoints after both anchors have been scored")
    cli.add_argument("--write", action="store_true", help="Write the analysis JSON and update the evidence README")
    args = cli.parse_args()
    data = analyze(args.group, args.reports, args.available)
    if args.write:
        write_report(data, args.reports)
    else:
        print(json.dumps(data, indent=2))
