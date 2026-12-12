"""Frozen Addendum 7 cells. The earlier Addendum 6 arms retain their own names and seed rules."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from . import a11_addendum6 as prior, a11_addendum7_data as data
from . import a11_addendum7_math as m1
from .a11_grid_data import read

REPORT = Path("reports/p012_20261111")
REVIEW_A = REPORT / "amendment11_addendum7_review_a_v1"
REVIEW_B = REPORT / "amendment11_addendum7_review_b_v1"
GROUPS = {"h5", "f1", "t2", "m1"}
SHAPES, OTHERS, ANCHOR = prior.SHAPES, prior.OTHERS, prior.ANCHOR
RATES = (3e-6, 1e-6, 1e-5)
F1 = ((2048, 1, 2), (512, 4, 2), (4096, 1, 1), (4096, 1, 4), (4096, 2, 2), (4096, 4, 2))
T2 = {"S2": (2048, 2, 2), "S4": (1024, 4, 2)}
key, recipe_key, check_space = prior.key, prior.recipe_key, prior.check_space


def registered(arm):
    for model in OTHERS:
        for rate in RATES:
            for shape in SHAPES.values():
                yield arm("h5", model, "gsm8k", *shape, lr=rate)
    for shape in F1:
        yield arm("f1", ANCHOR, "gsm8k", *shape, lr=3e-6)
    for model in OTHERS:
        for rate in (3e-6, 1e-5):
            for shape in T2.values():
                yield arm("t2", model, "gsm8k", *shape, lr=rate)
    for model in (ANCHOR, "qwen_instruct"):
        for rate in (*RATES, 3e-5):
            for shape in SHAPES.values():
                yield arm("m1", model, "math", *shape, lr=rate)


def disposition(a, seed):
    if a not in registered(type(a)) or seed != (29 if a.group == "h5" else 17):
        raise ValueError("Unregistered Addendum 7 cell or seed")
    if a.group == "m1":
        if a.lr == 3e-5:
            return "conditional"
        if a.model == "qwen_instruct" and a.lr == 1e-5 and (a.p, a.k, a.e) in (SHAPES["L"], SHAPES["P"]):
            return "reuse_b0"
    return "train"


def samples(a):
    return a.group in {"h5", "f1"} and a in registered(type(a))


def recipe_source(a):
    review = REVIEW_B if a.group == "m1" else REVIEW_A
    return read(review / "SOURCES.json")["training_recipes"][recipe_key(a)]


def historical(a, seed):
    if disposition(a, seed) == "reuse_b0":
        return read(REVIEW_B / "SOURCES.json")["greedy"][key(a, seed)]
    return None


def greedy_packet(a, seed, references, runs, attempt=None):
    return prior.greedy_packet(a, seed, references, runs, attempt=attempt, lookup=historical)


def validate_greedy(a, seed, packet, base_config, raw, science):
    disposition(a, seed)
    return prior.validate_greedy(a, seed, packet, base_config, raw, science,
                                 lookup=historical, hashes=m1.HASHES if a.task == "math" else data.HASHES[a.task])


def upper_open(counts):
    if set(counts) != set(RATES) or any(type(v) is not int or not 0 <= v <= 5000 for v in counts.values()):
        raise ValueError("Require three complete seed-17 MATH endpoints")
    return counts[1e-5] > max(counts[1e-6], counts[3e-6])


def check_condition(a, references, runs, base_config, raw, science):
    if a.group != "m1" or a.lr != 3e-5:
        return
    counts = {}
    for rate in RATES:
        ref = replace(a, lr=rate)
        path = greedy_packet(ref, 17, references, runs)
        counts[rate], _ = validate_greedy(ref, 17, path, base_config, raw, science)
    if not upper_open(counts):
        raise ValueError("No strict M1 maximum at 1e-5")


def smoke(first_loss, references):
    """Compare against all available first-step losses with the same model, bytes and seed 17."""
    observed = Decimal(str(first_loss))
    known = {key: Decimal(str(v)) for key, v in references.items()}
    if not observed.is_finite() or any(not v.is_finite() for v in known.values()):
        raise ValueError("Nonfinite first-step loss")
    gap = max((abs(observed - v) for v in known.values()), default=None)
    return {"observed": float(observed), "reference_losses": references, "tolerance": 0.0002,
            "max_abs_difference": float(gap) if gap is not None else None,
            "pass": gap <= Decimal("0.0002") if gap is not None else None}
