"""Addendum 8 LogiQA cells, P-only continuation gate and per-arm second seeds."""
from collections import Counter
from dataclasses import replace

from . import a11_b4 as b4, a11_logiqa as b3
from .a11_addendum8 import PROTOCOL
from .evaluation import sha256_file

REVIEW = b3.REPORT / "amendment11_addendum8_review_b_v1"
RATES = (3e-6, 1e-5, 3e-5)
EPOCHS = {"E4": ("A11_P512_K1_E4", "p512_k1"), "E8": ("A10_R8", "p512_k1")}


class Cell(b4.Cell):
    def __post_init__(self):
        if (self.device not in (0, 1) or self.attempt not in (1, 2) or self.eval_attempt not in (1, 2)
                or not ((self.arm in b4.MAIN and self.rate in RATES and self.seed in (17, 29))
                        or (self.arm in EPOCHS and self.rate == 1e-5 and self.seed == 17))):
            raise ValueError("Unregistered Addendum 8 LogiQA cell")

    @property
    def family(self):
        return "qwen" if self.arm in EPOCHS else "llama3"

    @property
    def block(self):
        if self.arm in EPOCHS:
            return "e2_logiqa"
        if self.seed == 29:
            return "l2_4"
        if self.rate == 1e-5 and self.arm in ("L", "P"):
            return "l2_1"
        return "l2_3" if self.rate == 3e-5 else "l2_2"

    @property
    def name(self):
        prefix = "e2_qwen_logiqa_" if self.arm in EPOCHS else "l2_llama3_logiqa_"
        return prefix + self.arm.lower() + "_lr" + format(self.rate, ".0e").replace("-", "m")

    @property
    def shape(self):
        return EPOCHS[self.arm] if self.arm in EPOCHS else b3.ARMS[self.arm]

    def recipe(self):
        model = b3.model_spec(self.family)
        cell, name = self.shape
        cfg = b3.training_config(model["repo"], model["revision"], self.family, name, "inputs", "checkpoint",
                                 self.seed, cell)
        return dict(cfg, cutoff_len=b3.TRAINING_CUTOFF, learning_rate=self.rate)

    def check(self):
        source = self.arm if self.family == "llama3" else "L"
        ref = b3.read(b4.REVIEW_B / "LOGIQA_SOURCES.json")[source]
        raw = b3.read(REVIEW / "DATA.json")
        cell, name = self.shape
        data = raw["files"][self.family][name]
        model = b3.model_spec(self.family)
        host = raw["models"][self.family]
        dose = b3.grid_dose(cell)
        if (raw["protocol"] != PROTOCOL or raw["prior_data_sha256"] != sha256_file(b4.REVIEW_B / "LOGIQA_DATA.json")
                or (raw["questions"], raw["evaluation_sha256"]) != (1572, ref["evaluation_sha256"])
                or data["sha256"] != ref["data_sha256"] or data["rows"] != dose["distinct_rows"]
                or data["length_report"]["over_training_cutoff"] or data["length_report"]["training_cutoff"] != 4352
                or (host["repo"], host["revision"], host["files_checked"]) != (
                    model["repo"], model["revision"], len(model["files"]))
                or host["manifest_sha256"] != sha256_file(
                    b3.REPORT / "c1" / (model["repo"].replace("/", "__") + "_FILES.json"))
                or (self.family == "llama3" and dose != ref["dose"])
                or (self.family == "qwen" and data["length_report"] != ref["length_report"])):
            raise ValueError("Student, private data, token length, dose or evaluation mismatch")
        old, cfg = ref["config"], self.recipe()
        diff = {k: {"reference": old[k], "requested": v} for k, v in cfg.items() if old[k] != v}
        expected = {"model_name_or_path", "model_revision", "template"} if self.family == "llama3" else {"num_train_epochs"}
        if self.seed == 29:
            expected.update(("seed", "data_seed"))
        if self.rate != 1e-5:
            expected.add("learning_rate")
        if old.keys() != cfg.keys() or diff.keys() != expected:
            raise ValueError("Unregistered differences from B3")
        return {**self.binding, "block": self.block, "conditional": self.block not in {"l2_1", "e2_logiqa"},
                "data": data, "dose": dose, "config": cfg, "actual_differences": diff,
                "reference": ref["archive"], "reference_sha256": ref["sha256"],
                "evaluation_sha256": raw["evaluation_sha256"], "questions": 1572, "draws": 1,
                "max_tokens": 4096, "temperature": 0, "engine_seed": 17, "seed_base": 17, "adam_sha256": b4.ADAPTER}

    def verify_result(self, science):
        super().verify_result(science)
        proof = b3.read(self.result_dir / "COMPLETE.json")
        if (proof["model"], proof["arm"], proof["mode"]) != (b3.MODELS[self.family], self.arm, "test"):
            raise ValueError("Unexpected LogiQA endpoint")


def registered():
    for arm in ("L", "P", "E4", "E8", "R"):
        yield Cell(arm, 1e-5, 17)
    for rate in (3e-6, 3e-5):
        for arm in b4.MAIN:
            yield Cell(arm, rate, 17)
    for arm in b4.MAIN:
        for rate in RATES:
            yield Cell(arm, rate, 29)


def gate(rows):
    """Only the 1e-5 P responses enter the four tests. All cutoffs are inclusive."""
    if len(rows) != 1572 or len({x["id"] for x in rows}) != 1572 or any(x["draw"] != 0 for x in rows):
        raise ValueError("Need 1,572 distinct greedy predictions")
    ended = [x for x in rows if x["recognition_category"] != "length_limit"]
    valid = [x for x in ended if x["recognition_category"] == "valid_box"]
    histogram = Counter(x["strict_prediction"] for x in valid)
    if set(histogram) - set("ABCD"):
        raise ValueError("Expected strict A–D choices")
    correct = sum(x["strict_prediction"] == x["gold"] for x in valid)
    n, f, v, peak = len(rows), len(ended), len(valid), max(histogram.values(), default=0)
    checks = {"finished_at_least_80pct": 5*f >= 4*n,
              "valid_among_finished_at_least_95pct": f > 0 and 20*v >= 19*f,
              "strict_at_least_30pct": 10*correct >= 3*n,
              "max_letter_among_valid_at_most_45pct": v > 0 and 20*peak <= 9*v}
    return {"arm": "P", "rate": 1e-5, "seed": 17, "questions": n, "finished": f, "valid": v,
            "strict_correct": correct, "valid_letters": {k: histogram[k] for k in "ABCD"},
            "checks": checks, "continue": all(checks.values())}


def second_rate(counts):
    if set(counts) != set(RATES) or any(type(n) is not int or not 0 <= n <= 1572 for n in counts.values()):
        raise ValueError("Need all three strict seed-17 counts")
    return min(counts, key=lambda r: (-counts[r], r))


def completed(arm, rate, science):
    candidates = [Cell(arm, rate, 17, 1, t, e) for t in (1, 2) for e in (1, 2)]
    result, = [c for c in candidates if (c.result_dir / "COMPLETE.json").is_file()
               and (c.result_dir / "TIMING.json").is_file() and b3.read(c.result_dir / "TIMING.json")["success"]]
    c = replace(result, device=b3.read(result.result_dir / "COMPLETE.json")["b4"]["physical_index"])
    c.verify_result(science)
    return c


def trigger(c, private, science):
    if c.block in ("l2_1", "e2_logiqa"):
        return
    p = completed("P", 1e-5, science)
    if not gate(b3.choice_rows(private, "llama3", "P", "test", p))["continue"]:
        raise ValueError("The L2-1 P gate did not pass")
    if c.seed == 29:
        counts = {r: sum(b3.outcomes(private, "llama3", c.arm, "test", completed(c.arm, r, science)).values())
                  for r in RATES}
        if c.rate != second_rate(counts):
            raise ValueError("Unselected L2-4 rate")
