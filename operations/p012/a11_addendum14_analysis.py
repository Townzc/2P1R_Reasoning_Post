"""Addendum 14 N and B predictions. Compute from released evidence, leave C1 unchanged."""

from __future__ import annotations

import bisect
import json
import math
from collections import defaultdict
from decimal import Decimal as D
from statistics import mean
from zipfile import ZipFile

from operations.p012 import a11_addendum14 as b
from operations.p012.a11_addendum14 import (
    DRAWS,
    EPOCHS,
    LI,
    QI,
    c,
    encode,
    orig,
    require,
    sha,
    tr,
)


def predictions():
    items = [
        (
            "N-a",
            80,
            "At least four of five remaining MATH groups have an absolute R(3e-7) versus L(3e-6) gap below 2 pp.",
        ),
        (
            "N-b",
            75,
            "The ten log G predictions have MAE below 1.5 pp and below the mean step-128 predictor's MAE.",
        ),
        ("N-c", 65, "In each of five groups P minus R is at least 5 pp at 1e-6."),
        ("N-d", 70, "Both students have a pooled selected P minus R below 3 pp on MATH."),
        ("N-e", 60, "Both pooled selected L minus R contrasts on MATH are equivalent."),
        ("N-f", 90, "In each of the last two Llama groups R minus L is at least 5 pp at 3e-7."),
        (
            "N-g",
            85,
            "For each of five groups the best test score among L and R including all snapshots and extensions has M1 training loss at least 0.1.",
        ),
        (
            "N-h",
            75,
            "At 3e-7 after 1,024 updates pooled P minus R and K8 minus R are equivalent for both students on MATH.",
        ),
        ("B-a", 65, "At least four of six GSM8K R winners use 3e-7."),
        (
            "B-b",
            75,
            "At least five of six GSM8K groups have an absolute R(3e-7) versus L(3e-6) gap below 2.5 pp.",
        ),
        ("B-c", 75, "P minus R remains clearly positive for both students after selection."),
        ("B-d", 80, "Neither selected L minus R is clear."),
        ("B-e", 60, "Qwen selected L minus R* lies within ±1.5 pp."),
        ("B-f", 70, "K8 minus R at 3e-7 is equivalent for both students on GSM8K."),
    ]
    return {key: dict(confidence_pct=probability, prediction=text) for key, probability, text in items}


def coordinates(row):
    return tuple(row[k] for k in ("draw", "arm", "lr", "epoch"))


def original(task, model):
    rows = {}
    refs = {}
    for p in sorted((b.C1 / "rows").glob(f"a11_c1_det_{model}_{task}_*/*/row.json")):
        raw = b.ev.blob(p)
        row = json.loads(raw)
        d, k, lr, e = key = coordinates(row)
        run = tr.run_id(model, task, d, k, lr, row["attempt"])
        name = run + (f"_step{64 * e}" if k == "R" and e < 16 else "")
        if (
            not (b.C1 / "bindings" / (name + ".json")).exists()
            and (b.C1 / "bindings" / (name + "_retry.json")).exists()
        ):
            name += "_retry"
        info = c.read(b.C1 / "bindings" / (name + ".json"))
        require(
            key not in rows
            and row["task"] == task
            and row["model"] == model
            and info["run"] == name.removesuffix("_retry")
            and info["name"] == name
            and info["code_commit"] == b.B2
            and info["row_sha256"] == sha(raw)
            and p == b.C1 / "rows" / run / str(e) / "row.json",
            "Duplicate or mismatched C1 endpoint",
        )
        rows[key] = row
        refs[key] = name
    return rows, refs


def choices(model, counts):
    expected = {
        (d, k, v, e) for d in DRAWS for k in orig.ARMS for v in b.rates(model, k) for e in EPOCHS[k]
    }
    require(set(counts) == expected, "Missing or extra GSM8K point")
    for v in counts.values():
        orig.checked_count(v)
    selected = {}
    for d in DRAWS:
        for k in orig.ARMS:
            e = EPOCHS[k][-1]
            pool = b.rates(model, k)
            lr = orig.best({x: counts[d, k, x, e] for x in pool})
            selected[d, k] = (d, k, lr, e)
        selected[d, "R@2"] = (d, "R", selected[d, "R"][2], 2)
        selected[d, "R*"] = min(
            ((d, "R", v, e) for v in b.rates(model, "R") for e in EPOCHS["R"]),
            key=lambda s: (-counts[s], s[3], s[2]),
        )
    return selected


def fixed(rows, ids, task, arms, lr):
    out = {}
    for k in arms:
        tests = {}
        for draw in DRAWS:
            left = rows[draw, k, lr, EPOCHS[k][-1]]["greedy"]
            right = rows[draw, "R", lr, 16]["greedy"]
            require(
                sorted(left) == sorted(right) == ids and len(ids) == orig.N[task],
                "Unpaired fixed-rate test",
            )
            tests[draw] = [int(left[i]) - int(right[i]) for i in ids]
        out[k + "_minus_R"] = orig.contrast(tests, 1)
    return out


def grouped(model, rows):
    selected = choices(model, {k: s["val_correct"] for k, s in rows.items()})
    ids = [f"gsm8k/test/{i:04d}" for i in range(1319)]
    for k, row in rows.items():
        d, arm, lr, e = k
        require(
            row["task"] == "gsm8k" and row["model"] == model and coordinates(row) == k,
            "Wrong GSM8K endpoint",
        )
        sample = e == EPOCHS[arm][-1] and (arm != "L" or lr != 5e-6 or selected[d, "L"] == k)
        require(sample == ("sampled" in row), "Unregistered or missing sampled panel")
        for metric, maximum in (("greedy", 1), ("sampled", 8)):
            if metric not in row and metric == "sampled":
                continue
            values = row[metric]
            require(
                sorted(values) == ids
                and all(type(x) is int and 0 <= x <= maximum for x in values.values()),
                "Unpaired or invalid label",
            )
    view = {m: orig.metric_view(rows, selected, ids, m) for m in ("greedy", "sampled")}
    grid = {
        arm: {
            d: dict(lr=key[2], epoch=key[3], val_correct=rows[key]["val_correct"])
            for (d, label), key in selected.items()
            if label == arm
        }
        for arm in (*orig.ARMS, "R*", "R@2")
    }
    paired = {}
    for d in DRAWS:
        u, v = rows[d, "R", 3e-7, 16], rows[d, "L", 3e-6, 2]
        delta = sum(u["greedy"].values()) - sum(v["greedy"].values())
        paired[d] = dict(delta_pp=100 * delta / 1319, within=200 * abs(delta) < 5 * 1319)
    return dict(
        selection=grid,
        paired=paired,
        **view,
        fixed_3e_minus7=fixed(rows, ids, "gsm8k", ("K8",), 3e-7),
        original_grid={
            str(lr): fixed(rows, ids, "gsm8k", ("P", "L", "K8"), lr) for lr in tr.RATES["gsm8k"]
        },
    )


def pooled(record, pair):
    return record["greedy"]["contrasts"][pair]["pooled"]


def b_flags(blocks):
    require(set(blocks) == {LI, QI}, "Both students required")
    groups = list(blocks.values())
    return {
        "B-a": sum(row["lr"] == 3e-7 for m in groups for row in m["selection"]["R"].values()) >= 4,
        "B-b": sum(row["within"] for m in groups for row in m["paired"].values()) >= 5,
        "B-c": all(
            pooled(m, "P_minus_R")["classification"] == "clear" and pooled(m, "P_minus_R")["delta_pp"] > 0
            for m in groups
        ),
        "B-d": all(pooled(m, "L_minus_R")["classification"] != "clear" for m in groups),
        "B-e": abs(pooled(blocks[QI], "L_minus_R*")["delta_pp"]) <= 1.5,
        "B-f": all(
            m["fixed_3e_minus7"]["K8_minus_R"]["pooled"]["classification"] == "equivalent" for m in groups
        ),
    }


def gsm(new_rows):
    require(len(new_rows) == 30, "Expected 30 added endpoints")
    reference = c.read(b.REVIEW / "C1_GSM.json")
    require(b.old_rows() == reference, "C1 evidence changed")
    blocks = {}
    for model in (QI, LI):
        rows, _ = original("gsm8k", model)
        extra = [s for s in new_rows if s["model"] == model]
        require(len(extra) == 15, "Wrong new GSM8K counts")
        for row in extra:
            key = coordinates(row)
            require(key not in rows and row["lr"] == b.LR[row["arm"]], "Overlapping grid")
            rows[key] = row
        blocks[model] = grouped(model, rows)
    return dict(blocks=blocks, decisions=b_flags(blocks))


def log_g(knots, target):
    grouped_values = defaultdict(list)
    for g, y in knots:
        require(math.isfinite(g) and g > 0 and math.isfinite(y), "Bad G or score")
        grouped_values[g].append(y)
    xs = sorted(grouped_values)
    require(len(xs) >= 2 and xs[0] <= target <= xs[-1], "No extrapolation")
    j = bisect.bisect_left(xs, target)
    if xs[j] == target:
        return mean(grouped_values[target])
    x, z = xs[j - 1], xs[j]
    w = math.log(target / x) / math.log(z / x)
    return mean(grouped_values[x]) * (1 - w) + mean(grouped_values[z]) * w


def math_point(row, name):
    d, k, lr, e = coordinates(row)
    signal = c.read(b.C1 / "bindings" / (name + ".json"))
    folder = b.C1 / "evidence" / (name + ".zip")
    state_path = "training/checkpoint/trainer_state.json"
    with ZipFile(folder) as z:
        data = z.read(state_path)
    require(sha(data) == signal["members_sha256"][state_path], "Training log changed")
    state = json.loads(data)
    sched = [(s["step"], s["learning_rate"]) for s in state["log_history"] if "learning_rate" in s]
    n = tr.grid_dose(k)["expected_updates"]
    require(
        state["global_step"] == state["max_steps"] == len(sched) == n
        and all(step == i + 1 and 0 <= v <= lr for i, (step, v) in enumerate(sched)),
        "Incomplete learning rate trace",
    )
    steps = e * 64 if k in ("R", "L") else n
    g = math.fsum(v for step, v in sched if step <= steps)
    (note,) = c.read(b.C1 / "note1/rows" / (name + ".json"))["rows"]
    require(
        coordinates(note) == coordinates(row)
        and note["model"] == row["model"]
        and note["task"] == row["task"] == "math"
        and note["weights_sha256"] == note["original_weights_sha256"]
        and g > 0,
        "Unpaired M1 record",
    )

    def loss(split):
        stats = note["m1"][split]
        require(
            stats["target_tokens"] > 0
            and 0 <= stats["correct"] <= stats["target_tokens"]
            and math.isfinite(stats["loss_sum"]),
            "Invalid M1 totals",
        )
        return stats["loss_sum"] / stats["target_tokens"]

    hits = sum(row["greedy"].values())
    return dict(
        endpoint=name,
        steps=steps,
        G=g,
        train_loss=loss("train"),
        held_loss=loss("held"),
        test=hits / 50,
        hits=hits,
        val=row["val_correct"],
    )


def predict_group(model, d, points):
    knots = [v for (k, lr, _), v in points.items() if k == "R" and lr in tr.RATES["math"]]
    at128 = [v["test"] for v in knots if v["steps"] == 128]
    require(len(knots) == 12 and len(at128) == 3, "Missing R knot")
    errors = []
    for lr in (1e-6, 3e-6):
        p = points["L", lr, 2]
        errors.append(
            dict(
                model=model,
                draw=d,
                lr=lr,
                test=p["test"],
                target_G=p["G"],
                by_G=log_g([(v["G"], v["test"]) for v in knots], p["G"]),
                by_steps=mean(at128),
            )
        )
    same = [v for (k, _, _), v in points.items() if k in ("L", "R")]
    best = max(x["hits"] for x in same)
    high = [x for x in same if x["hits"] == best]
    labels = {D(str(x["train_loss"])) >= D("0.1") for x in high}
    u, v, w, p, q = [
        points[key]["hits"]
        for key in (("R", 3e-7, 16), ("L", 3e-6, 2), ("L", 3e-7, 2), ("P", 1e-6, 2), ("R", 1e-6, 16))
    ]
    return dict(
        model=model,
        draw=d,
        points=list(points.values()),
        top=high,
        errors=errors,
        na_gap_pp=(u - v) / 50,
        nc_pp=(p - q) / 50,
        nf_pp=(u - w) / 50 if model == LI else None,
        checks={
            "N-a": abs(u - v) < 100,
            "N-c": p - q >= 250,
            "N-f": u - w >= 250 if model == LI else None,
            "N-g": next(iter(labels)) if len(labels) == 1 else None,
        },
    )


def mae(pairs, key):
    return mean(abs(z["test"] - z[key]) for z in pairs)


def n_flags(groups, models):
    require(
        len(groups) == 5
        and {(g["model"], g["draw"]) for g in groups}
        == {(m, d) for m in (LI, QI) for d in DRAWS if (m, d) != (LI, DRAWS[0])},
        "Five prospective groups required",
    )
    pairs = [p for g in groups for p in g["errors"]]
    require(len(pairs) == 10 and set(models) == {LI, QI}, "Missing MATH predictions")
    g, steps = mae(pairs, "by_G"), mae(pairs, "by_steps")
    flags = {
        "N-a": sum(z["checks"]["N-a"] for z in groups) >= 4,
        "N-b": g < 1.5 and g < steps,
        "N-c": all(z["checks"]["N-c"] for z in groups),
        "N-d": all(x["P_minus_R"]["delta_pp"] < 3 for x in models.values()),
        "N-e": all(x["L_minus_R"]["classification"] == "equivalent" for x in models.values()),
        "N-f": all(z["checks"]["N-f"] for z in groups if z["model"] == LI),
        "N-g": None
        if any(z["checks"]["N-g"] is None for z in groups)
        else all(z["checks"]["N-g"] for z in groups),
        "N-h": all(
            z["pooled"]["classification"] == "equivalent"
            for x in models.values()
            for z in x["fixed_3e_minus7"].values()
        ),
    }
    return flags, dict(log_G=g, step_128=steps)


def math_panel():
    groups = []
    models = {}
    for model in (LI, QI):
        rows, names = original("math", model)
        ids = orig.check_rows("math", rows)
        primary = c.read(b.C1 / "analysis" / ("math_" + model) / "ANALYSIS.json")["blocks"]["math"][
            model
        ]["primary"]
        expected = set()
        for arm in orig.ARMS:
            decision = c.read(b.C1 / "decisions" / f"math_{model}_{arm}.json")
            extra = decision["extra_lr"]
            require(extra in (None, 1e-7, 1e-5), "Unknown extension rate")
            grid = tr.RATES["math"] + (() if extra is None else (extra,))
            for d in DRAWS:
                expected.update((d, arm, x, e) for x in grid for e in EPOCHS[arm])
                best = orig.best({x: rows[d, arm, x, EPOCHS[arm][-1]]["val_correct"] for x in grid})
                require(best == primary["selection"][arm][str(d)]["lr"], "C1 selection drift")
        require(set(rows) == expected, "Incomplete or extra MATH endpoint")
        for d in DRAWS:
            if (model, d) == (LI, DRAWS[0]):
                continue
            points = {key[1:]: math_point(row, names[key]) for key, row in rows.items() if key[0] == d}
            groups.append(predict_group(model, d, points))
        models[model] = dict(
            P_minus_R=pooled(primary, "P_minus_R"),
            L_minus_R=pooled(primary, "L_minus_R"),
            fixed_3e_minus7=fixed(rows, ids, "math", ("P", "K8"), 3e-7),
        )
    flags, maes = n_flags(groups, models)
    return dict(groups=groups, models=models, mae_pp=maes, decisions=flags)


def interpretation(flags):
    core = all(flags[k] for k in ("N-a", "N-b", "N-e", "B-d"))
    return dict(
        short_only=True,
        allows_interchange_for_short=core,
        allows_delayed_memorization_for_short=core and flags["N-h"] and flags["B-f"],
        gsm_clear_new_problem_gain=flags["B-c"],
        preserve_math_advantage=not flags["N-d"],
        scope="Short solutions only. Compare validation-selected allocations. Describe the 0.1 training-loss pattern only for C1 full fine-tuning.",
        general_explanation_of_long_reasoning=False,
    )


def document(result, ledger):
    def fmt(v):
        return (
            f"{v['delta_pp']:+.2f} [{v['lower95_pp']:+.2f}, {v['upper95_pp']:+.2f}] {v['classification']}"
        )

    def time(v):
        return "unavailable" if v is None else f"{v:.3f}"

    n = result["math"]
    lines = [
        "# Additional GSM8K rates and the MATH predictions",
        "",
        "**Pending independent review.** The additional rates were chosen after examining the original GSM8K grid. The expanded GSM8K grid is the main comparison. The [original grid](../../amendment11_addendum9_results_v1/README.md) remains the appendix comparison with its original decisions.",
        "",
        "## GSM8K after holdout selection",
        "",
        "| Student | P minus R | L minus R | L minus R* | K8 minus R at 3e-7 |",
        "|---|---:|---:|---:|---:|",
    ]
    for m, record in result["gsm8k"]["blocks"].items():
        values = [pooled(record, pair) for pair in ("P_minus_R", "L_minus_R", "L_minus_R*")] + [
            record["fixed_3e_minus7"]["K8_minus_R"]["pooled"]
        ]
        lines.append("| " + m + " | " + " | ".join(fmt(v) for v in values) + " |")
    lines += [
        "",
        "| Student | Draw | L rate | R rate | R* rate | R* epoch |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for m, record in result["gsm8k"]["blocks"].items():
        s = record["selection"]
        for d in DRAWS:
            lines.append(
                f"| {m} | {d} | {s['L'][d]['lr']} | {s['R'][d]['lr']} | {s['R*'][d]['lr']} | {s['R*'][d]['epoch']} |"
            )
    lines += [
        "",
        "## MATH with the original grid",
        "",
        f"Over ten prospective targets the mean absolute error was {n['mae_pp']['log_G']:.3f} pp for log G interpolation and {n['mae_pp']['step_128']:.3f} pp for the step-128 benchmark.",
        "",
        "| Student | P minus R | L minus R | P minus R at 3e-7 | K8 minus R at 3e-7 |",
        "|---|---:|---:|---:|---:|",
    ]
    for m, v in n["models"].items():
        lines.append(
            "| "
            + m
            + " | "
            + " | ".join(
                fmt(x)
                for x in [
                    v["P_minus_R"],
                    v["L_minus_R"],
                    v["fixed_3e_minus7"]["P_minus_R"]["pooled"],
                    v["fixed_3e_minus7"]["K8_minus_R"]["pooled"],
                ]
            )
            + " |"
        )
    lines += [
        "",
        "Differences use percentage points with paired 95% bootstrap intervals. Unmarked contrasts compare individually selected learning rates. Fixed-rate comparisons are labelled with their shared rate. R* selects among validation checkpoints. The [full precision report](ANALYSIS.json) includes the eight-draw summaries and marks missing intermediate sampled comparisons.",
        "",
        "## Prediction checks",
        "",
        "| Prediction | Met |",
        "|---|---|",
    ]
    lines.extend(
        f"| {k} | {v if v is not None else 'unresolved tie'} |" for k, v in result["decisions"].items()
    )
    lines += [
        "",
        "These comparisons concern short solutions. The 0.1 training loss threshold describes C1 full fine-tuning only. The original decisions remain frozen.",
        "",
        "## A800 time",
        "",
        "| Block GPU hours | Cumulative GPU hours | Block wall hours | Instance uptime in hours |",
        "|---:|---:|---:|---:|",
        "| "
        + " | ".join(
            time(v)
            for v in (
                ledger["by_block"]["B"]["hours"],
                ledger["used_hours"],
                ledger["uptime"]["block_wall_hours"],
                ledger["uptime"]["instance_hours"],
            )
        )
        + " |",
        "",
        "Elapsed time includes scoring and receipt waits. Accelerator hours include failed attempts. A clock that spans an instance restart is marked unavailable.",
    ]
    return ("\n".join(lines) + "\n").encode()


def analyze(rows, ledger):
    math_result = math_panel()
    gsm_result = gsm(rows)
    flags = {**math_result["decisions"], **gsm_result["decisions"]}
    result = dict(
        protocol=b.PROTOCOL,
        note=b.NOTE,
        review="pending",
        math=math_result,
        gsm8k=gsm_result,
        decisions=flags,
        interpretation=interpretation(flags),
        bootstrap=dict(
            seed=orig.SEED, replicates=orig.REPLICATES, unit="question averaged across three draws"
        ),
    )
    return {"ANALYSIS.json": encode(result), "README.md": document(result, ledger)}
