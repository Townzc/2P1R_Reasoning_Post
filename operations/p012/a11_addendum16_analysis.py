"""Keep T8's original grid and the adaptive comparison separate, including seed coverage."""

from __future__ import annotations

from decimal import Decimal as D

from operations.p012.a11_addendum16_registry import a, c, check, r
from operations.p012.a11_addendum16_registry import analysis as base

from operations.p012 import a11_addendum16_registry as x


def predictions():
    rows = [
        (
            50,
            "Both first added R rates have token-weighted pass 16 loss at least half of pass 2 loss.",
        ),
        (75, "GSM8K R gains at least 4 pp over 1.635e-5, seed 17."),
        (80, "MATH R gains at least 4 pp over 4.905e-5, seed 17, if expanded."),
        (
            55,
            "For both tasks the absolute gap of lowest-rate R to selected L is below 2 pp, seed 17.",
        ),
        (60, "Both R validation winners are among the newly added rates."),
        (45, "The selected two-seed signed P minus R gap is below 3 pp on each task."),
        (
            50,
            "The selected two-seed absolute L minus R gap is below 2 pp on each task.",
        ),
    ]
    return {
        f"X-{k}": dict(prediction=label, confidence_pct=p)
        for k, (p, label) in zip("abcdefg", rows, strict=True)
    }


def test(stat, relation):
    if stat is None:
        return None
    num = 100 * stat["net_correct"]
    den = stat["observations"]
    check(
        type(den) is int and den > 0 and type(num) is int and abs(num) <= 100 * den,
        "Invalid difference",
    )
    return {
        "gain": num >= 4 * den,
        "near": abs(num) < 2 * den,
        "signed": num < 3 * den,
    }[relation]


def flags(tasks):
    def both(func):
        answers = [func(tasks[t]) for t in r.TASKS]
        return None if None in answers else all(answers)

    return {
        "X-a": both(lambda t: not t["first_still_memorizing"]),
        "X-b": test(tasks["gsm8k"]["gain"], "gain"),
        "X-c": test(tasks["math"]["gain"], "gain"),
        "X-d": both(lambda t: test(t["lowest_R_minus_L"], "near")),
        "X-e": both(lambda t: t["winner_in_extension"]),
        "X-f": both(lambda t: test(t["P_minus_R"], "signed")),
        "X-g": both(lambda t: test(t["L_minus_R"], "near")),
    }


def scope(tasks, decisions):
    exceptions = [t for t in r.TASKS if test(tasks[t]["P_minus_R"], "signed") is False]
    gains = [decisions["X-" + k] for k in "bc"]
    if decisions["X-f"] is None:
        statement = "incomplete"
    elif decisions["X-f"]:
        statement = "both gaps below three points"
    elif len(exceptions) == 1:
        statement = "one exception"
    elif gains == [True, True]:
        statement = "recovery with a remaining advantage for the larger set"
    elif gains == [False, False]:
        statement = "neither gain reached four points"
    else:
        statement = "report task estimates separately"
    return dict(
        criterion=statement,
        exception_tasks=exceptions,
        include_4b_in_main_short_claim=decisions["X-f"],
        summed_rate_alignment_full_finetuning_only=True,
        both_rebound_thresholds_missed=gains == [False, False],
        zero_shot_math_500_pct=81.8,
        zero_shot_gsm_1319_pct=65.8,
    )


def calculate(revision, records):
    def read(n):
        if records[n] is None:
            return None
        z = records[n]
        folder = r.OUT / n
        data = a.t.jsonl(folder / "greedy.jsonl")
        req = c.read(folder / "REQUEST.json")
        t = req["task"]
        check(
            z["run_id"] == n
            and len(data) == r.N[t]
            and req["evaluations"]["greedy"]["input_sha256"]
            == x.template(r.name(1, t, "R"))["evaluations"]["greedy"]["input_sha256"],
            "Test order mismatch",
        )
        return [int(row["correct"]) for row in data]

    def bits(t, k, lr):
        if lr in x.EXTRA:
            check(k == "R", "Extensions are restricted to R")
            return read(x.extra(t, lr))
        if lr == r.LOW:
            return read(r.name(1, t, k))
        return base.comparator(t, k, lr)

    original = {}
    extended = {}
    selected = {}
    for task in r.TASKS:
        trace = x.chain(task, revision)
        first = trace[min(1, len(trace) - 1)]
        lowest = trace[-1]["rate"]
        chosen = {}
        seed17 = {}
        pooled = {}
        for arm in r.ARMS:
            n = r.name(3, task, arm)
            req, choice = x.select(n, revision)
            seed17[arm] = bits(task, arm, req["learning_rate"])
            seed29 = read(n)
            if seed29 is not None:
                check(c.read(r.OUT / n / "REQUEST.json") == req, "Wrong selected rate")
            pooled[arm] = None if seed29 is None else {17: seed17[arm], 29: seed29}
            chosen[arm] = dict(
                choice,
                seed17=base.summarize(seed17[arm]),
                seed29=base.summarize(seed29),
                pooled=base.summarize(seed17[arm] + seed29)
                if seed29 is not None
                else None,
            )
        selected[task] = chosen
        benchmark = r.name(3, task, "R")
        prior, orig_choice = x.select(benchmark, revision, original=True)
        prior_r = bits(task, "R", prior["learning_rate"])
        low = bits(task, "R", r.LOW)
        low_p = bits(task, "P", r.LOW)
        previous = base.comparator(task, "R", a.LOWER[1])
        low_end = bits(task, "R", lowest)
        changed = chosen["R"]["selected"] in x.EXTRA
        check(
            changed or prior["learning_rate"] == chosen["R"]["selected"],
            "Old winner changed",
        )
        pairs = {
            left + "_minus_" + right: base.combined(pooled[left], pooled[right])
            for left, right in ("PR", "LR", "PL")
        }
        original[task] = dict(
            last_pass_loss=trace[0]["weighted_loss"],
            gain=base.one(low, previous),
            low_P_minus_R=base.one(low_p, low),
            low_P=base.summarize(low_p),
            low_R=base.summarize(low),
            old_R=base.summarize(previous),
            original_selection=orig_choice,
            original_selected_R=base.summarize(prior_r),
            seed17_P_minus_R=base.one(seed17["P"], prior_r),
            seed17_L_minus_R=base.one(seed17["L"], prior_r),
            original_rate_replaced=changed,
            P_minus_R=None if changed else pairs["P_minus_R"],
            L_minus_R=None if changed else pairs["L_minus_R"],
        )
        gain_ref = low if task == "gsm8k" else previous
        extended[task] = dict(
            trace=trace,
            first_loss=first["weighted_loss"],
            first_still_memorizing=first["still_memorizing"],
            lowest_rate=lowest,
            by_rate=[
                dict(rate=v["rate"], test=base.summarize(bits(task, "R", v["rate"])))
                for v in trace
            ],
            gain=base.one(low_end, gain_ref) if len(trace) > 1 else None,
            gain_reference=r.LOW if task == "gsm8k" else a.LOWER[1],
            lowest_R_minus_L=base.one(low_end, seed17["L"]),
            winner_in_extension=changed
            if len(trace) > 1
            else chosen["R"]["selected"] == r.LOW,
            **pairs,
        )

    long = dict(gain=None, R_minus_original_L=None)
    orig = base.flags(original, long)
    decisions = flags(extended)
    paid = sum((D(z["accounting"]["upper_usd"]) for z in records.values() if z), D(0))
    total = sum(
        (
            D(z.get("total_with_interruptions_usd", z["accounting"]["upper_usd"]))
            for z in records.values()
            if z
        ),
        D(0),
    )
    skips = [n for n in x.plan() if x.job(n)["stage"] == 4 and n not in records]
    return dict(
        review="pending",
        protocol=x.PROPOSAL,
        registration=x.rec.BASE,
        execution_patch=revision,
        sources={
            n: a.sha256_file(r.OUT / n / "RESULT.json") for n, z in records.items() if z
        },
        original_short=original,
        adaptive_short=extended,
        selected=selected,
        decisions={**orig, **decisions},
        scope=scope(extended, decisions),
        long="not executed, separate owner decision required",
        not_triggered=skips,
        cap_usd=int(x.CAP),
        successful_usd=str(paid),
        discarded_usd=str(total - paid),
        uncached_upper_usd=str(total),
        inference=dict(
            bootstrap="PCG64",
            seed=20261217,
            draws=10000,
            quantiles=[0.025, 0.975],
            unit="paired test question after averaging its differences over seeds",
            method="linear",
            single_seed_classification=False,
        ),
    )


def document(z):
    def fmt(v):
        if v is None:
            return "unavailable"
        label = v["classification"]
        return (
            f"{v['delta_pp']:+.2f} [{v['lower95_pp']:+.2f}, {v['upper95_pp']:+.2f}]"
            + (" " + label if label else "")
        )

    def pct(v):
        return (
            f"{v['correct']}/{v['n']} ({v['accuracy_pct']:.2f}%)"
            if v is not None
            else "unavailable"
        )

    lines = [
        "# Qwen3.5-4B with repeated short solutions",
        "",
        "**Pending independent review.** The adaptive extension was proposed after the GSM8K comparison at 1.635e-5. The [original predictions](../../amendment11_addendum15_review_v1/PREDICTIONS.json) remain separate from the [extension predictions](../../amendment11_addendum16_review_v1/PREDICTIONS.json).",
        "",
        "The optimizer, rank, data and scoring follow T8. Comparing loss on pass 16 with half the loss on pass 2 determines whether to add another R rate. Validation counts select a rate. Seed 29 uses that choice without reselection.",
        "",
        "## Original four-rate R grid, seed 17",
        "",
        "| Task | R loss at 1.635e-5 | R at 1.635e-5 | P at 1.635e-5 | R gain over 4.905e-5 | P minus R at 1.635e-5 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for t, v in z["original_short"].items():
        lines.append(
            f"| {t.upper()} | {float(v['last_pass_loss']):.6f} | {pct(v['low_R'])} | {pct(v['low_P'])} | {fmt(v['gain'])} | {fmt(v['low_P_minus_R'])} |"
        )
    lines += [
        "",
        "| Task | Original R winner | Selected P minus R | Selected L minus R |",
        "|---|---:|---:|---:|",
    ]
    for t, v in z["original_short"].items():
        lines.append(
            f"| {t.upper()} | {v['original_selection']['selected']} | {fmt(v['seed17_P_minus_R'])} | {fmt(v['seed17_L_minus_R'])} |"
        )
    if any(v["original_rate_replaced"] for v in z["original_short"].values()):
        lines += [
            "",
            "An added R rate won validation. The original comparison for that task has only seed 17. T8-e and T8-f cannot be evaluated as two-seed predictions.",
        ]
    lines += [
        "",
        "## Loss-based extension, seed 17",
        "",
        "| Task | R rate | Pass 2 loss | Pass 16 loss | Below half | Validation correct of 500 | Test | Next rate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t, v in z["adaptive_short"].items():
        counts = {m["rate"]: m["correct"] for m in z["selected"][t]["R"]["validation"]}
        for item, b in zip(v["trace"], v["by_rate"], strict=True):
            rate = item["rate"]
            lines.append(
                f"| {t.upper()} | {rate} | {float(item['second_pass_loss']):.6f} | {float(item['weighted_loss']):.6f} | {item['still_memorizing']} | {counts[rate]} | {pct(b['test'])} | {item['next_rate'] or 'stop'} |"
            )
    lines += [
        "",
        "| Task | R reference rate | Lowest R gain | Lowest R minus selected L |",
        "|---|---:|---:|---:|",
    ]
    for t, v in z["adaptive_short"].items():
        lines.append(
            f"| {t.upper()} | {v['gain_reference']} | {fmt(v['gain'])} | {fmt(v['lowest_R_minus_L'])} |"
        )
    lines += [
        "",
        "## Selected rates",
        "",
        "| Task | Arm | Rate | Holdout correct of 500 | Seed 17 test | Seed 29 test | Pooled |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for t, arms in z["selected"].items():
        for k, v in arms.items():
            count = next(
                m["correct"] for m in v["validation"] if m["rate"] == v["selected"]
            )
            lines.append(
                f"| {t.upper()} | {k} | {v['selected']} | {count} | {pct(v['seed17'])} | {pct(v['seed29'])} | {pct(v['pooled'])} |"
            )
    lines += [
        "",
        "| Task | P minus R | L minus R | P minus L |",
        "|---|---:|---:|---:|",
    ]
    for t, v in z["adaptive_short"].items():
        lines.append(
            f"| {t.upper()} | {fmt(v['P_minus_R'])} | {fmt(v['L_minus_R'])} | {fmt(v['P_minus_L'])} |"
        )
    lines += [
        "",
        "Differences use percentage points. Paired 95% intervals resample questions 10,000 times after averaging within each question over available matched seeds. Only full two-seed comparisons receive classifications.",
        "",
        "## Predictions",
        "",
        "| Prediction | Met |",
        "|---|---|",
    ]
    for label, value in z["decisions"].items():
        lines.append(f"| {label} | {value if value is not None else 'unavailable'} |")
    lines += [
        "",
        "Long R was not executed. It requires a separate owner decision. T8-g and T8-h remain unavailable.",
        "",
        "The summed-rate interpretation is limited to full fine-tuning. On MATH, the untuned zero-shot 4B model scored 409/500. Use that comparison only to assess how the training allocations differ. The untuned GSM8K results were 868/1,319 zero-shot and 1,216/1,319 four-shot. T7 was cancelled, so the comparison with more questions does not cover thinking traces.",
        "",
        f"T8 training and sampling cost USD {z['uncached_upper_usd']}, including USD {z['discarded_usd']} for interrupted work. The [numeric report](ANALYSIS.json) contains each validation panel, source hash, decision and interval.",
    ]
    if z["budget_exclusions"]:
        lines += [
            "",
            "The following jobs were not executed under the budget.",
            "",
            *["- " + n for n in z["budget_exclusions"]],
        ]
    return ("\n".join(lines) + "\n").encode()
