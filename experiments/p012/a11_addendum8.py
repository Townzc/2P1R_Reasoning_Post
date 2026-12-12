"""Addendum 8 numeric allowlist and bindings to the original recipes."""
from dataclasses import replace

from . import a11_addendum7 as prev, a11_s5 as s5
from .a11_grid_data import read

PROTOCOL = "9a5e80486c38bc9c796adfd2612bea408f902f61"
REVIEW_A = prev.REPORT / "amendment11_addendum8_review_a_v1"
REVIEW_C = s5.REVIEW
GROUPS = {"m2", "e2", "s5"}
SHAPES, ANCHOR, key, smoke = prev.SHAPES, prev.ANCHOR, prev.key, prev.smoke
MODELS = (ANCHOR, "qwen_instruct")
RATES = (1e-6, 3e-6)
E2 = (("gsm8k", ANCHOR, 3e-6), ("gsm8k", "llama_base", 1e-5), ("gsm8k", MODELS[1], 3e-6),
      ("math", ANCHOR, 3e-6), ("math", MODELS[1], 3e-6))
check_space = s5.check_space


def registered(arm):
    for model in MODELS:
        for rate in (3e-6, 1e-6):
            for shape in SHAPES.values():
                yield arm("m2", model, "math", *shape, lr=rate)
    for task, model, rate in E2:
        for e in (4, 8):
            yield arm("e2", model, task, 512, 1, e, lr=rate)
    yield from s5.registered(arm)


def seed_for(a):
    return 29 if a.group == "m2" else 17


def disposition(a, seed):
    if a not in registered(type(a)) or seed != seed_for(a):
        raise ValueError("Unregistered Addendum 8 numeric arm or seed")
    if a.group == "s5":
        if not a.p:
            return "untuned"
        if a.lr == s5.EXTRA[a.model] or (a.model == s5.LARGE and a.lr == 1e-5):
            return "conditional"
    return "train"


def samples(a):
    return a.group == "s5" and bool(a.p) and a in s5.registered(type(a))


def source_arm(a):
    if a.group == "s5":
        return replace(a, model="qwen_instruct")
    return replace(a, e=2) if a.group == "e2" else a


def recipe_key(a):
    return a.task + "/" + prev.recipe_key(a if a.group == "s5" else source_arm(a))


def recipe_source(a):
    root = REVIEW_C if a.group == "s5" else REVIEW_A
    return read(root / "SOURCES.json")["training_recipes"][recipe_key(a)]


def historical(a, seed):
    disposition(a, seed)
    return None


def greedy_packet(a, seed, references, runs, attempt=None):
    return prev.prior.greedy_packet(a, seed, references, runs, attempt=attempt, lookup=historical)


def validate_greedy(a, seed, packet, base_config, raw, science):
    disposition(a, seed)
    hashes = prev.m1.HASHES if a.task == "math" else prev.data.HASHES[a.task]
    return prev.prior.validate_greedy(a, seed, packet, base_config, raw, science, lookup=historical, hashes=hashes)


def check_condition(a, references, runs, base_config, raw, science):
    disposition(a, seed_for(a))
    if a.group == "s5":
        from . import a11_addendum8
        s5.gate(a, references, runs, base_config, raw, science, a11_addendum8)
