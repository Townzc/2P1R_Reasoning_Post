"""Note 1. Untrained prompt selection on validation data and one MATH draw per final C1 model."""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import time

from . import a11_addendum9 as train, a11_addendum9_eval as c1, a11_grid as grid, a11_v1 as v1
from .checkpoints import verify_checkpoint
from .evaluation import (EvalConfig, PROMPTS as HISTORICAL, execution_commit, render_prompt_tokens,
                         sha256_file, termination_tokens)
from .local_b0 import save, verify_versions
from .scoring import score_generation

ROOT = train.ROOT
ENDPOINT_SHA = "bcbc248f9f546d897891bde7c53a2ec949465e4436329292f86c64432681ee5f"
PROMPTS = {
    "a": HISTORICAL["omi2"],
    "b": HISTORICAL["li_release_math"],
    "c": "{problem}\n" + r"Please reason step by step, and put your final answer within \boxed{}.",
}
SEED_RULE = v1.SEED_RULE


def digest(data):
    return sha256(data).hexdigest()


def select(validation_correct):
    """Return the first maximum in protocol order, independent of JSON key order."""
    if (not isinstance(validation_correct, dict) or set(validation_correct) != set(PROMPTS)
            or any(type(count) is not int or not 0 <= count <= 500 for count in validation_correct.values())):
        raise ValueError("Need exactly three validation counts out of 500")
    return max(PROMPTS, key=validation_correct.__getitem__)


def m3_request(model, draw, arm, attempt=1):
    request = dict(mode="m3", model=model, task="math", draw=draw, arm=arm,
                   lr=3e-6, epoch=16 if arm == "R" else 2, attempt=attempt)
    stages(request)
    return request


def stages(req):
    """The C1 baseline supplies prompt a on holdout. M2 evaluates only b and c here."""
    names = {"mode", "model", "task"}
    if req.get("model") not in train.FAMILIES or req.get("task") not in c1.COUNTS:
        raise ValueError("Unknown student or task")
    if req.get("mode") == "m2_val" and set(req) == names:
        return {"b": "b", "c": "c"}
    if req.get("mode") == "m2_test" and set(req) == names | {"validation_correct"}:
        return {"test": select(req["validation_correct"])}
    if (req.get("mode") == "m3" and set(req) == names | {"draw", "arm", "lr", "epoch", "attempt"}
            and req["task"] == "math" and req["lr"] == 3e-6 and req["arm"] in train.SHAPES
            and type(req["draw"]) is int and req["draw"] in train.DRAWS
            and type(req["attempt"]) is int and req["attempt"] in (1, 2)
            and type(req["epoch"]) is int and req["epoch"] == (16 if req["arm"] == "R" else 2)):
        return {"sampled": "a"}
    raise ValueError("Unregistered Note 1 request or nonfinal C1 checkpoint")


def selection(req):
    return req["model"], req["task"], req["draw"], req["arm"], req["lr"]


def inputs(req, root=ROOT):
    """Use the frozen C1 bytes. Validation never opens a test input."""
    stages(req)
    model, task = req["model"], req["task"]
    endpoint_file = grid.checked(c1.REVIEW / "ENDPOINTS.json", ENDPOINT_SHA)
    spec = train.read(endpoint_file)[model + "_" + task]
    cfg = EvalConfig(**spec["greedy_config"])
    cfg.validate()
    grid.checked(Path(cfg.chat_template_file), spec["template_sha256"])
    if (cfg.model != grid.MODEL_IDS[model] or cfg.task != task or cfg.template_family != train.FAMILIES[model]
            or (cfg.protocol, cfg.n, cfg.temperature, cfg.max_tokens, cfg.max_model_len) != ("omi2", 1, 0, 4096, 8192)):
        raise ValueError("Frozen C1 configuration changed")
    if req["mode"] == "m2_val":
        meta = train.read(grid.checked(train.DATA, train.DATA_SHA))["tasks"][task]["holdout500"]
        name, count, expected = "holdout500.jsonl", 500, meta["sha256"]
    else:
        name, count, expected = "test.jsonl", c1.COUNTS[task], spec["test_sha256"]
    blob = (root / "data" / task / name).read_bytes()
    if digest(blob) != expected:
        raise ValueError("Frozen evaluation input mismatch")
    rows = [json.loads(line) for line in blob.splitlines()]
    if (len(rows) != count or len({r["id"] for r in rows}) != count or cfg.batch_size < count
            or any(set(r) - {"id", "task", "problem", "gold", "math500_id"} or r.get("task", task) != task
                   or not r["problem"].strip() or not r["gold"].strip() for r in rows)):
        raise ValueError("Invalid question set")
    if req["mode"] == "m3":
        cfg = replace(cfg, temperature=0.7, top_p=1.0, n=1)
        cfg.validate()
    return cfg, blob, rows


def render(key, row, tok, cfg):
    # Supply exactly one user message. This changes only the prompt, keeping OMI-2 scoring.
    message = PROMPTS[key].replace("{problem}", row["problem"])
    return render_prompt_tokens({"messages": [{"role": "user", "content": message}]}, tok, cfg)


def describe(req, root=ROOT):
    cfg, blob, rows = inputs(req, root)
    result = dict(request=req, stages=stages(req), config=asdict(cfg), input_sha256=digest(blob),
                  questions=len(rows), template_sha256=sha256_file(Path(cfg.chat_template_file)),
                  prompts={key: PROMPTS[key] for key in stages(req).values()}, scorer="omi2")
    if req["mode"] == "m3":
        seeds = [v1.sample_seed(i, 1, 0) for i in range(len(rows))]
        result.update(seed_rule=SEED_RULE, first_seed=seeds[0], last_seed=seeds[-1],
                      ordered_seeds_sha256=digest(json.dumps(seeds).encode()),
                      run=train.run_id(*selection(req), attempt=req["attempt"]))
    return result


def weights_for(req, cfg, root=ROOT):
    if req["mode"] != "m3":
        evidence = grid.model_spec(grid.Arm("m2", req["model"], req["task"]))
        if (evidence["revision"], evidence["repo"]) != (cfg.revision, cfg.model):
            raise ValueError("Unexpected untrained model")
        weights = root.parent / "assets" / cfg.model.replace("/", "__")
        for f in evidence["files"]:
            grid.checked(weights / f["path"], f["sha256"])
        return cfg, weights, evidence
    run = train.run_id(*selection(req), attempt=req["attempt"])
    work = root / "training" / run
    weights = work / "checkpoint"
    checkpoint_sha = sha256_file(work / "CHECKPOINT_FILES.json")
    proof = verify_checkpoint(str(weights), run, checkpoint_sha, root / "training")
    manifest = train.read(work / "MANIFEST.json")
    if ((proof["initialization_repo"], proof["initialization_revision"]) != (cfg.model, cfg.revision)
            or manifest["protocol"] != train.PROTOCOL or manifest["package_a_sha256"] != train.DATA_SHA
            or manifest["control_only"] or manifest["c1"] != train.describe(*selection(req), root)
            or manifest["launcher_sha256"] != sha256_file(Path(train.__file__))):
        raise ValueError("M3 must reference the unchanged C1 final training manifest")
    cfg = replace(cfg, model="checkpoint:" + run, training_run_id=run, checkpoint_manifest_sha256=checkpoint_sha)
    return cfg, weights, proof


def evaluate(req, out, root=ROOT):
    from transformers import GenerationConfig
    from vllm import LLM, SamplingParams

    cfg, blob, rows = inputs(req, root)
    versions = verify_versions(grid.EVAL_VERSIONS)
    cfg, weights, proof = weights_for(req, cfg, root)
    started = time.monotonic()
    engine = LLM(model=str(weights), revision=None, tokenizer_revision=None, dtype=cfg.dtype,
                 generation_config="vllm", max_model_len=cfg.max_model_len, trust_remote_code=False,
                 gpu_memory_utilization=0.85, seed=cfg.seed)
    tok = engine.get_tokenizer()
    template = Path(cfg.chat_template_file)
    tok.chat_template = template.read_text()
    eos = GenerationConfig.from_pretrained(str(weights)).eos_token_id
    termination = termination_tokens(tok, eos, cfg.template_family)
    load_seconds = time.monotonic() - started
    sampled = req["mode"] == "m3"
    for name, key in stages(req).items():
        start = time.monotonic()
        endpoint = out / name
        gen = endpoint / "generation"
        gen.mkdir(parents=True, exist_ok=False)
        with (endpoint / "inputs.jsonl").open("xb") as f:
            f.write(blob)
        prompts = [{"prompt_token_ids": render(key, row, tok, cfg)} for row in rows]
        if any(len(p["prompt_token_ids"]) + cfg.max_tokens > cfg.max_model_len for p in prompts):
            raise ValueError("Would truncate input or registered output")
        prompt_digest = digest(json.dumps([p["prompt_token_ids"] for p in prompts]).encode())
        save(gen / "MANIFEST.json", dict(
            config=asdict(cfg), input_sha256=digest(blob), input_rows=len(rows), versions=versions,
            code_commit=execution_commit(), source_sha256=sha256_file(Path(__file__)),
            checkpoint_verification=proof, chat_template_sha256=sha256_file(template),
            prompt_key=key, prompt_template=PROMPTS[key], prompt_template_sha256=digest(PROMPTS[key].encode()),
            ordered_prompt_ids_sha256=prompt_digest, seed_rule=SEED_RULE if sampled else None,
            model_load_seconds=load_seconds, **termination))
        generate = v1.generate_draws if sampled else c1.greedy
        generate(cfg, rows, prompts, engine, SamplingParams, termination, gen)
        save(gen / "GENERATION_COMPLETE.json", dict(requests=len(rows), draws=len(rows),
             elapsed_seconds=time.monotonic()-start, raw_sha256=sha256_file(gen / "raw.jsonl")))


def check_raw(path, rows, sampled):
    with path.open() as f:
        for i, (row, line) in enumerate(zip(rows, f, strict=True)):
            output = json.loads(line)
            if output["id"] != row["id"] or output["draw"] != 0:
                raise ValueError("Incorrect ordered response")
            if sampled and (output["question_position"] != i or output["sampling_seed"] != v1.sample_seed(i, 1, 0)):
                raise ValueError("M3 sampling seed or input position changed")


def score(req, out, root=ROOT):
    cfg, blob, rows = inputs(req, root)
    result = dict(req)
    sampled = req["mode"] == "m3"
    if sampled:
        run = train.run_id(*selection(req), attempt=req["attempt"])
        checkpoint_sha = sha256_file(root / "training" / run / "CHECKPOINT_FILES.json")
        cfg = replace(cfg, model="checkpoint:" + run, training_run_id=run, checkpoint_manifest_sha256=checkpoint_sha)
    for name, key in stages(req).items():
        endpoint = out / name
        gen = endpoint / "generation"
        meta = train.read(gen / "MANIFEST.json")
        if (meta["config"] != asdict(cfg) or meta["code_commit"] != execution_commit()
                or meta["source_sha256"] != sha256_file(Path(__file__))
                or meta["prompt_key"] != key or meta["prompt_template"] != PROMPTS[key]
                or meta["prompt_template_sha256"] != digest(PROMPTS[key].encode())
                or meta["chat_template_sha256"] != sha256_file(Path(cfg.chat_template_file))
                or meta["seed_rule"] != (SEED_RULE if sampled else None)
                or meta["input_sha256"] != digest(blob) or (endpoint / "inputs.jsonl").read_bytes() != blob):
            raise ValueError("Generation differs from registered request")
        check_raw(gen / "raw.jsonl", rows, sampled)
        summary = score_generation(endpoint / "inputs.jsonl", gen, endpoint / "scores")
        with (endpoint / "scores/labels.jsonl").open() as f:
            items = v1.question_scores([r["id"] for r in rows], map(json.loads, f), 1)
        correct = {r["id"]: r["correct"] for r in items}
        if sum(correct.values()) / len(rows) != summary["accuracy"]:
            raise ValueError("Inconsistent per-question score")
        if req["mode"] == "m2_val":
            result[key] = sum(correct.values())
        elif sampled:
            result["sampled"] = correct
        else:
            result.update(selected=key, greedy=correct)
    save(out / "row.json", result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("generate", "score", "check"))
    cli.add_argument("directory", type=Path)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    request = train.read(args.directory / "REQUEST.json")
    if args.action == "check":
        print(json.dumps(describe(request, args.root)))
    else:
        (evaluate if args.action == "generate" else score)(request, args.directory, args.root)
