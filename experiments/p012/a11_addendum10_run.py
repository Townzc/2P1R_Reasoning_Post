"""S1 and S2 adapters for the frozen full-SFT and OMI-2 recipes.

The worker is invoked by the single-device queue under a block admission.
Only the single requested inference split is opened. S2 test jobs
require a complete validation decision for the three registered rates.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from decimal import Decimal
from hashlib import sha256
from importlib import metadata
import json
import math
from pathlib import Path
import re
import time

from . import a11_addendum9 as tr, a11_addendum9_eval as c1, a11_grid as grid
from .checkpoints import verify_checkpoint
from .evaluation import (EvalConfig, execution_commit, extract_answer, render_prompt_tokens,
                         sha256_file, termination_tokens)
from .local_b0 import save, verify_versions
from .scoring import score_generation
from .training_config import training_config

ROOT = tr.ROOT / "a10"
REVIEW = tr.REPORT / "amendment11_addendum10_review_v1"
REQUESTS = REVIEW / "REQUESTS.json"
REQUESTS_SHA = "53a6a6cbb5f176d800c25d3bd438349ca84def2a24a34b9d0c963ff87a780c75"
AMENDMENT = "27effac9ae6d74ac5d65e482621fa743a0519352"
ENDPOINTS_SHA = "bcbc248f9f546d897891bde7c53a2ec949465e4436329292f86c64432681ee5f"
BLOCKS = ("S1", "S2")
RATES = (1e-6, 3e-6, 1e-5)
FIELDS = ("block", "model", "task", "draw", "n", "epochs", "lr", "solution", "seed", "run_id")
ACTIONS = ("train", "validation", "test")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def coordinates(req):
    return {k: req[k] for k in FIELDS}


def group(req):
    return tuple(req[k] for k in ("block", "model", "task", "draw", "n", "epochs", "solution"))


def expected_groups():
    pairs = [("llama_instruct", "math"), ("qwen_instruct", "math"), ("llama_base", "gsm8k")]
    for model, task in pairs:
        for n in (16, 32, 64, 128):
            yield "S1", model, task, None, n, 16, "main"
    for draw in tr.DRAWS:
        for n, epochs in ((32, 2), (32, 16), (256, 2)):
            yield "S2", "llama_instruct", "math", draw, n, epochs, "main"


def requests():
    from .a11_addendum10_data import registered as load_registered
    registered = load_registered()
    checks = tr.read(REVIEW / "DATA_CHECKS.json")
    require(sha256_file(REQUESTS) == checks["requests_sha256"] == REQUESTS_SHA and checks["amendment"] == AMENDMENT,
            "Training registration changed")
    expected = {(g, lr) for g in expected_groups() for lr in ((1e-5,) if g[0] == "S1" else RATES)}
    require(len(registered) == len(expected) == len({r["run_id"] for r in registered}) == 39
            and {(group(r), r["lr"]) for r in registered} == expected, "Changed Addendum 10 grid")
    for req in registered:
        require(re.fullmatch("[a-z0-9_]+", req["run_id"]) and req["seed"] == 17
                and req["steps"] * 8 == req["n"] * req["epochs"]
                and re.fullmatch("[0-9a-f]{64}", req["data_sha256"])
                and re.fullmatch(r"data/[A-Za-z0-9_/]+\.jsonl", req["data_file"]),
                "Invalid Addendum 10 request")
        require((req["first_loss"] is not None) == (req["block"] == "S1")
                and (req["first_loss_sha256"] is not None) == (req["block"] == "S1"),
                "Incorrect first-step reference")
    return registered


def model_for(req):
    arm = grid.Arm("p1", req["model"], req["task"])
    model = grid.model_spec(arm)
    config = training_config(model["repo"], model["revision"], model["family"],
                             "trainrows", "inputs", "checkpoint", 17, "L")
    config.update(num_train_epochs=req["epochs"], learning_rate=req["lr"])
    require(req["config"] == config and req["family"] == model["family"]
            and req["model_revision"] == model["revision"], "Unregistered training recipe")
    return model


def run_name(req, attempt):
    require(attempt in (1, 2), "Only one infrastructure retry is registered")
    return req["run_id"] + ("" if attempt == 1 else "_retry")


def path_for(root, req, phase, attempt):
    require(phase in ACTIONS, "Unknown Addendum 10 phase")
    name = run_name(req, attempt)
    if phase == "train":
        return root.parent / "training" / "a10" / name
    return root / "jobs" / req["run_id"] / (phase + str(attempt))


def successful(root, req, phase):
    paths = [path_for(root, req, phase, a) for a in (1, 2)]
    done = [p for p in paths if (p / "DONE.json").is_file()]
    require(len(done) == 1, "Missing or duplicated successful phase")
    return done[0]


def first_step(req, value):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0, "Invalid initial loss")
    ref = req["first_loss"]
    if ref is not None:
        require(abs(Decimal(str(value)) - Decimal(str(ref))) <= tr.TOLERANCE,
                "Historical first loss mismatch")
    return dict(observed=value, reference=ref, reference_state_sha256=req["first_loss_sha256"],
                tolerance=float(tr.TOLERANCE), passed=True if ref is not None else None)


def stage_inputs(root, req):
    path = root / req["data_file"]
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == req["data_sha256"], "Training bytes changed")
    rows = [json.loads(x) for x in raw.splitlines()]
    require(len(rows) == req["n"] and all(all(isinstance(r.get(k), str) and r[k].strip()
            for k in ("problem", "solution")) for r in rows), "Invalid native training rows")
    return raw, rows


def train(root, req, work):
    tr.enable_determinism()
    from huggingface_hub import snapshot_download
    from llamafactory.extras.misc import get_device_count, use_ray
    from llamafactory.train.tuner import run_exp
    from transformers import TrainerCallback

    verify_versions(tr.VERSIONS)
    origin = json.loads(metadata.distribution("llamafactory").read_text("direct_url.json"))
    require(origin["vcs_info"]["commit_id"] == tr.LI_COMMIT and get_device_count() == 1 and not use_ray(),
            "Expected the frozen one-device training environment")
    model = model_for(req)
    snapshot = Path(snapshot_download(model["repo"], revision=model["revision"],
                                      cache_dir="/p012/hf", local_files_only=True))
    for file in model["files"]:
        path = snapshot / file["path"]
        require(path.stat().st_size == file["bytes"] and sha256_file(path) == file["sha256"],
                "Initial asset hash mismatch")
    raw, rows = stage_inputs(root, req)
    encode = grid.lengths_and_encoder(grid.Arm("p1", req["model"], req["task"]), model)
    lengths = [encode(r)[0] for r in rows]
    require(0 < min(lengths) and max(lengths) <= req["config"]["cutoff_len"], "Refusing truncation")
    inputs = work / "inputs"
    inputs.mkdir()
    (inputs / "examples.jsonl").write_bytes(raw)
    save(inputs / "dataset_info.json", {"trainrows": {"file_name": "examples.jsonl",
         "columns": {"prompt": "problem", "response": "solution"}}})
    cfg = dict(req["config"], dataset_dir=str(inputs), output_dir=str(work / "checkpoint"))
    save(work / "MANIFEST.json", dict(run_id=work.name, request=req, model=model, code_commit=execution_commit(),
         requests_sha256=sha256_file(REQUESTS), source_sha256=sha256_file(Path(__file__)),
         versions=tr.VERSIONS, llamafactory_commit=tr.LI_COMMIT, deterministic_env=tr.DETERMINISTIC_ENV,
         maximum_full_tokens=max(lengths), sum_full_tokens=sum(lengths), intermediate_steps=[]))

    class Observe(TrainerCallback):
        def on_train_begin(self, args, state, control, **kwargs):
            require(state.max_steps == req["steps"] and state.global_step == 0, "Unexpected optimizer schedule")

        def on_log(self, args, state, control, logs=None, **kwargs):
            if not logs or "loss" not in logs:
                return
            try:
                require(math.isfinite(logs["loss"]), "Nonfinite training loss")
                if state.global_step == 1:
                    save(work / "SMOKE.json", first_step(req, logs["loss"]))
            except ValueError:
                save(work / "SCIENTIFIC_FAILURE.json", {"step": state.global_step})
                raise

    run_exp(args=cfg, callbacks=[Observe()])
    ckpt = work / "checkpoint"
    state = tr.read(ckpt / "trainer_state.json")
    curve = tr.losses(state, req["steps"])
    require(all(math.isfinite(v) for v in curve) and state["max_steps"] == req["steps"]
            and tr.read(work / "SMOKE.json") == first_step(req, curve[0]), "Incomplete training evidence")
    save(work / "CHECKPOINT_FILES.json", tr.inventory(ckpt))
    save(work / "STATUS.json", dict(run_id=work.name, success=True))


def endpoint(req, phase):
    require(phase == "test" or phase == "validation" and req["block"] != "S1", "Unregistered split")
    # Llama base uses the same frozen OMI-2 greedy configuration, including
    # the llama3 training template. Bind the actual base model and revision.
    key = ("llama_instruct" if req["model"] == "llama_base" else req["model"]) + "_" + req["task"]
    spec = tr.read(grid.checked(c1.REVIEW / "ENDPOINTS.json", ENDPOINTS_SHA))[key]
    model = model_for(req)
    cfg = replace(EvalConfig(**spec["greedy_config"]), model=model["repo"], revision=model["revision"])
    cfg.validate()
    require(sha256_file(Path(cfg.chat_template_file)) == spec["template_sha256"]
            and cfg.template_family == model["family"] and cfg.task == req["task"]
            and (cfg.n, cfg.max_tokens, cfg.max_model_len, cfg.temperature, cfg.seed, cfg.protocol)
            == (1, 4096, 8192, 0, 17, "omi2"), "Changed OMI-2 endpoint")
    if phase == "test":
        return cfg, "test.jsonl", c1.COUNTS[req["task"]], spec["test_sha256"]
    data = tr.read(grid.checked(tr.DATA, tr.DATA_SHA))["tasks"][req["task"]]["holdout500"]
    return cfg, "holdout500.jsonl", 500, data["sha256"]


def decision(candidates, counts):
    """For early elimination use the observed prefix. Test requires all three."""
    ordered = sorted(candidates, key=lambda r: r["lr"])
    require(ordered and len({group(r) for r in ordered}) == 1 and ordered[0]["block"] != "S1"
            and tuple(r["lr"] for r in ordered) == RATES[:len(ordered)]
            and set(counts) == {r["run_id"] for r in ordered}
            and all(type(v) is int and 0 <= v <= 500 for v in counts.values()), "Invalid validation prefix")
    winner = min(ordered, key=lambda r: (-counts[r["run_id"]], r["lr"]))
    return dict(winner=winner["run_id"], counts=counts, complete=len(ordered) == 3)


def authorize_test(root, req):
    if req["block"] == "S1":
        return
    candidates = [r for r in requests() if group(r) == group(req)]
    counts = {r["run_id"]: tr.read(successful(root, r, "validation") / "RESULT.json")["val_correct"]
              for r in candidates}
    proof = decision(candidates, counts)
    require(proof["complete"] and proof["winner"] == req["run_id"] and proof ==
            tr.read(root / "jobs" / req["run_id"] / "SELECTION.json"), "Test is not the validation winner")


def generate(root, req, phase, out):
    from transformers import GenerationConfig
    from vllm import LLM, SamplingParams

    versions = verify_versions(grid.EVAL_VERSIONS)
    if phase == "test":
        authorize_test(root, req)
    cfg, filename, count, digest = endpoint(req, phase)
    source = root.parent / "data" / req["task"] / filename
    raw = source.read_bytes()
    require(sha256(raw).hexdigest() == digest, "Evaluation bytes changed")
    rows = [json.loads(l) for l in raw.splitlines()]
    require(len(rows) == len({r["id"] for r in rows}) == count and cfg.batch_size >= count,
            "Incomplete evaluation split")
    work = successful(root, req, "train")
    require(tr.read(work / "MANIFEST.json")["request"] == req, "Wrong training request")
    weights = work / "checkpoint"
    binding = sha256_file(work / "CHECKPOINT_FILES.json")
    verified = verify_checkpoint(str(weights), work.name, binding, work.parent)
    require((verified["initialization_repo"], verified["initialization_revision"]) == (cfg.model, cfg.revision),
            "Unrecognized initialization")
    start = time.monotonic()
    engine = LLM(model=str(weights), revision=None, tokenizer_revision=None, dtype=cfg.dtype,
                 generation_config="vllm", max_model_len=cfg.max_model_len, trust_remote_code=False,
                 gpu_memory_utilization=0.85, seed=cfg.seed)
    tokenizer = engine.get_tokenizer()
    tokenizer.chat_template = Path(cfg.chat_template_file).read_text()
    termination = termination_tokens(tokenizer, GenerationConfig.from_pretrained(str(weights)).eos_token_id,
                                     cfg.template_family)
    prompts = [{"prompt_token_ids": render_prompt_tokens(row, tokenizer, cfg)} for row in rows]
    require(all(len(p["prompt_token_ids"]) + cfg.max_tokens <= cfg.max_model_len for p in prompts),
            "Refusing generation truncation")
    gen = out / "generation"
    gen.mkdir()
    (out / "inputs.jsonl").write_bytes(raw)
    save(gen / "MANIFEST.json", dict(config=dict(asdict(cfg), training_run_id=work.name,
         checkpoint_manifest_sha256=binding), code_commit=execution_commit(), phase=phase,
         input_sha256=digest, input_rows=count, versions=versions, source_sha256=sha256_file(Path(__file__)),
         checkpoint_verification=verified, chat_template_sha256=sha256_file(Path(cfg.chat_template_file)),
         model_load_seconds=time.monotonic() - start, **termination))
    c1.greedy(cfg, rows, prompts, engine, SamplingParams, termination, gen)
    save(gen / "GENERATION_COMPLETE.json", dict(requests=count, draws=count,
         elapsed_seconds=time.monotonic() - start, raw_sha256=sha256_file(gen / "raw.jsonl")))


def metrics(phase, rows, raw, labels):
    greedy, boxed = {}, {}
    for inp, generation, label in zip(rows, raw, labels, strict=True):
        key = inp["id"]
        answer = extract_answer(generation["text"], "omi2")
        require(key == label["id"] == generation["id"] and key not in greedy
                and generation["draw"] == label["draw"] == 0 and type(label["correct"]) is bool
                and answer == label["answer"], "Raw and scored answers differ")
        greedy[key] = int(label["correct"])
        boxed[key] = int(answer is not None)
    if phase == "validation":
        return dict(val_correct=sum(greedy.values()))
    return dict(greedy=greedy, boxed=boxed)


def score(out, phase):
    gen, scores = out / "generation", out / "scores"
    summary = score_generation(out / "inputs.jsonl", gen, scores)
    with (out / "inputs.jsonl").open() as inp, (gen / "raw.jsonl").open() as raw, (scores / "labels.jsonl").open() as labels:
        result = metrics(phase, map(json.loads, inp), map(json.loads, raw), map(json.loads, labels))
    hits = result["val_correct"] if phase == "validation" else sum(result["greedy"].values())
    require(hits / summary["questions"] == summary["accuracy"], "Inconsistent endpoint score")
    save(out / "RESULT.json", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("train", "generate", "score"))
    parser.add_argument("name")
    parser.add_argument("phase", choices=ACTIONS)
    parser.add_argument("attempt", type=int, choices=(1, 2))
    a = parser.parse_args()
    req, = [r for r in requests() if r["run_id"] == a.name]
    out = path_for(ROOT, req, a.phase, a.attempt)
    require(tr.read(out / "REQUEST.json") == req and (a.action == "train") == (a.phase == "train"),
            "Wrong phase request")
    if a.action == "train":
        train(ROOT, req, out)
    elif a.action == "generate":
        generate(ROOT, req, a.phase, out)
    else:
        score(out, a.phase)


if __name__ == "__main__":
    main()
