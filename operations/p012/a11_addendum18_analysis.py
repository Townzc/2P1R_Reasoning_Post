"""GSM8K third draw and paired equal-weight inference, conditional on the three draws."""

from __future__ import annotations

from decimal import Decimal as D

from operations.p012 import a11_addendum18_plan as p
from operations.p012.a11_addendum17 import analysis as prior

check = p.check


def predictions():
    return {
        name: dict(confidence_pct=confidence, criterion=criterion)
        for name, confidence, criterion in (
            (
                "G-a",
                96,
                "R pass-16 loss is at least half of pass-2 loss on draw three.",
            ),
            ("G-b", 93, "Absolute third-draw L minus R is below 3 pp."),
            (
                "G-c",
                58,
                "The third draw's paired 95% interval lies strictly inside ±3 pp.",
            ),
            (
                "G-d",
                98,
                "The three-draw paired 95% interval lies strictly inside ±3 pp.",
            ),
            ("G-e", 55, "The three-draw paired 95% interval lies strictly above zero."),
        )
    }


def decisions(panel, loss):
    return {
        "G-a": not loss["still_memorizing"],
        "G-b": not panel["third"]["abs_delta_at_least_3pp"],
        "G-c": panel["third"]["classification"] == "equivalent",
        "G-d": panel["combined"]["classification"] == "equivalent",
        "G-e": panel["combined"]["lower95_pp"] > 0,
    }


def interval(values, scale):
    """Resample whole paired questions with T8's RNG and linear quantiles."""
    import numpy as np

    n = len(values)
    check(
        n > 0
        and scale in (1, 2, 4, 6)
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
        "draws_sha256": p.c.digest(boots.astype("<f8").tobytes()),
    }


def panel(old17, old29, second, third):
    """Average the first draw's seeds before averaging draws, still paired by question."""
    check(
        len(third) == len(second) > 0
        and all(type(x) is int and abs(x) <= 1 for x in third),
        "Invalid third panel",
    )
    prior_panel = prior.panel(old17, old29, second)
    pooled = [
        a + b + 2 * c + 2 * d
        for a, b, c, d in zip(old17, old29, second, third, strict=True)
    ]
    result = dict(
        first=prior_panel["first"],
        second=prior_panel["second"],
        third=prior.interval(third, 1),
        combined=interval(pooled, 6),
    )
    net1 = sum(old17) + sum(old29)
    net2 = sum(second)
    for key in ("third", "combined"):
        result[key]["classification"] = prior.decision(
            result[key], net1 if net1 * net2 > 0 else 0, sum(third)
        )
    return result


def compare(root, receipts):
    check(
        set(receipts) == set(p.ORDER) and all(receipts.values()), "Need both outcomes"
    )
    counts = {}
    hashes = {}
    lengths = None
    diffs = []
    newcost = D(0)
    for label, seed in (
        ("first_17", 17),
        ("first_29", 29),
        ("second_17", 17),
        ("third_17", 17),
    ):
        old = label.startswith("first_")
        counts[label] = {}
        paired = {}
        for arm in ("L", "R"):
            n = p.ORDER["RL".index(arm)]
            if old:
                folder = p.g.reference("gsm8k", arm, seed)
            elif label == "second_17":
                folder = p.old.OUT / p.g.name("gsm8k", arm)
                check(
                    p.c.read(folder / "REQUEST.json") == p.old.request(folder.name),
                    "Wrong second-draw reference",
                )
            else:
                folder = root / n
                check(
                    p.c.read(folder / "REQUEST.json") == p.request(n)
                    and p.c.read(folder / "RESULT.json") == receipts[n],
                    "Unverified third draw",
                )
                newcost += D(receipts[n]["total_with_interruptions_usd"])
            x, w, h = prior.observations(folder, "gsm8k", arm, seed, old)
            check(lengths is None or lengths == w, "Prompt order or template differs")
            lengths = w
            hashes[folder.name] = h
            paired[arm] = x
            counts[label][arm] = sum(x)
        diffs.append([l - r for l, r in zip(paired["L"], paired["R"], strict=True)])
    check(
        receipts[p.ORDER[0]]["gate"]["release"]
        == receipts[p.ORDER[1]]["gate"]["release"]
        and receipts[p.ORDER[1]]["accounting"]["prior_result"]
        == p.fingerprint(receipts[p.ORDER[0]])
        and p.START + newcost
        == D(receipts[p.ORDER[1]]["accounting"]["settled_after_usd"])
        <= p.CAP,
        "Unpaired submissions or incorrect accounting",
    )

    def percentages(k):
        x, y, z, w = (
            counts[l][k] for l in ("first_17", "first_29", "second_17", "third_17")
        )
        return dict(
            first=100 * (x + y) / (2 * p.N),
            second=100 * z / p.N,
            third=100 * w / p.N,
            combined=100 * (x + y + 2 * z + 2 * w) / (6 * p.N),
        )

    stats = panel(*diffs)
    accepted = p.c.read(p.EVIDENCE[0])
    check(
        all(stats[k] == accepted["panels"][k] for k in ("first", "second"))
        and all(counts[k] == v for k, v in accepted["counts"].items()),
        "Historical inference changed",
    )
    loss = prior.loss_trace(p.a.t.jsonl(root / p.ORDER[0] / "TRAIN.jsonl"))
    return dict(
        review="pending",
        primary="combined",
        added_after_observing_second_draw=True,
        protocol=p.PROPOSAL,
        revision=receipts[p.ORDER[0]]["gate"]["release"],
        task="gsm8k",
        model=p.a.M4,
        questions=p.N,
        first_draw=p.g.T8,
        second_draw=p.g.DRAW,
        second_results=p.SECOND,
        third_draw=p.DRAW,
        counts=counts,
        percentages={k: percentages(k) for k in "LR"},
        panels=stats,
        loss=loss,
        test_rows_sha256=hashes,
        decisions=decisions(stats, loss),
        interpretation=prior.interpretation(stats["combined"]),
        opening_usd=str(p.START),
        gsm8k_including_interruptions_usd=str(newcost),
        cumulative_including_math_usd=str(p.START + newcost),
    )


def document(result):
    text = [
        "# Third training draw · Qwen3.5-4B on GSM8K",
        "",
        "**Pending review.** The primary estimate gives each of three training draws equal weight. We added the third draw after seeing the second draw’s results. This closes the comparison. No further training draws, seeds or learning rates will be added. The new draw uses seed 17 and the rates selected on the first draw. We used all 1,319 test questions and no validation search.",
        "",
        "| Draw | L (%) | R (%) | L minus R (pp) | Paired 95% interval (pp) | Decision |",
        "|---|---:|---:|---:|---|---|",
    ]
    for label, title in (
        ("first", "First, seeds 17 and 29"),
        ("second", "Second, seed 17"),
        ("third", "Third, seed 17"),
        ("combined", "Three draws, equal weights"),
    ):
        row = result["panels"][label]
        l, r = (result["percentages"][arm][label] for arm in "LR")
        text.append(
            f"| {title} | {l:.2f} | {r:.2f} | {row['delta_pp']:+.2f} | [{row['lower95_pp']:+.2f}, {row['upper95_pp']:+.2f}] | {row.get('classification', 'Reference')} |"
        )
    loss = result["loss"]
    text += [
        "",
        "The paired bootstrap resamples questions 10,000 times with seed 20261217. The first draw averages its two seeds before the draws receive equal weight. Equivalence requires both interval endpoints strictly inside ±3 points. These intervals condition on the training draws.",
        "",
        f"R training loss per supervised token was {loss['second']:.6f} on pass 2 and {loss['last']:.6f} on pass 16. The ratio was {loss['ratio']:.6f}."
        if loss["ratio"] is not None
        else "Pass 2 had zero loss. The ratio is undefined.",
        "",
        "| Prediction | Met |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in result["decisions"].items()],
        "",
        "The first two rows retain the accepted reference and second-draw labels. For the new rows a clear difference requires an absolute gap of at least three points, an interval excluding zero and the same nonzero direction across all draws. Other non-equivalent comparisons remain indeterminate.",
        "",
        f"The third GSM8K pair used at most USD {result['gsm8k_including_interruptions_usd']}. Cumulative training and sampling cost including the interrupted MATH fit was at most USD {result['cumulative_including_math_usd']}. Storage is separate.",
        "",
        "[Analysis and file hashes](ANALYSIS.json) · [R](../"
        + p.ORDER[0]
        + "/RESULT.json) · [L](../"
        + p.ORDER[1]
        + "/RESULT.json)",
    ]
    return ("\n".join(text) + "\n").encode()
