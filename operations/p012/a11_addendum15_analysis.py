"""Public T8 descriptive comparisons, frozen decisions and scope of interpretation."""

from __future__ import annotations

from decimal import Decimal as D

from operations.p012 import a11_addendum11_t1_analysis as t1
from operations.p012 import a11_addendum15_registry as r
from operations.p012.a11_addendum15_registry import a, c, check, rel


def predictions():
    cases = [
        (
            90,
            "Last-pass token-weighted training loss at the new rate is at least 0.1 for both short R runs.",
        ),
        (80, "Short MATH R gains at least 4 pp relative to 4.905e-5 at seed 17."),
        (75, "Short GSM8K R gains at least 3 pp relative to 4.905e-5 at seed 17."),
        (65, "The absolute P minus R difference is below 2 pp on both tasks at 1.635e-5, seed 17."),
        (
            65,
            "With selected rates the signed P minus R difference is below 3 pp on each task, averaged over both seeds.",
        ),
        (
            60,
            "With selected rates the absolute L minus R difference is below 2 pp on each task, averaged over both seeds.",
        ),
        (75, "Long MATH R gains at least 4 pp over the original R rate, seed 17."),
        (50, "Long MATH R differs by less than 2 pp in absolute value from original L, seed 17."),
    ]
    return {
        "T8-" + k: dict(prediction=s, confidence_pct=p)
        for k, (p, s) in zip("abcdefgh", cases, strict=True)
    }


def loss(trace):
    check(
        len(trace) == 1024 and all(x["step"] == i + 1 for i, x in enumerate(trace)),
        "Expected R in step order",
    )
    last = trace[-64:]
    n = sum(x["target_tokens"] for x in last)
    check(
        all(
            int(x["target_tokens"]) == x["target_tokens"] > 0 and D(str(x["loss"])).is_finite()
            for x in last
        ),
        "Invalid last pass",
    )
    return sum(D(str(x["loss"])) * D(str(x["target_tokens"])) for x in last) / D(str(n))


def flags(tasks, long):
    def test(x, op):
        if x is None:
            return None
        return op(100 * x["net_correct"], x["observations"])

    def both(fn):
        v = [fn(tasks[t]) for t in r.TASKS]
        return None if None in v else all(v)

    near = lambda num, n: abs(num) < 2 * n
    return {
        "T8-a": both(
            lambda t: None if t["last_pass_loss"] is None else D(t["last_pass_loss"]) >= D("0.1")
        ),
        "T8-b": test(tasks["math"]["gain"], lambda num, n: num >= 4 * n),
        "T8-c": test(tasks["gsm8k"]["gain"], lambda num, n: num >= 3 * n),
        "T8-d": both(lambda t: test(t["low_P_minus_R"], near)),
        "T8-e": both(lambda t: test(t["P_minus_R"], lambda num, n: num < 3 * n)),
        "T8-f": both(lambda t: test(t["L_minus_R"], near)),
        "T8-g": test(long["gain"], lambda num, n: num >= 4 * n),
        "T8-h": test(long["R_minus_original_L"], near),
    }


def scope(flags, tasks):
    combined = [flags["T8-" + k] for k in "bce"]
    return dict(
        include_4b_lora_in_short_scope=all(combined) if None not in combined else None,
        exception_tasks=[
            k
            for k, v in tasks.items()
            if (x := v["P_minus_R"]) is not None and 100 * x["net_correct"] >= 3 * x["observations"]
        ],
        summed_rate_alignment_full_finetuning_only=any(x is False for x in combined[:2]),
        long_one_seed_reduction=flags["T8-g"],
        long_one_seed_gap_below_2pp=flags["T8-h"] if flags["T8-g"] else None,
        restrict_to_short=flags["T8-g"] is False,
        zero_shot_math_500_pct=81.8,
        zero_shot_gsm_500_pct=65.8,
    )


def comparator(task, arm, lr):
    (job,) = [
        j for j in r.old_jobs() if j["task"] == task and j["cell"] == arm and j["learning_rate"] == lr
    ]
    if job.get("validation_only"):
        ref = r.parent(dict(task=task, cell=arm, stage=1))
        return r.history.reference(ref)
    bits, h = r.history.endpoint(rel.BASE / job["run_id"], "greedy", job)
    check(
        h == r.template(r.job(r.name(3, task, arm)))["evaluations"]["greedy"]["input_sha256"],
        "Test order changed",
    )
    return bits


def one(left, right):
    if left is None or right is None:
        return None
    return c.paired({17: dict(enumerate(left))}, {17: dict(enumerate(right))})


def combined(l, r):
    if l is None or r is None:
        return None
    return c.paired(
        {s: dict(enumerate(l[s])) for s in c.SEEDS}, {s: dict(enumerate(r[s])) for s in c.SEEDS}
    )


def summarize(bits):
    if bits is None:
        return None
    return dict(n=len(bits), correct=sum(bits), accuracy_pct=100 * sum(bits) / len(bits))


def calculate(release, records):
    low, chosen = {}, {}

    def read(n):
        if records[n] is None:
            return None
        return [int(z["correct"]) for z in a.t.jsonl(r.OUT / n / "greedy.jsonl")]

    tasks = {}
    for t in r.TASKS:
        lo = {k: read(r.name(1, t, k)) for k in "RP"}
        low[t] = {k: summarize(v) for k, v in lo.items()}
        old = comparator(t, "R", a.LOWER[1])
        ident = r.name(1, t, "R")
        last = None if lo["R"] is None else str(loss(a.t.jsonl(r.OUT / ident / "TRAIN.jsonl")))
        result = dict(
            last_pass_loss=last,
            old_R=summarize(old),
            gain=one(lo["R"], old),
            low_P_minus_R=one(lo["P"], lo["R"]),
        )
        panel = {}
        chosen[t] = {}
        for k in r.ARMS:
            n = r.name(3, t, k)
            seed29 = read(n)
            if seed29 is None:
                panel[k] = chosen[t][k] = None
                continue
            req, selection = r.resolve(n, release)
            lr = req["learning_rate"]
            seed17 = lo[k] if lr == r.LOW else comparator(t, k, lr)
            check(
                len(seed17) == len(seed29) == r.N[t]
                and req["evaluations"]["greedy"]["input_sha256"]
                == r.template(r.job(ident))["evaluations"]["greedy"]["input_sha256"],
                "Unpaired test inputs",
            )
            panel[k] = {17: seed17, 29: seed29}
            chosen[t][k] = dict(
                selection,
                seed17=summarize(seed17),
                seed29=summarize(seed29),
                pooled=summarize(seed17 + seed29),
            )
        for x, y in ("PR", "LR", "PL"):
            result[x + "_minus_" + y] = combined(panel[x], panel[y])
        tasks[t] = result
    ref = {arm: t1.cell("long", arm, 17)[1] for arm in "LR"}
    check(sum(ref["L"]) == 4395 and sum(ref["R"]) == 4026, "Old long controls changed")
    n = r.name(2, "math", "R")
    check(
        r.template(r.job(n))["evaluations"]["greedy"]["input_sha256"] == a.t.MATH[5000][1],
        "Long test order changed",
    )
    bits = read(n)
    long = dict(
        low_R=summarize(bits),
        original_L=summarize(ref["L"]),
        original_R=summarize(ref["R"]),
        gain=one(bits, ref["R"]),
        R_minus_original_L=one(bits, ref["L"]),
    )
    answers = flags(tasks, long)
    return dict(
        review="pending",
        release=release,
        protocol=r.PROTOCOL,
        short=tasks,
        low=low,
        selected=chosen,
        long=long,
        decisions=answers,
        scope=scope(answers, tasks),
        sources={
            n: a.sha256_file(r.OUT / n / "RESULT.json" if z else r.OUT / "exclusions" / (n + ".json"))
            for n, z in records.items()
        },
        budget_exclusions=[n for n, z in records.items() if not z],
        uncached_upper_usd=str(sum(D(z["accounting"]["upper_usd"]) for z in records.values() if z)),
        inference=dict(
            bootstrap="PCG64",
            seed=20261217,
            draws=10000,
            unit="test question in original order after averaging paired seed differences",
            quantiles=[0.025, 0.975],
            method="linear",
            single_seed_classification=False,
        ),
    )


def document(obj):
    def fmt(x):
        if x is None:
            return "unavailable"
        label = x["classification"]
        return f"{x['delta_pp']:+.2f} [{x['lower95_pp']:+.2f}, {x['upper95_pp']:+.2f}]" + (
            " " + label if label else ""
        )

    lines = [
        "# Qwen3.5-4B at a lower learning rate",
        "",
        "**Analysis pending independent review.** This follow-up was designed after seeing T4 and early C1 results. The [registered predictions](../../amendment11_addendum15_review_v1/PREDICTIONS.json) precede T8. The [numeric report](ANALYSIS.json) includes all validation counts, decisions, unrounded estimates and source hashes.",
        "",
        "## Seed 17, short solutions",
        "",
        "| Task | Last-pass R loss | R gain over 4.905e-5 | P minus R at 1.635e-5 |",
        "|---|---:|---:|---:|",
    ]
    for t, v in obj["short"].items():
        last = f"{float(v['last_pass_loss']):.5f}" if v["last_pass_loss"] is not None else "unavailable"
        lines.append(f"| {t.upper()} | {last} | {fmt(v['gain'])} | {fmt(v['low_P_minus_R'])} |")
    lines += [
        "",
        "## Rates selected on the seed 17 holdout",
        "",
        "| Task | Arm | Rate | Seed 17 (%) | Seed 29 (%) | Mean (%) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for t, group in obj["selected"].items():
        for k, v in group.items():
            if v is None:
                lines.append(f"| {t.upper()} | {k} | unavailable | — | — | — |")
            else:
                lines.append(
                    f"| {t.upper()} | {k} | {v['selected']} | {v['seed17']['accuracy_pct']:.2f} | {v['seed29']['accuracy_pct']:.2f} | {v['pooled']['accuracy_pct']:.2f} |"
                )
    lines += ["", "| Task | P minus R | L minus R | P minus L |", "|---|---:|---:|---:|"]
    for t, v in obj["short"].items():
        lines.append(
            f"| {t.upper()} | {fmt(v['P_minus_R'])} | {fmt(v['L_minus_R'])} | {fmt(v['P_minus_L'])} |"
        )
    lines += [
        "",
        "## Seed 17, long solutions",
        "",
        f"Lower-rate R minus original R was {fmt(obj['long']['gain'])} pp. Lower-rate R minus original L was {fmt(obj['long']['R_minus_original_L'])} pp.",
        "",
        "All differences use percentage points and paired question 95% intervals. The two-seed estimates average paired differences over seeds before resampling. Single-seed comparisons receive no classification.",
        "",
        "## Frozen decisions",
        "",
        "| Prediction | Met |",
        "|---|---|",
    ]
    lines.extend(
        f"| {k} | {v if v is not None else 'unavailable'} |" for k, v in obj["decisions"].items()
    )
    s = obj["scope"]
    if s["include_4b_lora_in_short_scope"]:
        lines += [
            "",
            "The registered short-solution scope includes 1B to 1.5B full fine-tuning and 4B LoRA.",
        ]
    if s["exception_tasks"]:
        lines += [
            "",
            "The selected P advantage reaches 3 pp on "
            + ", ".join(s["exception_tasks"])
            + ". The abstract should omit 4B from the main claim.",
        ]
    if s["summed_rate_alignment_full_finetuning_only"]:
        lines += ["", "Restrict the summed-rate alignment claim to 1B to 1.5B full fine-tuning."]
    if s["long_one_seed_reduction"]:
        lines += [
            "",
            "The lower rate reduces the long-solution repetition penalty in one seed."
            + (" The residual gap is below two points." if s["long_one_seed_gap_below_2pp"] else ""),
        ]
    if s["restrict_to_short"]:
        lines += [
            "",
            "Reducing the rate did not resolve the long-solution result under the registered criterion. Restrict the main claim to short solutions.",
        ]
    lines += [
        "",
        "Untuned 4B scored 81.8% on the 500-question MATH comparison and 65.8% on GSM8K. Use MATH to compare allocations only. The cancelled T7 leaves no direct P versus R comparison on thinking traces.",
        "",
        f"T8 uncached token charges total USD {obj['uncached_upper_usd']}. Exclusions for budget number {len(obj['budget_exclusions'])}.",
    ]
    if obj["budget_exclusions"]:
        lines.extend(["", *["- " + n + " was not executed (budget)." for n in obj["budget_exclusions"]]])
    return ("\n".join(lines) + "\n").encode()


def publish(release, first):
    from operations.p012 import a11_addendum15 as run

    records = {n: run.public(n, release, first) for n in r.plan()}
    result = calculate(release, records)
    run.safe(r.OUT / "analysis", {"ANALYSIS.json": rel.encode(result), "README.md": document(result)})
    return dict(decisions=result["decisions"], uncached_upper_usd=result["uncached_upper_usd"])
