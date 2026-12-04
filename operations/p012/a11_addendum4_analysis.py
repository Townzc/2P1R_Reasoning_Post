"""Reproduce Addendum 4 from the released question-level evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from analysis.p012_registered import DATA_SHA, MODELS, bootstrap_delta, differences, outcomes
from experiments.p012.a11_addendum4_data import SETTINGS, SIZES
from experiments.p012.a11_v1 import question_scores, sample_seed
from experiments.p012.evaluation import sha256_file
from operations.p012.a11_b1_replication import archive

ARMS = {"L": "p512_k1_e2", "P": "p4096_k1_e2", "K8": "p512_k8_e2", "R": "p512_k1_e16"}
RATES = (3e-6, 1e-5, 3e-5)
PAIRS = (("P", "L"), ("P", "K8"), ("P", "R"), ("L", "R"), ("K8", "R"))


def read_member(z, path, expected):
    blob = z.read(path)
    if sha256(blob).hexdigest() != expected:
        raise ValueError(f"Evidence hash differs for {path}")
    return blob


def greedy(path, metrics=False):
    with ZipFile(path) as z:
        scoring = json.loads(z.read("scores/MANIFEST.json"))
        inputs = read_member(z, "evaluation/inputs.jsonl", scoring["input_sha256"])
        ids = [json.loads(line)["id"] for line in inputs.splitlines()]
        labels = read_member(z, "scores/labels.jsonl", scoring["labels_sha256"])
        values = outcomes(map(json.loads, labels.splitlines()), ids)
        summary = json.loads(z.read("scores/SUMMARY.json"))
        if len(ids) != summary["questions"] or summary["accuracy"] != sum(values.values()) / len(ids):
            raise ValueError("Incorrect greedy endpoint totals")
        if not metrics:
            return ids, values
        n_cap = n_normal = n_normal_correct = tokens = 0
        seen = set()
        raw_digest = sha256()
        with z.open("evaluation/generation/raw.jsonl") as raw:
            for line in raw:
                raw_digest.update(line)
                row = json.loads(line)
                key = row["id"]
                if key not in values or key in seen or row["draw"] != 0:
                    raise ValueError("Unexpected greedy generation")
                seen.add(key)
                normal = row["finish_reason"] == "stop" and not row["length_capped"] and (
                    row["stopped_on_terminator"] or row["string_stop"])
                n_normal += bool(normal)
                n_normal_correct += bool(normal) and values[key]
                n_cap += row["length_capped"]
                tokens += len(row["token_ids"])
        if seen != values.keys() or raw_digest.hexdigest() != scoring["raw_sha256"]:
            raise ValueError("Incomplete or unbound greedy generations")
        n = len(ids)
        term_name = "TERMINATION.json" if "TERMINATION.json" in z.namelist() else "TERMINATION_A4.json"
        term = json.loads(z.read(term_name))
        if ((term["raw_sha256"], term["labels_sha256"]) != (scoring["raw_sha256"], scoring["labels_sha256"])
                or (n_normal, n_normal_correct, n_cap) != tuple(term["all"][k] for k in (
                    "normally_terminated_count", "normally_terminated_correct", "length_cap_count"))
                or tokens / n != summary["mean_completion_tokens"]):
            raise ValueError("Greedy termination or token totals differ from the released evidence")
        return ids, values, {"correct": sum(values.values()), "questions": n, "accuracy_pct": pct(values),
                             "length_cap_count": n_cap, "length_cap_pct": 100 * n_cap / n,
                             "normally_ended": n_normal, "normally_ended_correct": n_normal_correct,
                             "normally_ended_accuracy_pct": 100 * n_normal_correct / n_normal if n_normal else None,
                             "mean_output_tokens": tokens / n}


def training_binding(path, model, task, problems, paths, epochs, lr, expected_sha):
    with ZipFile(path) as z:
        g = json.loads(z.read("evaluation/generation/MANIFEST.json"))["config"]
        if (g["task"], g["protocol"], g["temperature"], g["n"], g["max_tokens"]) != (task, "omi2", 0, 1, 4096):
            raise ValueError("Unexpected greedy evaluation config")
        if problems == 0:
            if g["model"] != MODELS[model] or g["training_run_id"] is not None or "training/MANIFEST.json" in z.namelist():
                raise ValueError("P1 untuned endpoint is not the original snapshot")
            return {"rows": 0, "training_file_sha256": None}
        t = json.loads(z.read("training/MANIFEST.json"))
        cfg, data, dose = t["effective_config"], t["dataset"], t["dose"]
        read_member(z, "training/inputs/examples.jsonl", expected_sha)
        read_member(z, "training/CHECKPOINT_FILES.json", g["checkpoint_manifest_sha256"])
        if (g["training_run_id"] != t["run_id"] or t["model"]["repo"] != MODELS[model]
                or (data["rows"], data["sha256"]) != (problems * paths, expected_sha)
                or (cfg["num_train_epochs"], cfg["learning_rate"], cfg["seed"], cfg["cutoff_len"],
                    cfg["per_device_train_batch_size"], cfg["gradient_accumulation_steps"]) != (epochs, lr, 17, 4096, 8, 1)
                or (dose["parents"], dose["paths_per_parent"], dose["expected_updates"]) !=
                   (problems, paths, problems * paths * epochs // 8)):
            raise ValueError("Endpoint training bytes, model, or dose differ")
        return {"rows": data["rows"], "training_file_sha256": expected_sha}


def pct(labels):
    return 100 * sum(labels.values()) / len(labels)


def paired(high, low):
    return bootstrap_delta(differences(high, low))


def at_least(contrast, threshold):
    return contrast["delta_pp"] >= threshold and contrast["ci_excludes_zero"]


def p1(reports):
    results = {}
    tests = {}
    math_gains = []
    thresholds = {}
    index = json.loads((reports / "amendment11_addendum4_review_v1/DATA.json").read_bytes())
    for model, task in SETTINGS:
        original = reports / f"tier1_{model}_{task}_s17_v1"
        paths = {p: archive(reports, "p1", model, task, f"p{p}_k1_e2" if p else "base", 17)
                 for p in (0, *SIZES)}
        paths.update({512: original / "L_evidence.zip", 4096: original / "P_evidence.zip"})
        cells, labels, order = {}, {}, None
        for p, path in paths.items():
            ids, data, summary = greedy(path, metrics=True)
            if (order is not None and ids != order) or len(ids) != (5000 if task == "math" else 1319):
                raise ValueError("P1 evaluation question order or count differs")
            order = ids
            labels[p] = data
            expected = None
            if p in (512, 4096):
                expected = DATA_SHA[task]["L" if p == 512 else "P"]
            elif p:
                expected = index["prefixes"][task]["files"][f"p{p}_k1.jsonl"]["sha256"]
            binding = training_binding(path, model, task, p, 1, 2, 1e-5, expected)
            cells[p] = dict(summary, **binding, problems=p, updates=p // 4, archive=path.name, archive_sha256=sha256_file(path))
        delta = paired(labels[512], labels[128])
        tests_for_setting = {"512_minus_128": delta}
        if task == "math":
            math_gains.append(at_least(delta, 3))
        extra = {}
        if model == "llama_instruct":
            tests_for_setting["128_minus_512"] = paired(labels[128], labels[512])
            point = tests_for_setting["128_minus_512"]["delta_pp"]
            tests["P1-a"] = point >= -2.5
            thresholds["P1-a"] = abs(point + 2.5)
        elif model == "qwen_instruct":
            tests_for_setting["512_minus_64"] = paired(labels[512], labels[64])
            tests_for_setting["0_minus_512"] = paired(labels[0], labels[512])
            tests["P1-b"] = tests_for_setting["512_minus_64"]["delta_pp"] <= 2.5
            tests["P1-c"] = tests_for_setting["0_minus_512"]["delta_pp"] >= 3
            thresholds["P1-b"] = abs(tests_for_setting["512_minus_64"]["delta_pp"] - 2.5)
            thresholds["P1-c"] = abs(tests_for_setting["0_minus_512"]["delta_pp"] - 3)
            b0_path = reports / "amendment11_b0_results_v1/math_L_evidence.zip"
            b0_ids, b0_values = greedy(b0_path)
            if b0_ids != order:
                raise ValueError("Qwen B0 and P1 evaluation file order differs")
            extra["same_platform_512_check"] = {"packet": b0_path.name, "archive_sha256": sha256_file(b0_path),
                "512_minus_64": paired(b0_values, labels[64]), "0_minus_512": paired(labels[0], b0_values),
                "new_minus_old_512": paired(b0_values, labels[512])}
        else:
            tests["P1-d"] = at_least(delta, 3)
            thresholds["P1-d"] = abs(delta["delta_pp"] - 3)
        results[f"{model}_{task}"] = {"curve": cells, "paired_contrasts": tests_for_setting, **extra}
    return {"group": "P1", "seed": 17, "settings": results, "predictions": tests,
            "distance_to_registered_point_threshold_pp": thresholds,
            "within_1pp_requiring_same_platform_512_check": sorted(k for k, distance in thresholds.items() if distance < 1),
            "platforms": {"0_through_256": "A800", "512_and_4096": "original main grid"},
            "both_math_512_minus_128_at_least_3_and_excludes_zero": all(math_gains),
            "scope": "Under the fixed two-epoch recipe, problem count and optimizer updates vary together."}


def select_rate(table, ids):
    if not ids:
        raise ValueError("Empty learning-rate selection fold")
    return min(table, key=lambda lr: (-sum(table[lr][k] for k in ids), lr))


def crossfit(table, order):
    if (len(set(order)) != len(order) or set(table) != set(RATES)
            or any(v.keys() != set(order) for v in table.values())):
        raise ValueError("Learning-rate table and frozen question file differ")
    odd, even = order[::2], order[1::2]
    odd_rate, even_rate = select_rate(table, odd), select_rate(table, even)
    labels = {key: table[odd_rate if pos % 2 else even_rate][key] for pos, key in enumerate(order)}
    return labels, {"odd_questions": len(odd), "even_questions": len(even),
                    "selected_on_odd_applied_to_even": odd_rate, "selected_on_even_applied_to_odd": even_rate}


def contrasts(table):
    return {f"{a}_minus_{b}": paired(table[a], table[b]) for a, b in PAIRS}


def h2(reports):
    table, previous, packets = {}, {}, {}
    order = None
    for arm, shape in ARMS.items():
        original = reports / f"tier1_llama_instruct_gsm8k_s17_v1/{arm}_evidence.zip"
        old_order, previous[arm] = greedy(original)
        if (order is not None and order != old_order) or len(old_order) != 1319:
            raise ValueError("Old-platform GSM8K test file order differs")
        order = old_order
        table[arm], packets[arm] = {}, {}
        for lr in RATES:
            group = "h1" if lr != 1e-5 and arm in ("P", "R") else "h2"
            suffix = "" if lr == 1e-5 else "_lr" + format(lr, ".0e").replace("-", "m")
            path = archive(reports, group, "llama_instruct", "gsm8k", shape + suffix, 17)
            ids, values = greedy(path)
            sizes = (4096 if arm == "P" else 512, 8 if arm == "K8" else 1, 16 if arm == "R" else 2)
            binding = training_binding(path, "llama_instruct", "gsm8k", *sizes, lr, DATA_SHA["gsm8k"][arm])
            if ids != order:
                raise ValueError("H2 odd and even halves require identical test file order")
            table[arm][lr] = values
            packets[arm][lr] = {**binding, "file": path.name, "sha256": sha256_file(path), "correct": sum(values.values()),
                                "accuracy_pct": pct(values)}
    same_rate = {lr: contrasts({arm: cells[lr] for arm, cells in table.items()}) for lr in RATES}
    fitted, selections, bounds = {}, {}, {}
    for arm, cells in table.items():
        fitted[arm], selections[arm] = crossfit(cells, order)
        best = select_rate(cells, order)
        bounds[arm] = {"selected_on_all": best, "accuracy_pct": pct(cells[best])}
    fit_contrasts = contrasts(fitted)
    platform = {arm: paired(table[arm][1e-5], labels) for arm, labels in previous.items()}
    predictions = {"H2-a": all(abs(x["delta_pp"]) <= 2 for x in platform.values()),
                   "H2-b": same_rate[3e-6]["L_minus_R"]["delta_pp"] <= 0,
                   "H2-c": at_least(same_rate[3e-5]["L_minus_R"], 3),
                   "H2-d": at_least(fit_contrasts["P_minus_R"], 3),
                   "H2-e": at_least(fit_contrasts["P_minus_K8"], 3)}
    out = {"group": "H2", "seed": 17, "endpoints": packets, "same_rate_contrasts": same_rate,
           "new_minus_old_at_1e-5": platform, "crossfit_selections": selections,
           "crossfit_accuracy_pct": {arm: pct(v) for arm, v in fitted.items()}, "crossfit_contrasts": fit_contrasts,
           "full_test_selected_upper_bounds": bounds,
           "full_test_selected_contrasts_descriptive": contrasts({arm: table[arm][b["selected_on_all"]] for arm, b in bounds.items()}),
           "predictions": predictions}
    if not predictions["H2-a"]:
        from operations.p012.a11_e1_analysis import setting as e1_setting

        epochs = {2: table["L"][1e-5], 16: table["R"][1e-5]}
        for e in (1, 4, 8):
            ids, epochs[e] = greedy(archive(reports, "e1", "llama_instruct", "gsm8k", f"p512_k1_e{e}", 17))
            if ids != order:
                raise ValueError("E1 and H2 use different test questions")
        counts = {e: sum(values.values()) for e, values in epochs.items()}
        best = [e for e, c in sorted(counts.items()) if c == max(counts.values())]
        out["new_platform_E1_a"] = {"correct_at_epoch": counts, "questions": len(order), "best_epochs": best,
                                    "passed": bool({2, 4}.intersection(best)) and counts[8] < counts[2] and counts[16] < counts[2]}
        h2_folder = reports / "amendment11_h2_s17_v1"
        anchors = {arm: h2_folder / packets[arm][1e-5]["file"] for arm in ("L", "P", "R")}
        replay = e1_setting(reports, "llama_instruct", "gsm8k", main_packets=anchors)
        if replay["best_epochs"] != best or replay["E1-a"] != out["new_platform_E1_a"]["passed"]:
            raise ValueError("E1 and H2 give different decisions on the A800 epoch series")
        out["new_platform_E1_comparisons"] = {
            "anchor_archive_sha256": {arm: packets[arm][1e-5]["sha256"] for arm in anchors},
            "fixed_512_epochs_accuracy_pct": replay["fixed_512_epochs"],
            "epoch_minus_two": {e: paired(epochs[e], epochs[2]) for e in (1, 4, 8, 16)},
            "p2048_k1_e4_minus_L": replay["additional_paired_contrasts"]["p2048_k1_e4_minus_L"],
            "R_prime_minus_H2_R": replay["R_prime_minus_R"],
            "equal_budget_accuracy_pct": replay["equal_budget_accuracy_pct"],
            "consecutive_equal_budget_changes": replay["consecutive_equal_budget_changes"],
            "E1-a": replay["E1-a"], "E1-b": replay["E1-b"], "E1-c": replay["E1-c"],
        }
    return out


def sampled(path, spec, ids):
    with ZipFile(path) as z:
        if json.loads(z.read("evaluation/SOURCE_CHECKPOINT.json")) != spec:
            raise ValueError("V1 sampled packet belongs to a different checkpoint")
        scoring = json.loads(z.read("scores/MANIFEST.json"))
        result = json.loads(z.read("RESULTS.json"))
        generation = json.loads(read_member(z, "evaluation/generation/MANIFEST.json", scoring["generation_manifest_sha256"]))
        cfg, greedy_cfg = generation["config"], spec["greedy_config"]
        variable = {"temperature", "n", "chat_template_file"}
        if ((cfg["temperature"], cfg["n"], cfg["top_p"]) != (0.7, spec["draws"], 1.0)
                or {k: v for k, v in cfg.items() if k not in variable} != {k: v for k, v in greedy_cfg.items() if k not in variable}
                or generation["chat_template_sha256"] != spec["template_sha256"]
                or generation["checkpoint_verification"]["checkpoint_manifest_sha256"] != spec["checkpoint_manifest_sha256"]):
            raise ValueError("V1 configuration or generation checkpoint differs")
        inputs = read_member(z, "evaluation/inputs.jsonl", scoring["input_sha256"])
        if (spec["members_sha256"]["evaluation/inputs.jsonl"] != scoring["input_sha256"]
                or [json.loads(row)["id"] for row in inputs.splitlines()] != ids):
            raise ValueError("V1 sampled and greedy input bytes or order differ")
        labels = read_member(z, "scores/labels.jsonl", scoring["labels_sha256"])
        n, draws = len(ids), spec["draws"]
        per_question = question_scores(ids, map(json.loads, labels.splitlines()), draws)
        if per_question != json.loads(z.read("scores/QUESTIONS.json")):
            raise ValueError("V1 per-question scores differ from the individual labels")
        seen = set()
        raw_sha = sha256()
        with z.open("evaluation/generation/raw.jsonl") as raw:
            for line in raw:
                raw_sha.update(line)
                row = json.loads(line)
                pos, draw = row["question_position"], row["draw"]
                if (type(pos) is not int or type(draw) is not int or not 0 <= pos < n or not 0 <= draw < draws
                        or (pos, draw) in seen or row["id"] != ids[pos] or row["finish_reason"] not in ("stop", "length")
                        or row["sampling_seed"] != sample_seed(pos, draws, draw)):
                    raise ValueError("V1 raw draw, question position, or seed differs")
                seen.add((pos, draw))
        values = {row["id"]: row["p"] for row in per_question}
        if (raw_sha.hexdigest() != scoring["raw_sha256"] or len(seen) != n * draws
                or result["primary_accuracy"] != sum(values.values()) / n or result["responses"] != n * draws):
            raise ValueError("V1 score or sample count differs")
        return values


def fractional_contrast(high, low):
    if not high or high.keys() != low.keys():
        raise ValueError("Unpaired sampled questions")
    return bootstrap_delta([high[k] - low[k] for k in sorted(high)])


def v1(reports):
    specs = json.loads((reports / "amendment11_addendum4_review_v1/V1_CHECKPOINTS.json").read_bytes())
    fresh = reports / "amendment11_v1_s17_v1"
    metrics, labels = {}, {"sampled": {}, "greedy": {}}
    for endpoint, spec in specs.items():
        original = reports / spec["archive"]
        if sha256_file(original) != spec["archive_sha256"]:
            raise ValueError("V1 greedy archive differs from its frozen reference")
        ids, original_values = greedy(original)
        matches = list(fresh.glob(f"a11_v1_{endpoint}_sampled_v[12].zip"))
        if len(matches) != 1:
            raise ValueError(f"Expected one accepted V1 release for {endpoint}")
        path, = matches
        sampled_values = sampled(path, spec, ids)
        labels["greedy"][endpoint] = original_values
        labels["sampled"][endpoint] = sampled_values
        metrics[endpoint] = {"questions": len(ids), "draws": spec["draws"], "sampled_pct": pct(sampled_values),
                             "greedy_pct": pct(original_values), "sampled_minus_greedy": fractional_contrast(sampled_values, original_values),
                             "sampled_archive": path.name, "sampled_archive_sha256": sha256_file(path),
                             "greedy_archive_sha256": spec["archive_sha256"]}
    comparisons = {}
    for mode, by_key in labels.items():
        l_sets = [pct(v) for key, v in by_key.items() if key == "b0_l" or key.startswith("s1_")]
        if len(l_sets) != 4:
            raise ValueError("Expected four Qwen L subsets")
        seed_ladders = {}
        for seed in (17, 29):
            levels = {p: by_key[f"d_g1_{p}_s{seed}"] for p in (512, 4096, 16384)}
            seed_ladders[seed] = {f"{hi}_minus_{lo}": fractional_contrast(levels[hi], levels[lo])
                                  for hi, lo in ((4096, 512), (16384, 4096), (16384, 512))}
        b0 = fractional_contrast(by_key["b0_p"], by_key["b0_l"])
        comparisons[mode] = {"four_L_range_pp": max(l_sets) - min(l_sets), "B0_P_minus_L": b0,
                             "B0_P_minus_L_halfwidth_pp": (b0["upper95_pp"] - b0["lower95_pp"]) / 2,
                             "MATH_65536_minus_512": fractional_contrast(by_key["d_m1_65536"], by_key["d_m1_512"]),
                             "D_G1_ladders": seed_ladders,
                             "D_G1_seed29_minus_seed17": {p: fractional_contrast(by_key[f"d_g1_{p}_s29"], by_key[f"d_g1_{p}_s17"])
                                                          for p in (512, 4096, 16384)}}
    observed, baseline = comparisons["sampled"], comparisons["greedy"]
    lower = sum(m["sampled_pct"] < m["greedy_pct"] for m in metrics.values())
    return {"group": "V1", "endpoints": metrics, "comparisons": comparisons, "sampled_lower_count": lower,
            "predictions": {"V1-a": observed["four_L_range_pp"] >= 3, "V1-b": lower >= 10,
                            "V1-c": observed["B0_P_minus_L_halfwidth_pp"] <= 0.8 * baseline["B0_P_minus_L_halfwidth_pp"],
                            "V1-d": at_least(observed["MATH_65536_minus_512"], 1)}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=("p1", "h2", "v1"))
    cli.add_argument("--reports", type=Path, default=Path("reports/p012_20261111"))
    args = cli.parse_args()
    print(json.dumps({"p1": p1, "h2": h2, "v1": v1}[args.group](args.reports), indent=2))
