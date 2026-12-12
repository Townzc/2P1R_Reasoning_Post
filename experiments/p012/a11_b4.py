"""B4 cell identities, exact B3 training inputs, and seed-29 admission from strict scores."""
from dataclasses import dataclass, replace
import json
import os
from pathlib import Path
import sys

from . import a11_logiqa as b3
from .a11_addendum7 import REVIEW_B, check_space
from .local_b0 import ROOT
from .evaluation import sha256_file

B3_RATE = 1e-5
NEW = (3e-6, 1e-6, 3e-5)
MAIN = ("L", "P", "R")
ADAPTER = "0f4a912c33a0e2c503d708e2e32e3a23a6aa7c383a963020636f62cbb02960d5"


@dataclass(frozen=True)
class Cell:
    arm: str
    rate: float
    seed: int
    device: int = 1
    attempt: int = 1
    eval_attempt: int = 1

    def __post_init__(self):
        if (self.seed not in (17, 29) or self.rate not in NEW or self.device not in (0, 1)
                or self.attempt not in (1, 2) or self.eval_attempt not in (1, 2)
                or not (self.arm in MAIN or (self.arm == "S4" and self.seed == 17 and self.rate in NEW[:2]))):
            raise ValueError("Unregistered B4 cell")

    @property
    def family(self):
        return "qwen"

    @property
    def block(self):
        if self.seed == 29:
            return "b4_4"
        if self.arm == "S4":
            return "b4_2"
        return "b4_3" if self.rate == 3e-5 else "b4_1"

    @property
    def name(self):
        return "b4_qwen_" + self.arm.lower() + "_lr" + format(self.rate, ".0e").replace("-", "m")

    @property
    def train_dir(self):
        return ROOT / "training" / f"a11_{self.name}_s{self.seed}_v{self.attempt}"

    @property
    def result_dir(self):
        return ROOT / "runs" / f"{self.train_dir.name}_greedy_v{self.eval_attempt}"

    @property
    def binding(self):
        return {"arm": self.arm, "learning_rate": self.rate, "training_seed": self.seed,
                "training_run_id": self.train_dir.name, "physical_index": self.device}

    def recipe(self):
        model = b3.model_spec("qwen")
        cell, name = b3.ARMS[self.arm]
        cfg = b3.training_config(model["repo"], model["revision"], "qwen", name, "inputs", "checkpoint", self.seed, cell)
        cfg.update(cutoff_len=b3.TRAINING_CUTOFF, learning_rate=self.rate)
        return cfg

    def check(self):
        ref = b3.read(REVIEW_B / "LOGIQA_SOURCES.json")[self.arm]
        data = b3.read(REVIEW_B / "LOGIQA_DATA.json")
        cell, name = b3.ARMS[self.arm]
        native = data["files"][name]
        if (native["sha256"] != ref["data_sha256"] or native["length_report"] != ref["length_report"]
                or data["references"][self.arm]["training_manifest_sha256"] != ref["training_manifest_sha256"]
                or data["evaluation_sha256"] != ref["evaluation_sha256"]
                or b3.grid_dose(cell) != ref["dose"] or native["rows"] != ref["dose"]["distinct_rows"]):
            raise ValueError("Native input, dose or reference differs from B3")
        old, config = ref["config"], self.recipe()
        changes = {k: {"reference": old[k], "requested": v} for k, v in config.items() if old[k] != v}
        expected = {"learning_rate"} | ({"seed", "data_seed"} if self.seed == 29 else set())
        if old.keys() != config.keys() or changes.keys() != expected:
            raise ValueError("Unregistered B3 training difference")
        return {**self.binding, "block": self.block, "conditional": self.seed == 29,
                "data": native, "dose": ref["dose"], "config": config, "actual_differences": changes,
                "reference": ref["archive"], "reference_sha256": ref["sha256"],
                "evaluation_sha256": data["evaluation_sha256"], "questions": 1572, "draws": 1,
                "max_tokens": 4096, "temperature": 0, "engine_seed": 17, "seed_base": 17, "adam_sha256": ADAPTER}

    def verify_training(self, science):
        manifest = b3.read(self.train_dir / "MANIFEST.json")
        cfg = self.recipe()
        effective = dict(cfg, dataset_dir=str(self.train_dir / "inputs"), output_dir=str(self.train_dir / "checkpoint"))
        row = self.check()
        if (manifest["config"] != cfg or manifest["effective_config"] != effective
                or manifest["run_id"] != self.train_dir.name or manifest["code_commit"] != science
                or manifest["dataset"]["sha256"] != row["data"]["sha256"] or manifest["dose"] != row["dose"]
                or manifest["length_report"] != row["data"]["length_report"] or manifest["model"] != b3.model_spec(self.family)
                or sha256_file(self.train_dir / "inputs/examples.jsonl") != row["data"]["sha256"]):
            raise ValueError("B4 checkpoint recipe, data, dose or identity differs")

    def verify_result(self, science):
        self.verify_training(science)
        proof = b3.read(self.result_dir / "COMPLETE.json")
        if (proof["code_commit"] != science or proof["b4"] != self.binding
                or (proof["questions"], proof["draws"], proof["max_tokens"], proof["seed_base"]) != (1572, 1, 4096, 17)
                or proof["input_sha256"] != self.check()["evaluation_sha256"]
                or proof["checkpoint_manifest_sha256"] != sha256_file(self.train_dir / "CHECKPOINT_FILES.json")):
            raise ValueError("B4 greedy evaluation binding differs")


def registered():
    for rate in NEW[:2]:
        for arm in MAIN:
            yield Cell(arm, rate, 17)
    for rate in NEW[:2]:
        yield Cell("S4", rate, 17)
    for arm in MAIN:
        yield Cell(arm, 3e-5, 17)
    for arm in MAIN:
        for rate in NEW:
            yield Cell(arm, rate, 29)


def second_rate(counts):
    if set(counts) != {B3_RATE, *NEW} or any(type(v) is not int or not 0 <= v <= 1572 for v in counts.values()):
        raise ValueError("Require four strict seed-17 counts")
    best = min(counts, key=lambda r: (-counts[r], r))
    return best if best != B3_RATE else None


def trigger(cell, private, science):
    if cell.seed == 17:
        return
    old = b3.read(REVIEW_B / "LOGIQA_SOURCES.json")[cell.arm]
    baseline = b3.result_dir("qwen", cell.arm, "test")
    if sha256_file(baseline / "raw.jsonl") != old["private_raw_sha256"]:
        raise ValueError("Original B3 raw evidence changed")
    counts = {B3_RATE: sum(b3.outcomes(private, "qwen", cell.arm, "test").values())}
    if counts[B3_RATE] != old["strict_correct"]:
        raise ValueError("Original B3 strict count differs")
    for rate in NEW:
        candidates = [Cell(cell.arm, rate, 17, 1, t, e) for t in (1, 2) for e in (1, 2)]
        done, = [c for c in candidates if (c.result_dir / "COMPLETE.json").is_file()
                 and (c.result_dir / "TIMING.json").is_file() and b3.read(c.result_dir / "TIMING.json")["success"]]
        route = b3.read(done.result_dir / "COMPLETE.json")["b4"]["physical_index"]
        done = replace(done, device=route)
        done.verify_result(science)
        counts[rate] = sum(b3.outcomes(private, "qwen", cell.arm, "test", done).values())
    if second_rate(counts) != cell.rate:
        raise ValueError("This B4-4 rate was not selected")


def dispatch(args):
    factory, admission = Cell, trigger
    if getattr(args, "addendum8", False):
        from . import a11_l2
        factory, admission = a11_l2.Cell, a11_l2.trigger
    c = factory(args.arm, args.learning_rate, args.training_seed, args.device, args.attempt, args.eval_attempt)
    if args.family != c.family or args.mode != "test" or args.phase not in {"check", "train", "infer", "worker"}:
        raise ValueError("Unregistered LogiQA student, phase or evaluation")
    if args.phase == "check":
        print(json.dumps(c.check()))
        return
    from operations.p012.a11_addendum7_exec import verify_device
    from operations.p012.a11_gpu_exec import checkout
    science = checkout(Path.cwd(), "P012_CODE_COMMIT")
    verify_device(c.device)
    admission(c, args.private, science)
    if args.phase == "worker":
        if os.environ.get("CUDA_VISIBLE_DEVICES") != str(c.device):
            raise ValueError("Evaluation worker sees the wrong device")
        c.verify_training(science)
        b3.generate(args.private, c.family, c.arm, "test", c)
        return
    if args.phase == "train":
        if os.environ.get("P012_B4_ADAPTER") != ADAPTER:
            raise ValueError("Use the B3 AdamW adapter entry")
        if c.attempt == 2:
            first = replace(c, attempt=1).train_dir
            if not first.is_dir() or (first / "STATUS.json").exists() and b3.read(first / "STATUS.json")["success"]:
                raise ValueError("No unsuccessful first training attempt")
        check_space("qwen_instruct" if c.family == "qwen" else "llama_instruct", ROOT / "training", ROOT / "runs")
        b3.full_sft(args.private, c.family, c.arm, c)
        c.verify_training(science)
    else:
        if os.environ.get("P012_TRANSPORT_COMMIT") != science:
            raise ValueError("Use the UUID-checked generation transport")
        if c.eval_attempt == 2:
            first = replace(c, eval_attempt=1).result_dir
            if not first.is_dir() or (first / "COMPLETE.json").exists():
                raise ValueError("No unsuccessful first evaluation attempt")
        c.verify_training(science)
        c.result_dir.mkdir(parents=True, exist_ok=False)
        b3.launch(c.result_dir, "evaluation", [sys.executable, "-m", "experiments.p012.a11_logiqa",
                  "worker", *sys.argv[2:]], c.device, f"GPU-{c.device + 1}")
        c.verify_result(science)
