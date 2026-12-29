"""GSM8K two-draw inference. The interrupted MATH prefix is descriptive only."""

from __future__ import annotations

from decimal import Decimal as D

from operations.p012 import a11_addendum17_v2_plan as p
from operations.p012.a11_addendum17 import analysis as prior

check = p.check


def predictions():
    return {
        "D-a": dict(
            confidence_pct=95,
            scope="GSM8K only",
            criterion="R pass-16 loss is at least half of pass-2 loss.",
        ),
        "D-b": dict(
            confidence_pct=94, criterion="Absolute second-draw L minus R is below 3 pp."
        ),
        "F-e": dict(
            confidence_pct=80,
            criterion="Second-draw GSM8K 95% interval is strictly inside ±3 pp.",
        ),
        "unassessed": {
            "D-c": "no MATH comparison",
            "D-d": "no MATH comparison",
            "D-e": "no MATH comparison",
            **{"F-" + k: "9B excluded by owner" for k in "abcd"},
        },
    }


def decisions(panel, loss):
    stats = panel["second"]
    return {
        "D-a": not loss["still_memorizing"],
        "D-b": not stats["abs_delta_at_least_3pp"],
        "F-e": stats["classification"] == "equivalent",
    }


def compare(root, receipts):
    check(
        set(receipts) == set(p.ORDER) and all(receipts.values()), "Need both outcomes"
    )
    counts = {}
    hashes = {}
    lengths = None
    diffs = []
    newcost = D(0)
    for label, seed in (("first_17", 17), ("first_29", 29), ("second_17", 17)):
        old = label != "second_17"
        counts[label] = {}
        paired = {}
        for arm in ("L", "R"):
            n = p.g.name("gsm8k", arm)
            folder = p.g.reference("gsm8k", arm, seed) if old else root / n
            if not old:
                check(
                    p.c.read(folder / "REQUEST.json") == p.request(n)
                    and p.c.read(folder / "RESULT.json") == receipts[n],
                    "Unverified second draw",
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
        x, y, z = (counts[l][k] for l in ("first_17", "first_29", "second_17"))
        return dict(
            first=100 * (x + y) / (2 * p.N),
            second=100 * z / p.N,
            combined=100 * (x + y + 2 * z) / (4 * p.N),
        )

    panel = prior.panel(*diffs)
    loss = prior.loss_trace(p.a.t.jsonl(root / p.ORDER[0] / "TRAIN.jsonl"))
    return dict(
        review="pending",
        owner_scope=p.SCOPE,
        protocol=p.PROPOSAL,
        revision=receipts[p.ORDER[0]]["gate"]["release"],
        task="gsm8k",
        model=p.a.M4,
        questions=p.N,
        first_draw=p.g.T8,
        second_draw=20261203,
        counts=counts,
        percentages={k: percentages(k) for k in "LR"},
        panels=panel,
        loss=loss,
        test_rows_sha256=hashes,
        decisions=decisions(panel, loss),
        unassessed=predictions()["unassessed"],
        interpretation=prior.interpretation(panel["second"]),
        interrupted_math=p.math_record(),
        gsm8k_including_interruptions_usd=str(newcost),
        cumulative_including_math_usd=str(p.START + newcost),
    )


def document(result):
    text = [
        "# Second training draw · Qwen3.5-4B on GSM8K",
        "",
        "**Pending review.** The new draw uses seed 17 and the rates selected on the first draw. We used all 1,319 test questions and no validation search.",
        "",
        "| Draw | L (%) | R (%) | L minus R (pp) | Paired 95% interval (pp) | Decision |",
        "|---|---:|---:|---:|---|---|",
    ]
    for label, title in (
        ("first", "First, seeds 17 and 29"),
        ("second", "Second, seed 17"),
        ("combined", "Equal draw weights"),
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
        "D-a is restricted to GSM8K. MATH did not reach pass 16 or evaluation. D-c through D-e and the 9B predictions F-a through F-d have no outcome.",
        "",
        f"The GSM8K pair used at most USD {result['gsm8k_including_interruptions_usd']}. Cumulative training and sampling cost including the interrupted MATH fit was at most USD {result['cumulative_including_math_usd']}. Storage is separate.",
        "",
        "[Analysis and file hashes](ANALYSIS.json) · [R](../"
        + p.ORDER[0]
        + "/RESULT.json) · [L](../"
        + p.ORDER[1]
        + "/RESULT.json)",
    ]
    return ("\n".join(text) + "\n").encode()
