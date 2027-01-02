"""Pre-generation gates for the exported weights. This module can replay the checks on a CPU."""

from __future__ import annotations

import math
from decimal import Decimal as D

from . import core as c

GROUPS = ("attn", "mlp", "unembed")
PROJECTIONS = {"attn": 104, "mlp": 96, "unembed": 1}
SEED = 20261204
LIMIT = "0.01"


def category(name):
    if name == "lm_head.weight":
        return "unembed"
    if ".mlp." in name:
        return "mlp"
    c.need((".linear_attn." in name) ^ (".self_attn." in name), "Unknown adapted tensor")
    return "attn"


def record(arm, terms, before, after):
    c.need(arm in c.ORDER and set(terms) == set(GROUPS), "Incomplete retention check")
    sums = {}
    for group in GROUPS:
        rows = terms[group]
        c.need(len(rows) == PROJECTIONS[group], "Projection count")
        sums[group] = (len(rows), math.fsum(v[0] for v in rows), math.fsum(v[1] for v in rows))
    sums["overall"] = (
        sum(PROJECTIONS.values()),
        math.fsum(x[1] for x in sums.values()),
        math.fsum(x[2] for x in sums.values()),
    )
    report = {}
    for group, (count, dot, norm) in sums.items():
        c.need(math.isfinite(dot) and math.isfinite(norm) and norm >= 0, "Nonfinite projection")
        report[group] = {
            "matrices": count,
            "dot": dot,
            "squared_norm": norm,
            "fraction": dot / norm if norm else None,
        }
    losses = {}
    for name, (n, total) in (("separate", before), ("reloaded", after)):
        c.need(n == 80401 and math.isfinite(total) and total >= 0, "Incomplete training NLL")
        losses[name] = {"supervised_tokens": n, "nll_sum": total, "nll": total / n}
    return {
        "arm": arm,
        "rounding": "stochastic_bf16",
        "seed": SEED,
        "training_rows": 512,
        "retention": report,
        "losses": losses,
        "abs_difference": abs(before[1] - after[1]) / 80401,
    }


def check(proof, arm):
    c.need(
        set(proof) == {"arm", "rounding", "seed", "training_rows", "retention", "losses", "abs_difference"}
        and proof["arm"] == arm
        and arm in c.ORDER
        and proof["rounding"] == "stochastic_bf16"
        and proof["seed"] == SEED
        and proof["training_rows"] == 512,
        "Wrong export check",
    )
    t = proof["retention"]
    c.need(set(t) == set(GROUPS) | {"overall"}, "Missing retention group")
    for key in ("dot", "squared_norm"):
        c.need(math.fsum(t[g][key] for g in GROUPS) == t["overall"][key], "Incorrect group reduction")
    for name, row in t.items():
        dot, norm = row["dot"], row["squared_norm"]
        c.need(
            set(row) == {"matrices", "dot", "squared_norm", "fraction"}
            and row["matrices"] == PROJECTIONS.get(name, 201)
            and math.isfinite(dot)
            and math.isfinite(norm)
            and norm > 0
            and row["fraction"] == dot / norm
            and D("0.98") * D(str(norm)) <= D(str(dot)) <= D("1.02") * D(str(norm)),
            "Insufficient or excessive retained update in " + name,
        )
    losses = proof["losses"]
    c.need(set(losses) == {"separate", "reloaded"}, "Invalid loss pair")
    for v in losses.values():
        c.need(
            set(v) == {"supervised_tokens", "nll_sum", "nll"}
            and v["supervised_tokens"] == 80401
            and math.isfinite(v["nll_sum"])
            and v["nll_sum"] >= 0
            and v["nll"] == v["nll_sum"] / 80401,
            "Invalid token-weighted loss",
        )
    a, b = losses["separate"]["nll_sum"], losses["reloaded"]["nll_sum"]
    c.need(
        proof["abs_difference"] == abs(a - b) / 80401 and abs(D(str(a)) - D(str(b))) <= D(LIMIT) * 80401,
        "Supervised NLL drift above 0.01",
    )


def validate(work, fit, arm):
    proof = c.read(work / "MERGE.json")
    c.need(
        c.sha(c.enc(proof)) == fit["merge_sha256"] == c.digest(work / "MERGE.json"), "Unbound merge checks"
    )
    check(proof, arm)
    return proof
