"""Authoritative T3 decision layer after the 20261225h review.

Use this module for all formal results. The teacher's immutable score module
continues to supply the per-answer labels and the per-cell aggregates only.
"""
from fractions import Fraction

from operations.p012.a11_addendum11_pilot_data import check
from operations.p012.a11_addendum11_t3_scoring import N, label, aggregate

__all__ = ["label", "aggregate", "sensitivity"]


def sensitivity(outcomes):
    """R minus L over seeds 17 and 29. Use exact counts including truncated responses."""
    def gain(kind, key):
        total = 0
        for seed in (17,29):
            for arm,sign in (("r",1),("l",-1)):
                row = outcomes[f"t3_{kind}_{arm}_s{seed}"]
                check(row["questions"]==N and type(row[key]) is int and 0<=row[key]<=N, "Bad outcome table")
                total += sign*row[key]
        return Fraction(total,2*N)

    results = {}
    for mode,key in (("full","correct"),("body","body_correct")):
        thought,short = gain("thinking",key),gain("concise",key)
        decisions = {"T3-a":100*thought >= 3, "T3-c":100*short <= -3, "T3-d":100*(thought-short) >= 8}
        results[mode] = dict(thinking_pp=float(100*thought),concise_pp=float(100*short),
                             difference_pp=float(100*(thought-short)),decisions=decisions)
    results["changed"] = [k for k,v in results["full"]["decisions"].items()
                          if v != results["body"]["decisions"][k]]
    return results
