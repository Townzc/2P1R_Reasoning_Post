"""Fixed paired comparisons. The two old seeds jointly get the weight of the single new seed."""

from __future__ import annotations

from decimal import Decimal as D

from operations.p012 import a11_addendum17_registry as g
from operations.p012.a11_addendum15 import a, c, check


def predictions():
    return {
        "D-a": {
            "confidence_pct": 95,
            "criterion": "Both new R pass-16 losses are at least half their pass-2 losses.",
        },
        "D-b": {
            "confidence_pct": 94,
            "criterion": "New GSM8K absolute L minus R is below 3 percentage points.",
        },
        "D-c": {
            "confidence_pct": 94,
            "criterion": "New MATH absolute L minus R is below 3 percentage points.",
        },
        "D-d": {
            "confidence_pct": 65,
            "criterion": "Both new-draw 95% intervals lie strictly inside (-3, 3).",
        },
        "D-e": {
            "confidence_pct": 88,
            "criterion": "Both equal-draw 95% intervals lie strictly inside (-3, 3).",
        },
    }


def decision(estimate, old_net, new_net):
    lo, hi = estimate["lower95_pp"], estimate["upper95_pp"]
    if lo > -3 and hi < 3:
        return "equivalent"
    if (
        estimate["abs_delta_at_least_3pp"]
        and (lo > 0 or hi < 0)
        and old_net * new_net > 0
    ):
        return "clear"
    return "indeterminate"


def interval(values, scale):
    """Resample whole paired questions with T8's RNG and linear quantiles."""
    import numpy as np

    n = len(values)
    check(
        n > 0
        and scale in (1, 2, 4)
        and all(type(x) is int and abs(x) <= scale for x in values),
        "Invalid differences",
    )
    v = np.array(values, dtype=np.int32)
    rng = np.random.Generator(np.random.PCG64(20261217))
    boots = np.empty(10000)
    for i in range(0, len(boots), 128):
        sl = boots[i : i + 128]
        draws = rng.integers(0, n, (len(sl), n))
        sl[:] = v[draws].sum(axis=1) * 100 / (scale * n)
    lo, hi = map(float, np.quantile(boots, [0.025, 0.975], method="linear"))
    total = sum(values)
    return {
        "questions": n,
        "weighted_net_numerator": total,
        "weight_denominator": scale,
        "delta_pp": 100 * total / (scale * n),
        "lower95_pp": lo,
        "upper95_pp": hi,
        "abs_delta_at_least_3pp": 100 * abs(total) >= 3 * scale * n,
        "draws_sha256": c.digest(boots.astype("<f8").tobytes()),
    }


def panel(old17, old29, new):
    n = len(new)
    check(
        n == len(old17) == len(old29) > 0
        and all(
            type(x) is int and abs(x) <= 1 for row in (old17, old29, new) for x in row
        ),
        "Missing, misaligned or invalid pair",
    )
    original = [x + y for x, y in zip(old17, old29, strict=True)]
    combined = [x + 2 * y for x, y in zip(original, new, strict=True)]
    results = {
        "first": interval(original, 2),
        "second": interval(new, 1),
        "combined": interval(combined, 4),
    }
    for key in ("second", "combined"):
        results[key]["classification"] = decision(results[key], sum(original), sum(new))
    return results


def loss_trace(training):
    (two, n2), (last, n16) = g.prior.pass_losses(training)
    ratio = last / two if two else None
    return {
        "second": float(two),
        "last": float(last),
        "pass_2_exact": str(two),
        "pass_16_exact": str(last),
        "tokens_2": n2,
        "tokens_16": n16,
        "ratio": float(ratio) if ratio is not None else None,
        "ratio_exact": str(ratio) if ratio is not None else None,
        "still_memorizing": g.prior.memorizing(last, two),
    }


def flags(tasks):
    check(set(tasks) == set(g.N), "Need both tasks")
    return {
        "D-a": all(not q["loss"]["still_memorizing"] for q in tasks.values()),
        "D-b": not tasks["gsm8k"]["second"]["abs_delta_at_least_3pp"],
        "D-c": not tasks["math"]["second"]["abs_delta_at_least_3pp"],
        "D-d": all(
            q["second"]["classification"] == "equivalent" for q in tasks.values()
        ),
        "D-e": all(
            q["combined"]["classification"] == "equivalent" for q in tasks.values()
        ),
    }


def interpretation(stats):
    if not stats["abs_delta_at_least_3pp"]:
        return "below three points in absolute value"
    if stats["weighted_net_numerator"] > 0:
        return "exception to the 4B claim, the learning rate may not transfer"
    return "a gain from repetition on this task"


def observations(folder, task, arm, seed, original):
    req = c.read(folder / "REQUEST.json")
    result = c.read(folder / "RESULT.json")
    src = folder / "greedy.jsonl"
    check(
        req["task"] == task
        and req["cell"] == arm
        and req["seed"] == seed
        and req["learning_rate"] == g.RATE[arm]
        and req["evaluations"]["greedy"]["input_sha256"]
        == (g.data()[task]["original_test_sha256"] if original else g.TEST[task])
        and a.sha256_file(src) == result["files_sha256"]["greedy.jsonl"],
        "Unexpected test panel",
    )
    rows = a.t.jsonl(src)
    check(
        len(rows) == (5000 if task == "math" and original else g.N[task])
        and all(
            x["position"] == i + 1
            and x["seed"] == seed + i
            and type(x["correct"]) is bool
            for i, x in enumerate(rows)
        )
        and sum(x["correct"] for x in rows)
        == result["evaluations"]["greedy"]["correct"],
        "Invalid test trace",
    )
    if original and task == "math":
        rows = rows[::2]
    check(len(rows) == g.N[task], "Test size changed")
    return (
        [int(x["correct"]) for x in rows],
        [x["prompt_tokens"] for x in rows],
        a.sha256_file(src),
    )


def task_result(task):
    counts, hashes, diffs = {}, {}, []
    prompt_lengths = None
    for label, seed in (("first_17", 17), ("first_29", 29), ("second_17", 17)):
        values = {}
        counts[label] = {}
        for k in g.RATE:
            old = label != "second_17"
            d = g.reference(task, k, seed) if old else g.OUT / g.name(task, k)
            x, lengths, h = observations(d, task, k, seed, old)
            check(
                prompt_lengths is None or prompt_lengths == lengths,
                "Different evaluation order or template",
            )
            prompt_lengths = lengths
            values[k] = x
            counts[label][k] = sum(x)
            hashes[d.name] = h
        diffs.append([l - r for l, r in zip(values["L"], values["R"], strict=True)])
    results = panel(*diffs)
    train = a.t.jsonl(g.OUT / g.name(task, "R") / "TRAIN.jsonl")

    def percentages(k):
        x, y, z = (counts[l][k] for l in ("first_17", "first_29", "second_17"))
        n = g.N[task]
        return {
            "first": 100 * (x + y) / (2 * n),
            "second": 100 * z / n,
            "combined": 100 * (x + y + 2 * z) / (4 * n),
        }

    return dict(
        **results,
        counts=counts,
        percentages={k: percentages(k) for k in g.RATE},
        interpretation=interpretation(results["second"]),
        test_rows_sha256=hashes,
        loss=loss_trace(train),
    )


def calculate(revision, receipts):
    check(
        set(receipts) == set(g.ORDER) and all(receipts.values()),
        "Incomplete four-cell comparison",
    )
    tasks = {t: task_result(t) for t in g.N}
    money = sum(D(z["total_with_interruptions_usd"]) for z in receipts.values())
    check(g.OPENING + money <= g.CAP, "Cumulative ceiling")
    d = flags(tasks)
    return {
        "review": "pending",
        "revision": revision,
        "protocol": g.PROPOSAL,
        "previous": g.T8,
        "sources": {n: a.sha256_file(g.OUT / n / "RESULT.json") for n in g.ORDER},
        "tasks": tasks,
        "decisions": d,
        "transfer_within_3pp": d["D-b"] and d["D-c"],
        "uncached_upper_usd": str(money),
        "inclusion": {
            "math": "odd positions in all comparisons",
            "gsm8k": "all test questions",
        },
        "bootstrap": {
            "unit": "paired question",
            "seed": 20261217,
            "replicates": 10000,
            "method": "linear",
            "weights": {"first_17": 0.25, "first_29": 0.25, "second_17": 0.5},
        },
    }


def document(result):
    lines = [
        "# Qwen3.5-4B on a second training draw",
        "",
        "Pending independent review.",
        "",
        "The original draw fixed both learning rates. MATH uses the same 2,500 odd positions for all comparisons. GSM8K uses all 1,319 questions.",
        "",
        "| Task | Draw | L (%) | R (%) | L minus R (points) | Paired 95% interval | Decision |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for task, q in result["tasks"].items():
        for k in ("first", "second", "combined"):
            z = q[k]
            p = q["percentages"]
            lines.append(
                f"| {task.upper()} | {k} | {p['L'][k]:.2f} | {p['R'][k]:.2f} | {z['delta_pp']:+.2f} | [{z['lower95_pp']:+.2f}, {z['upper95_pp']:+.2f}] | {z.get('classification', 'reference')} |"
            )
    lines += [
        "",
        "Each draw receives half the weight. We averaged the two original seeds within each question before combining draws and resampled paired questions 10,000 times.",
        "",
    ]
    for task, q in result["tasks"].items():
        loss = q["loss"]
        ratio = "undefined" if loss["ratio"] is None else f"{loss['ratio']:.5f}"
        lines.append(
            f"- {task.upper()} has a pass-16 to pass-2 loss ratio of {ratio}. The new L minus R estimate indicates {q['interpretation']}."
        )
    if result["transfer_within_3pp"]:
        lines += [
            "",
            "At the inherited rates the new draw shows no loss of three points or more from repetition on either task. The interval decisions above address equivalence separately.",
        ]
    lines += ["", "| Prediction | Met |", "|---|---|"] + [
        f"| {k} | {v} |" for k, v in result["decisions"].items()
    ]
    lines += [
        "",
        f"Training and sampling cost up to USD {result['uncached_upper_usd']} including any discarded work. [Numerical results](ANALYSIS.json)",
        "",
    ]
    return "\n".join(lines).encode()
