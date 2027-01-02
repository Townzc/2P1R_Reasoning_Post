"""Offline, one-draw descriptive contrast. No previous run labels enter the panel."""

from __future__ import annotations

import json
import math
import re

from . import core as c
from . import gate as g
from . import quality, worker


def hash_value(s):
    return isinstance(s, str) and bool(re.fullmatch("[0-9a-f]{64}", s))


def score(raw, prompts, data):
    from operations.p012 import a11_addendum18_plan as p

    c.need(len(raw) == len(prompts) == c.N, "Wrong evaluation sample")
    panel = []
    for i, row in enumerate(raw):
        c.check_output(row, i, prompts[i])
        label = data.score(i, row["tokens"])
        c.need(type(label["correct"]) is bool and label["needs_judge"] is False, "Judge requested")
        panel.append(
            {
                "position": i + 1,
                "seed": i + c.SEED,
                "prompt_sha256": row["prompt_sha256"],
                "correct": label["correct"],
                "boxed": label["answer"] is not None,
                "normal": row["finish"] == "stop",
                "output_tokens": len(row["tokens"]),
                "prompt_tokens": len(prompts[i]),
                "response_sha256": c.sha(c.enc(row)),
                "label_sha256": p.fingerprint(label),
            }
        )
    return panel


def summary(panel):
    c.need(len(panel) == c.N, "Panel incomplete")
    for i, row in enumerate(panel):
        c.need(
            row["position"] == i + 1
            and row["seed"] == i + c.SEED
            and all(type(row[k]) is bool for k in ("correct", "normal", "boxed"))
            and all(hash_value(row[k]) for k in ("response_sha256", "label_sha256", "prompt_sha256"))
            and 0 < row["prompt_tokens"] <= 223
            and 0 < row["output_tokens"] <= c.MAX_OUT
            and (row["normal"] or row["output_tokens"] == c.MAX_OUT),
            "Corrupt public row",
        )
    c.need(sum(r["prompt_tokens"] for r in panel) == 126917, "Panel prompt mismatch")
    hits = sum(v["correct"] for v in panel)
    return {
        "questions": c.N,
        "correct": hits,
        "accuracy": hits / c.N,
        "normal": sum(r["normal"] for r in panel),
        "boxed": sum(r["boxed"] for r in panel),
        "generated_tokens": sum(r["output_tokens"] for r in panel),
    }


def loss_by_pass(train, arm):
    c.need(len(train) == c.STEPS[arm], "Training length")
    result = []
    for i in range(0, len(train), 64):
        rows = train[i : i + 64]
        n = sum(j["targets"] for j in rows)
        c.need(
            n == 80401
            and [j["step"] for j in rows] == list(range(i + 1, i + 65))
            and all(j["targets"] > 0 and math.isfinite(j["loss"]) and j["loss"] >= 0 for j in rows),
            "Incomplete pass",
        )
        loss = math.fsum(j["targets"] * j["loss"] for j in rows) / n
        result.append({"epoch": i // 64 + 1, "supervised": n, "nll": loss})
    return result


def predictions():
    return {
        "LP-a": {"confidence_pct": 92, "criterion": "R pass 16 training NLL >= half its pass 2 NLL"},
        "LP-b": {
            "confidence_pct": 85,
            "criterion": "Absolute L minus R strictly below three percentage points",
        },
        "LP-c": {"confidence_pct": 85, "criterion": "L 87 to 94 percent and R 86 to 93 percent, inclusive"},
        "LP-d": {"confidence_pct": 65, "criterion": "More correct answers on L than R"},
    }


def decisions(scores, r):
    left, right = scores["L"]["correct"], scores["R"]["correct"]
    c.need(len(r) == 16 and 0 <= left <= c.N and 0 <= right <= c.N, "Incomplete local predictions")
    return {
        "LP-a": 2 * r[15]["nll"] >= r[1]["nll"],
        "LP-b": abs(left - right) * 100 < 3 * c.N,
        "LP-c": 87 * c.N <= left * 100 <= 94 * c.N and 86 * c.N <= right * 100 <= 93 * c.N,
        "LP-d": left > right,
    }


def describe(panels, traces):
    from operations.p012.a11_addendum18_analysis import interval

    c.need(set(panels) == set(traces) == set(c.ORDER), "Pair only")
    scores = {arm: summary(panels[arm]) for arm in c.ORDER}
    diffs = []
    for l, r in zip(panels["L"], panels["R"], strict=True):
        c.need(
            l["prompt_sha256"] == r["prompt_sha256"] and l["prompt_tokens"] == r["prompt_tokens"],
            "Panel mismatch",
        )
        diffs.append(int(l["correct"]) - int(r["correct"]))
    losses = {a: loss_by_pass(traces[a], a) for a in c.ORDER}
    ci = interval(diffs, 1)
    c.need(sum(diffs) == scores["L"]["correct"] - scores["R"]["correct"], "Sign convention")
    return {
        "family": c.FAMILY,
        "draw": 20261204,
        "model": c.MODEL,
        "implementation": "A800 HF LoRA + vLLM",
        "seed": c.SEED,
        "review": "pending",
        "descriptive_only": True,
        "pooled": False,
        "scores": scores,
        "paired_L_minus_R": {
            "l_only": diffs.count(1),
            "r_only": diffs.count(-1),
            "tied": diffs.count(0),
            "delta_pp": ci["delta_pp"],
            "lower95_pp": ci["lower95_pp"],
            "upper95_pp": ci["upper95_pp"],
            "replicates": 10000,
            "seed": 20261217,
            "draws_sha256": ci["draws_sha256"],
        },
        "training": losses,
        "rates_carried_over_from_first_tinker_draw": c.RATES,
        "selected_locally": False,
        "predictions": decisions(scores, losses["R"]),
    }


def validate_reports(work, arm, x):
    fit = c.read(work / "train.json")
    quality.validate(work, fit, arm)
    ev = c.read(work / "eval.json")
    c.need(
        fit["arm"] == ev["arm"] == arm
        and fit["phase"] == "train"
        and ev["phase"] == "eval"
        and fit["environment"] == g.ENV["train"]
        and ev["environment"] == g.ENV["eval"]
        and fit["counts"] == c.ADAPTER
        and fit["fused_delta"] is True
        and ev["questions"] == c.N,
        "Phase identity",
    )
    c.need(
        c.digest(work / "train.jsonl") == fit["trace_sha256"]
        and c.digest(work / "answers.jsonl") == ev["answers_sha256"],
        "Raw replay digest",
    )
    c.need(
        [row["step"] for row in fit["states"]] == list(range(64, c.STEPS[arm] + 1, 64))
        and all(s["bytes"] > 0 and hash_value(s["sha256"]) for s in fit["states"]),
        "Invalid local state manifest",
    )
    expected = set(c.read(g.PACKET / "BASE.json")) | {"local-output-head.safetensors"}
    c.need(
        set(fit["merged"]) == expected and all(hash_value(h) for h in fit["merged"].values()),
        "Invalid merge manifest",
    )
    trace = list(map(json.loads, (work / "train.jsonl").read_bytes().splitlines()))
    raw = list(map(json.loads, (work / "answers.jsonl").read_bytes().splitlines()))
    c.check_training(trace, x, arm)
    return (
        trace,
        raw,
        {
            "environment": g.ENV,
            "train_sha256": fit["trace_sha256"],
            "answers_sha256": ev["answers_sha256"],
            "merge_sha256": fit["merge_sha256"],
            "merged_sha256": fit["merged"],
            "counts": c.ADAPTER,
            "checkpoints": [{k: s[k] for k in ("step", "sha256", "bytes")} for s in fit["states"]],
        },
    )


def replay(root, expected, x, data):
    c.verify_input(x, c.BOUND)
    proof = c.read(root / "START.json")
    g.verify_start(proof)
    c.need(proof["ticket"] == expected and not (root / "FAILED.json").exists(), "Unreleased or failed pair")
    done = c.read(root / "DONE.json")
    totals = worker.accounting(proof, worker.timings(root), True)
    c.need(totals == done["accounting"], "Incorrect accounting")
    panels, traces, files = {}, {}, {}
    verified = {arm: validate_reports(root / arm, arm, x) for arm in c.ORDER}
    for arm in c.ORDER:
        trace, raw, bindings = verified[arm]
        files[arm + "/MERGE.json"] = (root / arm / "MERGE.json").read_bytes()
        panel = score(raw, x["prompts"], data)
        traces[arm], panels[arm] = trace, panel
        files[arm + "/TRAIN.jsonl"] = b"".join(map(c.enc, trace))
        files[arm + "/GREEDY.jsonl"] = b"".join(map(c.enc, panel))
        files[arm + "/BINDINGS.json"] = c.enc(bindings)
    files["ANALYSIS.json"] = c.enc(describe(panels, traces))
    ticket = proof["ticket"]
    files["EXECUTION.json"] = c.enc(
        {
            "release": ticket["target"],
            "family": c.FAMILY,
            "approval": {k: ticket["approval"][k] for k in ("revision", "path", "sha256")},
            "inputs": c.BOUND,
            "prior": proof["prior"],
            "admission": proof["decision"],
            "accounting": totals,
            "uptime": done["uptime"],
            "review": "pending",
        }
    )
    return files


def readme(result, cost):
    d = result["paired_L_minus_R"]
    rows = "\n".join(
        f"| {a} | {c.STEPS[a]} | {s['correct']} / {c.N} | {100 * s['accuracy']:.2f}% | {s['normal']} |"
        for a in c.ORDER
        for s in [result["scores"][a]]
    )
    lp = ", ".join(k + " " + ("met" if v else "missed") for k, v in result["predictions"].items())
    return f"""# Qwen3.5-4B on GSM8K · Independent A800 pair

**Results pending independent review.** The comparison uses one training draw (20261204), one seed (17) and one local implementation. It cannot separate the change of backend from the change of draw relative to the earlier Tinker experiments. Addendum 18 remains unexecuted.

The learning rates carry over from the first Tinker draw (R 4.905e-6 and L 1.635e-4). There was no local learning-rate selection. The [R export checks](R/MERGE.json) and [L export checks](L/MERGE.json) cover the retained update for all three layer groups and overall, and compare the two training losses before test generation.

The four descriptive predictions gave the following outcomes. {lp}.

| Arm | Updates | Correct | Accuracy | Stopped on 248046 |
|---|---:|---:|---:|---:|
{rows}

L minus R was {d["delta_pp"]:+.2f} percentage points (paired 95% interval [{d["lower95_pp"]:+.2f}, {d["upper95_pp"]:+.2f}]). Only L was correct on {d["l_only"]} questions and only R on {d["r_only"]}. The interval resamples questions, conditional on these two fitted models. No Tinker result enters this estimate.

[Registration](../{g.PACKET.name}/README.md) · [Analysis and losses](ANALYSIS.json) · [Admission, GPU process and instance time](EXECUTION.json) · [R scores](R/GREEDY.jsonl) · [L scores](L/GREEDY.jsonl)

Both phases of each arm used {cost["local_hours"]:.4f} GPU hours in total. Cumulative usage reached {cost["cumulative_hours"]:.4f} GPU hours. This pair incurred USD 0 in Tinker charges.
""".encode()


def public_replay(root):
    def rows(f):
        return [json.loads(r) for r in f.read_bytes().splitlines()]

    for arm in c.ORDER:
        quality.validate(root / arm, c.read(root / arm / "BINDINGS.json"), arm)
    result = describe(
        {a: rows(root / a / "GREEDY.jsonl") for a in c.ORDER},
        {a: rows(root / a / "TRAIN.jsonl") for a in c.ORDER},
    )
    c.need(c.enc(result) == (root / "ANALYSIS.json").read_bytes(), "Public panel drift")
    return result


if __name__ == "__main__":
    print(c.enc(public_replay(g.RESULTS)["paired_L_minus_R"]).decode(), end="")
