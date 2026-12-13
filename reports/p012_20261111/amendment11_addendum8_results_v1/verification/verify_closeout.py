"""Verify the Addendum 8 release ledger locally from public files, with the standard library.

From the repository root run this script after checkout of the completed release.
Use --git for full evidence-commit and removal-receipt checks in a clone with history.
"""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import subprocess
import sys

import recount
import figures

ROOT = Path("reports/p012_20261111/amendment11_addendum8_results_v1")
PROTOCOL = "9a5e80486c38bc9c796adfd2612bea408f902f61"


def load(path):
    return json.loads(path.read_bytes())


def require(value, note):
    if not value:
        raise ValueError(note)


def digest(data):
    return sha256(data).hexdigest()


def stored_at(commit, path):
    return subprocess.check_output(["git", "cat-file", "blob", commit + ":" + str(path)])


def check_block(b, proof, with_git):
    root = ROOT / "logiqa" if b.startswith("l2_") or b == "e2_logiqa" else ROOT
    index = root / (b.upper() + "_INDEX.json")
    folder = root / b
    path = folder / "ANALYSIS.json"
    rec = load(folder / "RECONCILIATION.json")
    require(proof["analysis_sha256"] == digest(path.read_bytes()) == rec["analysis_sha256"], b + " analysis")
    require(proof["index_sha256"] == digest(index.read_bytes()) == rec["input_index_sha256"], b + " index")
    require(set(load(index)["endpoints"]) == set(rec["released"]), b + " releases")
    if with_git:
        for item in [index, path, folder / "RECONCILIATION.json", folder / "README.md"]:
            require(stored_at(proof["publication"], item) == item.read_bytes(), b + " report commit")
    result = load(path)
    require(result["block"] == b and result["protocol"] == PROTOCOL, b + " protocol")
    return result


def check_evidence(key, ledger, row, host, with_git):
    r = ROOT / "logiqa" if ledger["packet"] == "b" else ROOT
    folder = r / "cells" / key
    rec = load(folder / "VERIFIED.json")
    require(row["block"] == ledger["block"] and rec["physical_index"] == ledger["device"], key + " assignment")
    require(row["science_commit"] == ledger["science_commit"] == rec["science_commit"], key + " commit")
    require(rec["assigned_utc"] == ledger["assigned_utc"] and rec["tail_assignment"] == ledger["from_tail"],
            key + " assignment record")
    require(rec["launch"]["verdict"] == ledger["review_at_launch"], key + " review")
    require(datetime.fromisoformat(rec["assigned_utc"]) < datetime.fromisoformat("2026-12-14T15:00:00+00:00"),
            "late assignment")
    require(rec["attempt"] in (1, 2), "attempt number")
    records = {**row["evidence"], "receipt": row["receipt"]}
    require(host["published"] == {k: w["sha256"] for k, w in records.items()}, key + " host digests")
    require(host["release_commit"] == ledger["evidence"] and host["weight_shards_remaining"] == 0,
            key + " host inventory")
    tr = rec["phase_records"].get("train")
    if with_git:
        initial = stored_at(ledger["evidence"], r / "INDEX.json")
        old = json.loads(initial)["endpoints"][key]
        require(old["evidence"] == row["evidence"] and old["receipt"] == row["receipt"], key + " index entry")
        for ref in records.values():
            require(digest(stored_at(ledger["evidence"], r / ref["archive"])) == ref["sha256"], key + " Git blob")
        if key == "l2_llama3_logiqa_p_lr1em05_s17":
            g = r / "l2_1/GATE.json"
            require(stored_at(ledger["evidence"], g) == g.read_bytes(), "P decision publication")
    if tr is None:
        require(ledger["retirement"] is None and ledger["weight_bytes"] == 0 and ledger["train_updates"] == 0,
                "untuned retirement")
        return None
    retirement = folder / "RETIREMENT.json"
    retired = load(retirement)
    require(ledger["retirement"] and ledger["retired_utc"] == retired["completed_utc"], key + " retirement")
    require(ledger["weight_bytes"] == retired["weight_bytes"] == sum(x["bytes"] for x in retired["weights"]),
            key + " bytes")
    require(retired["release_commit"] == ledger["evidence"], key + " retirement ordering")
    require(tr["training_steps"] == ledger["train_updates"] == host["training_steps"], key + " dose")
    require(host["retirement_sha256"] == digest(retirement.read_bytes()), key + " retirement digest")
    if with_git:
        require(stored_at(ledger["retirement"], retirement) == retirement.read_bytes(), key + " retirement blob")
        require(digest(initial) == retired["index_sha256"], key + " retirement index")
        subprocess.run(["git", "merge-base", "--is-ancestor", ledger["evidence"], ledger["retirement"]], check=True)
    return tr


def check_admissions(ledger, index, counts, with_git, complete=True):
    """Recompute conditional admissions from evidence available before each assignment."""
    def earlier(source, later):
        require(ledger[source]["published_and_reconciled_utc"] <= ledger[later]["assigned_utc"],
                "predecessor missing at launch of " + later)

    logi = ROOT / "logiqa"
    gate = load(logi / "l2_1/GATE.json")["gate"]
    first = "l2_llama3_logiqa_l_lr1em05_s17"
    screen = "l2_llama3_logiqa_p_lr1em05_s17"
    earlier(first, screen)
    data, repeat = defaultdict(dict), {}
    for k, row in ledger.items():
        if row["block"] == "e2_logiqa":
            earlier(screen, k)
        if not row["block"].startswith("l2_"):
            continue
        if row["block"] != "l2_1":
            require(gate["continue"], "L2 gate")
            earlier(screen, k)
        m = load(logi / index[k]["evidence"]["metrics"]["archive"])
        arm, rate, seed = m["arm"], m["learning_rate"], m["training_seed"]
        require(arm in ("L", "P", "R") and rate in (3e-6, 1e-5, 3e-5), "L2 setting")
        if seed == 17:
            require(rate not in data[arm], "duplicate L2 rate")
            data[arm][rate] = k
        else:
            require(seed == 29 and arm not in repeat and row["block"] == "l2_4", "L2 repeat")
            repeat[arm] = (rate, k)
    selected = {}
    for arm, (rate, k) in repeat.items():
        require(len(data[arm]) == 3, "incomplete seed-17 comparison")
        for old in data[arm].values():
            earlier(old, k)
        best = min(data[arm], key=lambda r: (-counts[data[arm][r]]["greedy"]["strict_correct"], r))
        require(best == rate, "L2-4 selection")
        selected[arm] = best
    if complete and gate["continue"]:
        require(set(repeat) == {"L", "P", "R"}, "L2 repeat inventory")

    trial_path = ROOT / "s5/TIME_TRIAL.json"
    trial_key = "s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_lr3em06_s17"
    trial = load(trial_path)
    require(trial["evidence"] == index[trial_key]["evidence"] and trial["science_commit"] ==
            ledger[trial_key]["science_commit"], "pilot evidence")
    if with_git:
        require(stored_at(ledger[trial_key]["evidence"], trial_path) == trial_path.read_bytes(),
                "pilot and decision committed together")
    tt = trial["time_trial"]
    total = sum(tt[k + "_seconds"] for k in ("training", "greedy", "sampled"))
    slow = total > 3000
    require(tt["total_seconds"] == total and tt["limit_seconds"] == 3000 and tt["two_rates_only"] == slow
            and trial["boundary_eligible"] == (not slow), "3B timing rule")
    for k in ledger:
        if k.startswith("s5_qwen_3b_") and k != trial_key and "_p512_k1_e2_lr" not in k:
            earlier(trial_key, k)

    small, large = "qwen_05b_instruct", "qwen_3b_instruct"
    models = (small,) if slow else (small, large)
    if complete:
        expected = {f"BOUNDARY_{m}_{a}.json" for m in models for a in ("P", "R")}
        require({p.name for p in trial_path.parent.glob("BOUNDARY_*.json")} == expected, "boundary inventory")
    decisions = {}
    for path in sorted(trial_path.parent.glob("BOUNDARY_*.json")):
        gate = load(path)
        m, arm = gate["student"], gate["arm"]
        require(m in models and arm in ("P", "R") and gate["questions"] == 1319 and gate["seed"] == 17
                and path.name == f"BOUNDARY_{m}_{arm}.json", "boundary metadata")
        shape = {"P": "p4096_k1_e2", "R": "p512_k1_e16"}[arm]
        prefix = f"s5_{m}_gsm8k_{shape}"
        answers, names = {}, []
        for r, suffix in [(1e-6, "_lr1em06"), (3e-6, "_lr3em06"), (1e-5, "")]:
            k = prefix + suffix + "_s17"
            names.append(k)
            row = gate["evidence"][str(r)]
            require(row["cell"] == k and row["publication"] == ledger[k]["evidence"]
                    and row["greedy_sha256"] == index[k]["evidence"]["greedy"]["sha256"], "boundary input")
            answers[r] = counts[k]["greedy"]["correct"]
        require(gate["greedy_correct"] == {str(k): v for k, v in answers.items()}, "boundary counts")
        edge, extra, suffix = (1e-5, 3e-5, "3em05") if m == small else (1e-6, 3e-7, "3em07")
        take = all(answers[edge] > n for r, n in answers.items() if r != edge)
        require(gate["strict_edge_triggered"] == take and gate["extra_rate"] == (extra if take else None),
                "strict edge rule")
        extra_key = prefix + "_lr" + suffix + "_s17"
        if complete or extra_key in ledger:
            require((extra_key in ledger) == take, "extra cell coverage")
        if extra_key in ledger:
            for k in names:
                earlier(k, extra_key)
        if with_git:
            last = max(names, key=lambda k: ledger[k]["published_and_reconciled_utc"])
            require(stored_at(ledger[last]["retirement"], path) == path.read_bytes(), "boundary publication")
        decisions[path.stem] = take
    return {"L2_seed29_rates": selected, "S5_trial_seconds": total, "S5_boundaries_triggered": decisions}


def check_sampling(index, with_git):
    """Compare S5 to the reviewed V1 recipe and a released H5 stream, including all prompt tokens."""
    plan_path = ROOT.parent / "amendment11_addendum8_review_c_v1/SAMPLING.json"
    plan = load(plan_path)
    template = Path("experiments/p012/templates/qwen.jinja")
    template_sha = digest(template.read_bytes())
    if with_git:
        for path in (plan_path, template):
            require(stored_at(recount.COMMITS["c"], path) == path.read_bytes(), "approved C input")
    historical = ROOT.parent / "amendment11_addendum7_results_v1"
    ref = "h5_qwen_instruct_gsm8k_p512_k1_e2_lr3em06_s29"
    source = load(historical / "INDEX.json")["endpoints"][ref]["evidence"]["sampled"]
    require(source["sha256"] == "b0a38e83a0a80e028f7665920ba46a44a0d6c9fdd5881578968138a6d0722cb0",
            "H5 reference archive")
    identity = {"model", "revision", "checkpoint_manifest_sha256", "training_run_id"}

    def recipe(config):
        return {k: v for k, v in config.items() if k not in identity}

    def signature(path):
        with ZipFile(path) as z:
            manifest = json.loads(z.read("evaluation/generation/MANIFEST.json"))
            cfg = manifest["config"]
            require(cfg["chat_template_file"] == template.as_posix(), "sampled template name")
            cfg["chat_template_file"] = template.relative_to("experiments/p012").as_posix()
            require(digest(manifest["chat_template"].encode()) == manifest["chat_template_sha256"]
                    == template_sha, "sampled template")
            require(manifest["template_terminator_ids"] == {"<|im_end|>": 151645}, "template terminator")
            inputs = z.read("evaluation/inputs.jsonl")
            ids = [json.loads(b)["id"] for b in inputs.splitlines()]
            require(len(ids) == len(set(ids)) == 1319, "sampled question coverage")
            prompts, seeds = {}, {}
            for line in z.open("evaluation/generation/raw.jsonl"):
                row = json.loads(line)
                i, j = row["question_position"], row["draw"]
                require(type(i) is type(j) is int and 0 <= i < len(ids) and 0 <= j < 8, "draw coordinate")
                require(ids[i] == row["id"] and 8*i+j not in seeds, "question and draw identity")
                tokens = row["prompt_token_ids"]
                require(isinstance(tokens, list) and tokens and prompts.setdefault(i, tokens) == tokens,
                        "prompt token identity")
                seeds[8*i+j] = row["sampling_seed"]
            require(len(seeds) == 10552 == plan["question_draw_seeds"], "sampled responses per fit")
            seq = [seeds[x] for x in range(len(seeds))]
            require(seq == list(range(20261203, 20261203 + len(seeds))), "ordered draw seeds")
            seed_sha = digest(json.dumps(seq, separators=(",", ":")).encode())
            require(seed_sha == plan["ordered_seed_sha256"], "approved seed digest")
            ordered = [[q, prompts[i]] for i, q in enumerate(ids)]
            prompt_sha = digest((json.dumps(ordered, ensure_ascii=False, indent=2) + "\n").encode())
            return cfg, {"questions_and_prompt_tokens_sha256": prompt_sha, "input_sha256": digest(inputs),
                         "ordered_seeds_sha256": seed_sha, "template_sha256": template_sha}

    h5, baseline = signature(recount.checked(historical, source))
    runs = 0
    for key, row in index.items():
        if "sampled" not in row["evidence"]:
            continue
        cfg, seen = signature(recount.checked(ROOT, row["evidence"]["sampled"]))
        require(seen == baseline, "H5 inputs, prompts and draws")
        checks = plan["requests"][key]
        for ref_name in ("requested", "v1", "h5"):
            require(recipe(cfg) == recipe(h5) == recipe(checks[ref_name]), key + " decoding recipe")
        require(cfg["revision"] == checks["requested"]["revision"] and
                cfg["training_run_id"] == checks["requested"]["training_run_id"] == row["training_run_id"]
                and cfg["checkpoint_manifest_sha256"] == row["checkpoint_manifest_sha256"], "sampled identity")
        runs += 1
    return dict(baseline, sampled_fits=runs, draws_per_fit=plan["question_draw_seeds"],
                h5_reference_sha256=source["sha256"], review_sampling_sha256=digest(plan_path.read_bytes()))


def verify(with_git=False):
    close = load(ROOT / "CLOSEOUT.json")
    summary = load(ROOT / "ANALYSIS.json")
    decisions = load(ROOT / "PREDICTIONS.json")
    verification = ROOT / "verification"
    ops = load(verification / "OPERATIONS.json")
    host = load(verification / "HOST.json")
    require(close["protocol"] == PROTOCOL, "protocol")
    require(host["protected_inventory_matched"] and host["b3_b4_raw_and_labels_unchanged"], "protected inventory")
    require(host["after"]["gpu_processes"] == 0 and all(x["state"] != "active" for x in host["after"]["attempts"]),
            "outstanding native work")
    require(len(host["after"]["b3"]) == 7 and len(host["after"]["b4"]) == 13, "prior private streams")
    obtained = recount.recount(ROOT)
    require(obtained == load(verification / "RECOUNT.json"), "independent recount")
    require(obtained["responses"] == close["fresh_responses"], "responses")
    require(obtained["evaluations"] == close["greedy"] + close["sampled"], "evaluations")
    require(obtained["cells"] == close["new_endpoints"] == len(close["cells"]), "endpoints")
    by_card, references, index = defaultdict(list), {}, {}
    for folder in [ROOT, ROOT / "logiqa"]:
        if (folder / "INDEX.json").exists():
            entries = load(folder / "INDEX.json")
            require(entries["protocol"] == PROTOCOL and not (entries["endpoints"].keys() & index.keys()),
                    "duplicate endpoint")
            index.update(entries["endpoints"])
    require(set(index) == set(close["cells"]) == set(obtained["recount"]), "enumeration")
    for name, entry in close["cells"].items():
        p = entry["packet"]
        require(entry["science_commit"] == close["review"][p]["target_commit"] == ops["review"][p]["target_commit"],
                name + " approved target")
        receipt = host["verification"][p]["cells"][name]
        tr = check_evidence(name, entry, index[name], receipt, with_git)
        if tr:
            references[tr["name"]] = tr
        by_card[entry["device"]].append((entry["assigned_utc"], entry["published_and_reconciled_utc"], name))
    for gpu, spans in by_card.items():
        spans.sort()
        require(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), "overlapping GPU assignments")
        require([x[2] for x in spans] == close["ordered_runs_per_device"][str(gpu)], "device queue")
    require(Counter(x["block"] for x in close["cells"].values()) == close["by_block"], "block inventory")
    require(len(references) == close["newly_trained"] == close["retired_runs"], "training inventory")
    require(set(references) == set(host["after"]["retirements"]), "retirement inventory")
    require(sum(t["training_steps"] for t in references.values()) == close["training_updates"], "training updates")
    require(sum(x["weight_bytes"] for x in close["cells"].values()) == close["retired_bytes"], "retired bytes")
    for name, t in references.items():
        for key, other in references.items():
            same = all(other[field] == t[field] for field in ["model", "seed", "data_sha256"])
            if same and other["completed_utc"] < t["started_utc"]:
                require(t["smoke"]["reference_losses"][key] == other["first_loss"], name + " first loss")
    reports = {b: check_block(b, proof, with_git) for b, proof in close["blocks"].items()}
    for k, v in summary.items():
        require(reports[v["block"]] == v, k + " summary")
    require({k: x for v in summary.values() for k, x in v.get("predictions", {}).items()} == decisions,
            "prediction ledger")
    require(len(decisions) + len(close["not_adjudicated"]) == 33, "prediction coverage")
    if "l2" in summary and "gate" in summary["l2"]:
        gate = load(ROOT / "logiqa/l2_1/GATE.json")["gate"]
        require(summary["l2"]["gate"] == gate and gate["continue"] == decisions["L2-0"], "continuation")
        if not gate["continue"]:
            require(not any(k in reports for k in ["l2_2", "l2_3", "l2_4"]), "L2 stop rule")
    if (ROOT / "e2_combined/ANALYSIS.json").is_file():
        e = load(ROOT / "e2_combined/ANALYSIS.json")
        require(e["predictions"] == {k: x for k, x in decisions.items() if k.startswith("E2-")}, "E2 predictions")
        require(e["tables"] == {**summary["e2"]["tables"], "logiqa": {"qwen_instruct": summary["e2_logiqa"]["strict"]}},
                "E2 joint table")
    charts = figures.verify(ROOT) if figures.build(ROOT) else {}
    admissions, sampling = {}, {}
    if not close["missing"]:
        sampling = check_sampling(index, with_git)
        require(sampling["sampled_fits"] == close["sampled"], "sampling coverage")
        admissions = check_admissions(close["cells"], index, obtained["recount"], with_git)
        require(summary["s5"]["time_trial"] == load(ROOT / "s5/TIME_TRIAL.json")["time_trial"],
                "published pilot matches analysis")
        require(set(charts) == {"e2_combined/EPOCHS.svg", "CONTRASTS.svg"}, "figure inventory")
    return {"sampling": sampling, "conditional_checks": admissions, "figure_sha256": charts, "endpoints": len(index), "training_runs": len(references), "verified_retirements": close["retired_runs"],
            "fresh_responses": obtained["responses"], "predictions": len(decisions), "git_history_checked": with_git}


if __name__ == "__main__":
    print(json.dumps(verify("--git" in sys.argv[1:]), indent=2, sort_keys=True))
