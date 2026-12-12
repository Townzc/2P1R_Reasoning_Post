"""Frozen Addendum 7 cells. The earlier Addendum 6 arms retain their own names and seed rules."""
from decimal import Decimal
from pathlib import Path

from . import a11_addendum6 as prior, a11_addendum7_data as data
from .a11_grid_data import read

REPORT = Path("reports/p012_20261111")
REVIEW_A = REPORT / "amendment11_addendum7_review_a_v1"
GROUPS = {"h5", "f1", "t2"}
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


def disposition(a, seed):
    if a not in registered(type(a)) or seed != (29 if a.group == "h5" else 17):
        raise ValueError("Unregistered Addendum 7 cell or seed")
    return "train"


def samples(a):
    return a.group in {"h5", "f1"} and a in registered(type(a))


def recipe_source(a):
    return read(REVIEW_A / "SOURCES.json")["training_recipes"][recipe_key(a)]


def historical(a, seed):
    return None


def greedy_packet(a, seed, references, runs, attempt=None):
    return prior.greedy_packet(a, seed, references, runs, attempt=attempt, lookup=historical)


def validate_greedy(a, seed, packet, base_config, raw, science):
    disposition(a, seed)
    return prior.validate_greedy(a, seed, packet, base_config, raw, science,
                                 lookup=historical, hashes=data.HASHES[a.task])


def check_condition(a, references, runs, base_config, raw, science):
    # Packet A has no conditional cells.
    return None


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
