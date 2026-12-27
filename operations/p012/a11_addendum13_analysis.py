"""Addendum 13 T6-f and the short-rewrite comparisons at both rates."""

from operations.p012 import a11_addendum13 as a
from operations.p012 import a11_addendum13_common as c
from operations.p012.a11_addendum11_pilot_data import check, encode

METRICS = ("correct", "body_correct", "finished", "sdk_stop")
PAIRS = (("p", "r"), ("p", "l"), ("r", "l"))


def project(rows, cards):
    check(len(rows) == len(cards) == 1000 and len({r["uid"] for r in rows}) == 1000, "Wrong test set")
    check(
        all(
            (r["uid"], r["seed"], r["prefix_sha256"]) == (q["uid"], q["seed"], q["prefix_sha256"])
            and all(type(r[k]) is bool for k in METRICS)
            for r, q in zip(rows, cards, strict=True)
        ),
        "Unpaired observations",
    )
    return {k: {r["uid"]: int(r[k]) for r in rows} for k in METRICS}


def decision(z):
    if z is None or z["seeds"] != list(c.SEEDS):
        return None
    check(z["observations"] == 2000, "Incomplete primary comparison")
    return z["net_correct"] >= 60


def compare(rows, block):
    subset = {k: v for k, v in rows.items() if k.startswith(block + "_")}
    summary = {k: {m: sum(row[m].values()) for m in METRICS} for k, row in subset.items()}

    def find(arm, s):
        return subset.get(f"{block}_concise_{arm}_s{s}")

    diffs = {}
    for x, y in PAIRS:
        seeds = [s for s in c.SEEDS if find(x, s) and find(y, s)]
        pair = x.upper() + "_minus_" + y.upper()
        diffs[pair] = {}
        for m in METRICS:
            diffs[pair][m] = (
                c.paired({s: find(x, s)[m] for s in seeds}, {s: find(y, s)[m] for s in seeds})
                if seeds
                else None
            )
    return dict(counts=summary, contrasts=diffs)


def collect(jobset, release):
    jobs, _, cards, history = jobset
    rows = {}
    refs = {}
    skipped = {}
    for name in (*a.OLD, *a.NAMES):
        if name in jobs:
            folder = a.OUT / name
            ex = a.OUT / "exclusions" / (name + ".json")
            if ex.exists():
                check(not folder.exists(), "Result with exclusion")
                refs[name] = c.published(ex)
                z = a.decline(name, jobs[name], c.read(ex))
                check(
                    z["gate"] == a.gate(name, release, jobs[name], z["gate"]["review"]),
                    "Exclusion approval differs",
                )
                skipped[name] = z["reason"]
                continue
            _, refs[name] = a.cell(name, jobset, release)
        else:
            folder = a.rt.destination(name)
            refs[name] = history[name]["revision"]
        rows[name] = project(a.rt.public.rows(folder / "OBSERVATIONS.jsonl"), cards)
    high = compare(rows, "t3")
    low = compare(rows, "t6")
    main = low["contrasts"]["P_minus_R"]["correct"]
    pred = decision(main)
    return dict(
        review="pending",
        source_revisions=refs,
        release=release,
        skipped=skipped,
        low=low,
        default=high,
        prediction={"T6-f": pred},
        bootstrap=dict(
            replicates=10000, seed=20261217, unit="paired question, mean over available seeds"
        ),
        interpretation="No two-seed decision"
        if pred is None
        else (
            "P exceeds R by at least three points at both rates"
            if pred
            else "The Inkling gap depends on the learning rate"
        ),
    )


def document(report):
    parts = [
        "# Inkling short rewrites at two learning rates",
        "",
        "**Review pending.** All rates were fixed before the new P runs. The two original R cells at the lower rate are reused.",
        "",
        "Each seed uses the same 1,000 MATH questions. Differences are percentage points. The 95% intervals use 10,000 paired question resamples after averaging over available seeds. A single seed carries no classification or prediction decision.",
        "",
        "| Learning rate | Comparison | Metric | Seeds | Difference | 95% interval | Classification |",
        "|---|---|---|---|---:|---:|---|",
    ]
    metrics = dict(
        correct="Full response",
        body_correct="Body only",
        finished="Registered stop",
        sdk_stop="Natural stop",
    )
    for arm, rate in (("default", "4.725e-4"), ("low", "1.575e-4")):
        for pair, mm in report[arm]["contrasts"].items():
            for label, z in mm.items():
                if not z:
                    continue
                parts.append(
                    f"| {rate} | {pair.replace('_minus_', ' − ')} | {metrics[label]} | {', '.join(map(str, z['seeds']))} | {z['delta_pp']:+.2f} | [{z['lower95_pp']:+.2f}, {z['upper95_pp']:+.2f}] | {z['classification'] or 'Single seed'} |"
                )
    parts += [
        "",
        "T6-f uses full responses at 1.575e-4. " + report["interpretation"] + ".",
        "",
        "The [analysis](ANALYSIS.json) includes per-seed counts and the original evidence revisions.",
    ]
    for name, reason in report["skipped"].items():
        parts.append(f"\n{name} was omitted for budget reasons.")
    return "\n".join(parts) + "\n"


def publish(jobset, release):
    report = collect(jobset, release)
    a.original.publishable(
        a.OUT / "analysis", {"ANALYSIS.json": encode(report), "README.md": document(report).encode()}
    )
    return dict(prediction=report["prediction"], skipped=report["skipped"], review="pending")
