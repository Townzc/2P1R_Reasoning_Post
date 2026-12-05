"""Evaluate retained Addendum 4 checkpoints with one frozen RNG seed per question and draw."""

import argparse
from dataclasses import asdict
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import sys
import time

from .checkpoints import verify_checkpoint
from .evaluation import EvalConfig, execution_commit, render_prompt_tokens, sha256_file, stop_flags, termination_tokens
from .local_b0 import SOURCE, save
from .scoring import score_generation

BASE_SEED = 20261203
SEED_RULE = "20261203 + zero_based_input_file_position * draws_per_question + zero_based_draw"


def sampled_config(spec, raw):
    greedy = spec["greedy_config"]
    task = greedy["task"]
    count, draws = (1319, 8) if task == "gsm8k" else (5000, 4)
    if (task not in {"gsm8k", "math"} or spec["questions"] != count or spec["draws"] != draws
            or hashlib.sha256(raw).hexdigest() != spec["members_sha256"]["evaluation/inputs.jsonl"]
            or greedy["training_run_id"] != spec["training_run_id"]
            or greedy["checkpoint_manifest_sha256"] != spec["checkpoint_manifest_sha256"]
            or greedy["protocol"] != "omi2" or (greedy["temperature"], greedy["n"], greedy["top_p"]) != (0, 1, 1)):
        raise ValueError("Retained checkpoint, input, or original greedy protocol differs")
    template = SOURCE / "templates" / (greedy["template_family"] + ".jinja")
    if sha256_file(template) != spec["template_sha256"]:
        raise ValueError("Greedy and sampled evaluations must use identical template bytes")
    cfg = dict(greedy, chat_template_file=str(template), temperature=0.7, top_p=1.0, n=draws)
    EvalConfig(**cfg).validate()
    return cfg


def sample_seed(position, draws, draw):
    return BASE_SEED + position * draws + draw


def generate_draws(config, rows, prompts, engine, make_params, termination, output):
    """Pass a separate SamplingParams to vLLM for each request, in frozen file order."""
    count = len(rows)
    stop_ids = set(termination["stop_token_ids"])
    with (output / "raw.jsonl").open("x") as raw, (output / "timing.jsonl").open("x") as timing:
        for draw in range(config.n):
            seeds = [sample_seed(i, config.n, draw) for i in range(count)]
            params = [make_params(n=1, temperature=config.temperature, top_p=config.top_p, top_k=config.top_k,
                                  max_tokens=config.max_tokens, seed=seed, stop=list(config.stop_strings) or None,
                                  stop_token_ids=sorted(stop_ids), ignore_eos=False, include_stop_str_in_output=False)
                      for seed in seeds]
            start = time.monotonic()
            results = engine.generate(prompts, params, use_tqdm=False)
            elapsed = time.monotonic() - start
            output_tokens = 0
            for i, (row, prompt, result) in enumerate(zip(rows, prompts, results, strict=True)):
                completion, = result.outputs
                if (list(result.prompt_token_ids) != prompt["prompt_token_ids"] or completion.index != 0
                        or completion.finish_reason not in {"stop", "length"}):
                    raise ValueError(f"Unexpected request or incomplete V1 response at position {i}, draw {draw}")
                tokens = list(completion.token_ids)
                output_tokens += len(tokens)
                record = {"id": row["id"], "question_position": i, "draw": draw, "sampling_seed": seeds[i],
                          "prompt_token_ids": prompt["prompt_token_ids"], "token_ids": tokens, "text": completion.text,
                          "finish_reason": completion.finish_reason, "stop_reason": completion.stop_reason,
                          **stop_flags(tokens, stop_ids, completion.finish_reason, completion.stop_reason, config.max_tokens)}
                raw.write(json.dumps(record, ensure_ascii=False) + "\n")
            raw.flush()
            timing.write(json.dumps({"draw": draw, "requests": count, "seconds": elapsed,
                                     "prompt_tokens": sum(len(x["prompt_token_ids"]) for x in prompts),
                                     "completion_tokens": output_tokens}) + "\n")
            timing.flush()


def sampling_weights(config, spec):
    if config.training_run_id is None:
        from huggingface_hub import snapshot_download
        from .a11_grid import Arm, MODEL_IDS, model_spec
        from .local_b0 import ROOT

        models = [m for m in ("llama_instruct", "qwen_instruct") if MODEL_IDS[m] == config.model]
        if len(models) != 1 or config.task != "gsm8k" or config.checkpoint_manifest_sha256 is not None:
            raise ValueError("Unregistered untuned sampling request")
        arm = Arm("u1", models[0], config.task)
        model = model_spec(arm)
        if model["revision"] != config.revision or arm.family != config.template_family:
            raise ValueError("Untuned revision or template differs")
        snapshot = Path(snapshot_download(config.model, revision=config.revision,
                                          cache_dir=str(ROOT / "hf"), local_files_only=True))
        for f in model["files"]:
            path = snapshot / f["path"]
            if path.stat().st_size != f["bytes"] or sha256_file(path) != f["sha256"]:
                raise ValueError("Untuned snapshot file differs")
        return str(snapshot), {"checkpoint_manifest_sha256": None, "repo": config.model,
                               "initialization_revision": config.revision, "files": model["files"]}
    checkpoint = verify_checkpoint(config.model, config.training_run_id, config.checkpoint_manifest_sha256)
    if (checkpoint["initialization_revision"] != config.revision
            or checkpoint["training_manifest_sha256"] != spec["members_sha256"]["training/MANIFEST.json"]):
        raise ValueError("Retained weights differ from the training cited in the greedy archive")
    return config.model, checkpoint


def run_worker(work):
    from transformers import GenerationConfig
    from vllm import LLM, SamplingParams

    spec = json.loads((work / "SOURCE_CHECKPOINT.json").read_bytes())
    data = (work / "inputs.jsonl").read_bytes()
    cfg = sampled_config(spec, data)
    if json.loads((work / "config.json").read_bytes()) != cfg:
        raise ValueError("Sampled request differs from its frozen greedy reference")
    config = EvalConfig(**cfg)
    weights, checkpoint = sampling_weights(config, spec)
    rows = [json.loads(line) for line in data.split(b"\n") if line]
    if (len(rows) != spec["questions"] or len({r["id"] for r in rows}) != len(rows)
            or config.batch_size < len(rows)):
        raise ValueError("V1 needs the complete original test in file order")
    output = work / "generation"
    output.mkdir(exist_ok=False)
    start = time.monotonic()
    engine = LLM(model=weights, revision=None, tokenizer_revision=None, dtype=config.dtype,
                 generation_config="vllm", max_model_len=config.max_model_len, trust_remote_code=False,
                 gpu_memory_utilization=0.85, seed=config.seed)
    tokenizer = engine.get_tokenizer()
    tokenizer.chat_template = Path(config.chat_template_file).read_text()
    eos = GenerationConfig.from_pretrained(weights).eos_token_id
    termination = termination_tokens(tokenizer, eos, config.template_family)
    prompts = [{"prompt_token_ids": render_prompt_tokens(row, tokenizer, config)} for row in rows]
    if any(len(p["prompt_token_ids"]) + config.max_tokens > config.max_model_len for p in prompts):
        raise ValueError("V1 would truncate an input or its registered output allowance")
    save(output / "MANIFEST.json", {"config": asdict(config), "code_commit": execution_commit(),
         "input_sha256": sha256_file(work / "inputs.jsonl"), "input_rows": len(rows), "seed_rule": SEED_RULE,
         "source_sha256": sha256_file(Path(__file__)), "checkpoint_verification": checkpoint,
         "chat_template": tokenizer.chat_template, "chat_template_sha256": spec["template_sha256"], **termination,
         "model_load_seconds": time.monotonic() - start, "versions": {p: version(p) for p in ("vllm", "transformers", "torch")}})
    generate_draws(config, rows, prompts, engine, SamplingParams, termination, output)
    save(output / "GENERATION_COMPLETE.json", {"requests": len(rows), "draws": len(rows) * config.n,
         "elapsed_seconds": time.monotonic() - start, "raw_sha256": sha256_file(output / "raw.jsonl")})


def question_scores(ids, labels, draws):
    by_id = {i: {} for i in ids}
    if not ids or len(by_id) != len(ids):
        raise ValueError("Need distinct frozen question IDs")
    for r in labels:
        i, j = r["id"], r["draw"]
        if i not in by_id or type(j) is not int or not 0 <= j < draws or j in by_id[i] or type(r["correct"]) is not bool:
            raise ValueError("Missing, duplicate or invalid sampled verdict")
        by_id[i][j] = r["correct"]
    if any(len(v) != draws for v in by_id.values()):
        raise ValueError("Every question must have the full registered number of draws")
    return [{"id": i, "correct": sum(v.values()), "draws": draws, "p": sum(v.values()) / draws} for i, v in by_id.items()]


def evaluate(work, arm, config, spec, raw, git, launch, write_evidence):
    work.mkdir(parents=True, exist_ok=False)
    inp = work / "inputs.jsonl"
    inp.write_bytes(raw)
    save(work / "config.json", config)
    save(work / "SOURCE_CHECKPOINT.json", spec)
    save(work / "REQUEST.json", dict(git, arm=arm, config=config, input_sha256=sha256_file(inp), seed_rule=SEED_RULE))
    start = time.monotonic()
    launch(work, "generation", [sys.executable, "-m", "experiments.p012.a11_v1", str(work)], 0, "GPU-1")
    scores = score_generation(inp, work / "generation", work / "scores")
    ids = [json.loads(row)["id"] for row in raw.split(b"\n") if row]
    with (work / "scores/labels.jsonl").open() as f:
        per_question = question_scores(ids, map(json.loads, f), config["n"])
    accuracy = sum(r["p"] for r in per_question) / len(ids)
    if accuracy != scores["accuracy"]:
        raise ValueError("Mean of question fractions differs from the scored response count")
    save(work / "scores/QUESTIONS.json", per_question)
    save(work / "RESULTS.json", dict(arm=arm, git=git, primary_metric="mean_question_correct_fraction",
         primary_accuracy=accuracy, questions=len(ids), responses=scores["responses"], draws_per_question=config["n"],
         mean_output_tokens=scores["mean_completion_tokens"], evaluation_wall_seconds_including_scoring=time.monotonic()-start,
         generation=json.loads((work / "TIMING.json").read_bytes()), seed_rule=SEED_RULE))
    write_evidence(work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    run_worker(parser.parse_args().work)
