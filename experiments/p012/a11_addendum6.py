"""Registered GSM8K cells, reuse rules and greedy evidence for Amendment 11 Addendum 6."""

from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import shutil
from zipfile import ZipFile

from . import a11_addendum6_data as data
from .a11_grid_data import checked, read
from .evaluation import sha256_file
from .local_b0 import ROOT, SOURCE

GROUPS = {"h3", "t1", "h4", "u1"}
ANCHOR = "llama_instruct"
OTHERS = ("llama_base", "qwen_instruct")
SHAPES = {"L": (512, 1, 2), "P": (4096, 1, 2), "K8": (512, 8, 2), "R": (512, 1, 16)}
SOLUTIONS = ((2048, 2, 2), (1024, 4, 2))
EPOCHS = ((2048, 1, 4), (1024, 1, 8))
H3_RATES = (1e-6, 3e-6, 1e-5)
H4_RATES = (*H3_RATES, 3e-5)
LOW, HIGH = 3e-7, 1e-4
REVIEW = Path("reports/p012_20261111/amendment11_addendum6_review_v1")


def registered(arm):
    for model in (ANCHOR, "qwen_instruct"):
        yield arm("u1", model, "gsm8k")
    for shape in SHAPES.values():
        for rate in (*H3_RATES, LOW):
            yield arm("h3", ANCHOR, "gsm8k", *shape, lr=rate)
        for model in OTHERS:
            for rate in (*H4_RATES, LOW, HIGH):
                yield arm("h4", model, "gsm8k", *shape, lr=rate)
    for shape in (*SOLUTIONS, *EPOCHS):
        for rate in ((3e-6, 1e-5) if shape in SOLUTIONS else (3e-6,)):
            yield arm("t1", ANCHOR, "gsm8k", *shape, lr=rate)


def secondary_seed(a):
    return (a.group == "h3" and a.model == ANCHOR and a.task == "gsm8k"
            and (a.p, a.k, a.e) in SHAPES.values() and a.lr in (*H3_RATES, LOW))


def disposition(a, seed):
    if a.group == "u1":
        return "untuned"
    if a.group == "h3" and seed == 17 and a.lr in (3e-6, 1e-5):
        return "retained_h1_h2"
    if (a.group == "h4" and a.model == "qwen_instruct" and a.lr == 1e-5
            and (a.p, a.k, a.e) in (SHAPES["L"], SHAPES["P"])):
        return "reuse_b0"
    if a.lr in (LOW, HIGH):
        return "conditional"
    return "train"


def samples(a):
    return (a.group == "u1" or secondary_seed(a)
            or (a.group == "t1" and a.lr == 3e-6 and (a.p, a.k, a.e) in (*SOLUTIONS, *EPOCHS)))


def expansion(group, counts):
    rates = (1e-6, 3e-6) if group == "h3" else H4_RATES
    if group not in ("h3", "h4") or set(counts) != set(rates):
        raise ValueError("Incomplete registered seed-17 greedy comparison")
    if any(type(n) is not int or not 0 <= n <= 1319 for n in counts.values()):
        raise ValueError("Expected correct counts on all 1,319 GSM8K questions")
    best = [r for r in rates if counts[r] == max(counts.values())]
    if best == [1e-6]:
        return LOW
    if group == "h4" and best == [3e-5]:
        return HIGH
    return None


def key(a, seed):
    return f"{a.name}_s{seed}"


def recipe_key(a):
    return f"{a.model}/p{a.p}_k{a.k}_e{a.e}"


def recipe_source(a):
    return read(REVIEW / "SOURCES.json")["training_recipes"][recipe_key(a)]


def historical(a, seed):
    return read(REVIEW / "SOURCES.json")["greedy"].get(key(a, seed))


def greedy_packet(a, seed, references, runs, attempt=None, eval_attempt=None, *, lookup=historical):
    old = lookup(a, seed)
    if old:
        return checked(references / old["archive"], old["sha256"])
    train_version = "[12]" if attempt is None else str(attempt)
    eval_version = "[12]" if eval_attempt is None else str(eval_attempt)
    matches = list(runs.glob(f"a11_{key(a, seed)}_v{train_version}_greedy_v{eval_version}/evidence.zip"))
    if len(matches) != 1:
        raise ValueError(f"Need exactly one completed greedy packet for {key(a, seed)}")
    return matches[0]


def validate_greedy(a, seed, packet, base_config, raw, science, *, lookup=historical, hashes=data.HASHES):
    """Bind a sampled request or boundary decision to its exact, fully scored greedy predecessor."""
    questions = 5000 if a.task == "math" else 1319
    old = lookup(a, seed)
    if old and sha256_file(packet) != old["sha256"]:
        raise ValueError("Historical greedy archive differs from the reviewed bytes")
    with ZipFile(packet) as z:
        generation = json.loads(z.read("evaluation/generation/MANIFEST.json"))
        cfg = generation["config"]
        if (generation["input_rows"] != questions or generation["input_sha256"] != sha256(raw).hexdigest()
                or z.read("evaluation/inputs.jsonl") != raw
                or generation["chat_template_sha256"] != sha256_file(SOURCE / "templates" / (a.family + ".jinja"))):
            raise ValueError("Greedy test bytes, order or template differ")
        identity = {"model", "training_run_id", "checkpoint_manifest_sha256", "chat_template_file"}
        if ({k: v for k, v in cfg.items() if k not in identity}
                != {k: v for k, v in base_config.items() if k not in identity}):
            raise ValueError("Greedy source differs from the main-grid generation configuration")
        members = {"evaluation/inputs.jsonl": generation["input_sha256"]}
        if a.p:
            tr = json.loads(z.read("training/MANIFEST.json"))
            conf = tr["config"]
            if (conf["seed"], conf["data_seed"], conf["learning_rate"], conf["num_train_epochs"],
                    tr["model"]["repo"], tr["model"]["revision"], tr["dataset"]["sha256"]) != (
                    seed, seed, a.lr, a.e, base_config["model"], cfg["revision"], hashes[a.p, a.k]):
                raise ValueError("Greedy training seed, learning rate, allocation or snapshot differs")
            members["training/MANIFEST.json"] = sha256(z.read("training/MANIFEST.json")).hexdigest()
            manifest = sha256(z.read("training/CHECKPOINT_FILES.json")).hexdigest()
            if (cfg["training_run_id"] != tr["run_id"] or cfg["checkpoint_manifest_sha256"] != manifest
                    or cfg["model"] != str(ROOT / "training" / tr["run_id"] / "checkpoint")):
                raise ValueError("Greedy checkpoint does not match its training manifest")
            dose = tr["dose"]
            if (dose["parents"], dose["paths_per_parent"], dose["expected_updates"]) != (a.p, a.k, a.p*a.k*a.e//8):
                raise ValueError("Training shape or optimizer update count differs")
            if not old and tr["run_id"] not in {f"a11_{key(a, seed)}_v{v}" for v in (1, 2)}:
                raise ValueError("Fresh checkpoint belongs to another arm or attempt")
            if not old and tr["code_commit"] != science:
                raise ValueError("Fresh training and evaluation must use the same scientific checkout")
            if not old:
                from .a11_grid import arm_recipe, model_spec
                if conf != arm_recipe(a, model_spec(a), seed)[1]:
                    raise ValueError("Fresh checkpoint training recipe differs")
            if sha256(z.read("training/inputs/examples.jsonl")).hexdigest() != tr["dataset"]["sha256"]:
                raise ValueError("Greedy archive contains a different training file")
        elif (cfg["model"] != base_config["model"] or cfg["training_run_id"] is not None
                or cfg["checkpoint_manifest_sha256"] is not None or "training/MANIFEST.json" in z.namelist()):
            raise ValueError("Untuned greedy evidence must use the registered Hub snapshot")
        result = json.loads(z.read("RESULTS.json"))
        if not old and (result.get("arm") != a.name or generation["code_commit"] != science
                        or result["git"] != {"P012_CODE_COMMIT": science, "git_head": science, "git_status_porcelain": ""}):
            raise ValueError("Fresh greedy archive has an unexpected arm or scientific checkout")
        scoring = json.loads(z.read("scores/MANIFEST.json"))
        labels = z.read("scores/labels.jsonl")
        with z.open("evaluation/generation/raw.jsonl") as stream:
            digest = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != scoring["raw_sha256"]:
            raise ValueError("Greedy raw responses differ from the scoring manifest")
        if (sha256(labels).hexdigest() != scoring["labels_sha256"] or scoring["input_sha256"] != generation["input_sha256"]
                or sha256(z.read("evaluation/generation/MANIFEST.json")).hexdigest() != scoring["generation_manifest_sha256"]):
            raise ValueError("Greedy scoring evidence differs")
        ids = [json.loads(line)["id"] for line in raw.splitlines()]
        verdicts = [json.loads(line) for line in labels.splitlines()]
        if (len(verdicts) != questions or len(set(ids)) != questions or {r["id"] for r in verdicts} != set(ids)
                or any(type(r["correct"]) is not bool or r["draw"] != 0 for r in verdicts)):
            raise ValueError("Incomplete or invalid greedy labels")
        count = sum(r["correct"] for r in verdicts)
        summary = json.loads(z.read("scores/SUMMARY.json"))
        if summary["accuracy"] != count / len(ids):
            raise ValueError("Greedy accuracy differs from original labels")
    return count, {"archive_sha256": sha256_file(packet), "members_sha256": members, "greedy_config": cfg,
                   "training_run_id": cfg["training_run_id"], "checkpoint_manifest_sha256": cfg["checkpoint_manifest_sha256"],
                   "template_sha256": generation["chat_template_sha256"], "questions": len(ids), "draws": 1 if a.task == "math" else 8}


def check_condition(a, references, runs, base_config, raw, science):
    if a.lr not in (LOW, HIGH):
        return
    rates = (1e-6, 3e-6) if a.group == "h3" else H4_RATES
    counts = {}
    for rate in rates:
        ref = replace(a, lr=rate)
        packet = greedy_packet(ref, 17, references, runs)
        counts[rate], _ = validate_greedy(ref, 17, packet, base_config, raw, science)
    if expansion(a.group, counts) != a.lr:
        raise ValueError("Seed-17 greedy scores do not open this boundary rate")


def check_space(model, training, runs):
    required = 7 * 2**30 if model == "qwen_instruct" else 11 * 2**29
    eval_bytes = 2 * 2**30
    if training.stat().st_dev == runs.stat().st_dev:
        required += eval_bytes
    train_free, eval_free = shutil.disk_usage(training).free, shutil.disk_usage(runs).free
    if train_free < required or eval_free < eval_bytes:
        raise ValueError(f"Insufficient space (free/required bytes): training {train_free}/{required}, "
                         f"evaluation {eval_free}/{eval_bytes}")
    return {"training_free_bytes": train_free, "training_required_bytes": required,
            "evaluation_free_bytes": eval_free, "evaluation_required_bytes": eval_bytes}
