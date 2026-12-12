"""Addendum 8 numeric allowlist and bindings to the original recipes."""
from dataclasses import replace

from . import a11_addendum7 as prev
from .a11_grid_data import read

PROTOCOL = "9a5e80486c38bc9c796adfd2612bea408f902f61"
REVIEW_A = prev.REPORT / "amendment11_addendum8_review_a_v1"
GROUPS = {"m2", "e2"}
SHAPES, ANCHOR, key, smoke = prev.SHAPES, prev.ANCHOR, prev.key, prev.smoke
MODELS = (ANCHOR, "qwen_instruct")
RATES = (1e-6, 3e-6)
E2 = (("gsm8k", ANCHOR, 3e-6), ("gsm8k", "llama_base", 1e-5), ("gsm8k", MODELS[1], 3e-6),
      ("math", ANCHOR, 3e-6), ("math", MODELS[1], 3e-6))
check_space = prev.check_space


def registered(arm):
    for model in MODELS:
        for rate in (3e-6, 1e-6):
            for shape in SHAPES.values():
                yield arm("m2", model, "math", *shape, lr=rate)
    for task, model, rate in E2:
        for e in (4, 8):
            yield arm("e2", model, task, 512, 1, e, lr=rate)


def seed_for(a):
    return 29 if a.group == "m2" else 17


def disposition(a, seed):
    if a not in registered(type(a)) or seed != seed_for(a):
        raise ValueError("Unregistered Addendum 8 numeric arm or seed")
    return "train"


def samples(a):
    return False


def source_arm(a):
    return replace(a, e=2) if a.group == "e2" else a


def recipe_key(a):
    return a.task + "/" + prev.recipe_key(source_arm(a))


def recipe_source(a):
    return read(REVIEW_A / "SOURCES.json")["training_recipes"][recipe_key(a)]


def historical(a, seed):
    disposition(a, seed)
    return None


def validate_greedy(a, seed, packet, base_config, raw, science):
    disposition(a, seed)
    hashes = prev.m1.HASHES if a.task == "math" else prev.data.HASHES[a.task]
    return prev.prior.validate_greedy(a, seed, packet, base_config, raw, science, lookup=historical, hashes=hashes)


def check_condition(a, references, runs, base_config, raw, science):
    disposition(a, seed_for(a))
