"""C1 evaluation. One verified model load per snapshot, frozen OMI-2 and V1 requests."""
import argparse
import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from importlib.metadata import version
import time

from . import a11_grid as grid, a11_v1 as v1
from .checkpoints import verify_checkpoint
from .evaluation import (EvalConfig, execution_commit, render_prompt_tokens, sha256_file,
                         stop_flags, termination_tokens)
from .local_b0 import save, verify_versions
from .scoring import score_generation

ROOT = Path("/p012/a9")
REVIEW = grid.REPORT / "amendment11_addendum9_review_b_v2"
DATA = grid.REPORT / "amendment11_addendum9_review_a_v1/DATA.json"
MODELS = ("qwen_instruct", "llama_instruct")
COUNTS = {"gsm8k": 1319, "math": 5000}


def freeze(data, output):
    """Recreate all four endpoint specs from the pinned Tier 1 archives."""
    specs = {}
    for model in MODELS:
        for task, count in COUNTS.items():
            cfg, raw = grid.eval_request(grid.Arm("m2", model, task), None, grid.REPORT)
            template = Path(cfg["chat_template_file"])
            cfg["chat_template_file"] = "experiments/p012/templates/" + template.name
            if (cfg["batch_size"], cfg["seed"], cfg["max_model_len"]) != (count, 17, 8192):
                raise ValueError("Frozen inference controls changed")
            test = data / task / "test.jsonl"
            test.parent.mkdir(parents=True, exist_ok=True)
            if not test.exists():
                test.write_bytes(raw)
            if test.read_bytes() != raw:
                raise ValueError("Students disagree on test bytes")
            spec = {"greedy_config": cfg, "template_sha256": sha256_file(template),
                    "questions": count, "test_sha256": sha256_file(test),
                    "archive": grid.read(grid.REVIEW / "EVALUATION_SOURCES.json")[model + "_" + task]}
            if task == "gsm8k":
                sampled = v1.sampled_config(dict(spec, training_run_id=None, checkpoint_manifest_sha256=None,
                    draws=8, members_sha256={"evaluation/inputs.jsonl": spec["test_sha256"]}), raw)
                sampled["chat_template_file"] = cfg["chat_template_file"]
                spec.update(sampled_config=sampled, seed_rule=v1.SEED_RULE)
            specs[model + "_" + task] = spec
    save(output, specs)


def inputs(model, task, root):
    spec = grid.read(REVIEW / "ENDPOINTS.json")[model + "_" + task]
    config = EvalConfig(**spec["greedy_config"])
    config.validate()
    template = Path(config.chat_template_file)
    if sha256_file(template) != spec["template_sha256"] or config.model != grid.MODEL_IDS[model]:
        raise ValueError("Template or model drift")
    hold = grid.read(DATA)["tasks"][task]["holdout500"]
    cases = {}
    for name, filename, n, digest in [("validation", "holdout500.jsonl", 500, hold["sha256"]),
                                     ("greedy", "test.jsonl", COUNTS[task], spec["test_sha256"])]:
        path = root / "data" / task / filename
        if sha256_file(path) != digest:
            raise ValueError("Evaluation bytes changed")
        rows = [json.loads(line) for line in path.open()]
        if len(rows) != n or len({r["id"] for r in rows}) != n or config.batch_size < n:
            raise ValueError("Partial or duplicated endpoint")
        if any(not r["gold"].strip() or not r["problem"].strip() or
               set(r) - {"id", "task", "gold", "problem", "math500_id"} for r in rows):
            raise ValueError("Unexpected evaluation format")
        cases[name] = (config, path, rows)
    if task == "gsm8k":
        sampled = replace(config, temperature=0.7, top_p=1., n=8)
        if asdict(sampled) != spec["sampled_config"] or spec["seed_rule"] != v1.SEED_RULE:
            raise ValueError("Sampled config differs from V1")
        cases["sampled"] = (sampled, *cases["greedy"][1:])
    return cases


def greedy(config, rows, prompts, engine, make_params, termination, output):
    stop_ids = set(termination["stop_token_ids"])
    params = make_params(n=1, temperature=config.temperature, top_p=config.top_p,
                         top_k=config.top_k, max_tokens=config.max_tokens, seed=config.seed,
                         stop=list(config.stop_strings) or None, stop_token_ids=sorted(stop_ids),
                         ignore_eos=False, include_stop_str_in_output=False)
    start = time.monotonic()
    results = engine.generate(prompts, params, use_tqdm=False)
    elapsed = time.monotonic() - start
    tokens = 0
    with (output / "raw.jsonl").open("x") as raw:
        for row, prompt, result in zip(rows, prompts, results, strict=True):
            completion, = result.outputs
            if (list(result.prompt_token_ids) != prompt["prompt_token_ids"] or completion.index != 0
                    or completion.finish_reason not in {"stop", "length"}):
                raise ValueError("Incomplete greedy response")
            ids = list(completion.token_ids)
            tokens += len(ids)
            record = dict(id=row["id"], draw=0, prompt_token_ids=prompt["prompt_token_ids"],
                          token_ids=ids, text=completion.text, finish_reason=completion.finish_reason,
                          stop_reason=completion.stop_reason,
                          **stop_flags(ids, stop_ids, completion.finish_reason, completion.stop_reason, config.max_tokens))
            raw.write(json.dumps(record, ensure_ascii=False) + "\n")
    with (output / "timing.jsonl").open("x") as f:
        print(json.dumps(dict(requests=len(rows), seconds=elapsed, completion_tokens=tokens,
                              prompt_tokens=sum(len(p["prompt_token_ids"]) for p in prompts))), file=f)


def evaluate(request, out):
    from transformers import GenerationConfig
    from vllm import LLM, SamplingParams
    from .a11_addendum9 import run_id
    model, task = request["model"], request["task"]
    versions = verify_versions(grid.EVAL_VERSIONS)
    cases = inputs(model, task, ROOT)
    config = cases["validation"][0]
    stage = request["epoch"]
    if stage == 0:
        if set(request) != {"task", "model", "epoch"}:
            raise ValueError("Unexpected untuned request")
        cases = {"validation": cases["validation"]}
        weights = Path("/p012/assets") / config.model.replace("/", "__")
        evidence = grid.model_spec(grid.Arm("m2", model, task))
        for f in evidence["files"]:
            if sha256_file(weights / f["path"]) != f["sha256"]:
                raise ValueError("Base asset drift")
        run, digest = None, None
    else:
        arm = request["arm"]
        if stage not in ((2, 4, 8, 16) if arm == "R" else (2,)):
            raise ValueError("Unknown epoch")
        run = run_id(model, task, request["draw"], arm, request["lr"], request["attempt"])
        if arm == "R" and stage < 16:
            run += "_step" + str(stage * 64)
            cases.pop("sampled", None)
        work = ROOT / "training" / run
        weights = work / "checkpoint"
        digest = sha256_file(work / "CHECKPOINT_FILES.json")
        evidence = verify_checkpoint(str(weights), run, digest, ROOT / "training")
        if (evidence["initialization_revision"], evidence["initialization_repo"]) != (config.revision, config.model):
            raise ValueError("Training source mismatch")
    started = time.monotonic()
    engine = LLM(model=str(weights), revision=None, tokenizer_revision=None, dtype=config.dtype,
                 generation_config="vllm", max_model_len=config.max_model_len, trust_remote_code=False,
                 gpu_memory_utilization=0.85, seed=config.seed)
    tokenizer = engine.get_tokenizer()
    tokenizer.chat_template = Path(config.chat_template_file).read_text()
    eos = GenerationConfig.from_pretrained(str(weights)).eos_token_id
    termination = termination_tokens(tokenizer, eos, config.template_family)
    load_seconds = time.monotonic() - started
    for name, (cfg, source, rows) in cases.items():
        if run:
            cfg = replace(cfg, model=str(weights), training_run_id=run, checkpoint_manifest_sha256=digest)
        t0 = time.monotonic()
        endpoint = out / name
        gen = endpoint / "generation"
        gen.mkdir(parents=True, exist_ok=False)
        (endpoint / "inputs.jsonl").write_bytes(source.read_bytes())
        prompts = [{"prompt_token_ids": render_prompt_tokens(row, tokenizer, cfg)} for row in rows]
        if any(len(p["prompt_token_ids"]) + cfg.max_tokens > cfg.max_model_len for p in prompts):
            raise ValueError("Would truncate input or output")
        save(gen / "MANIFEST.json", dict(config=asdict(cfg), code_commit=execution_commit(),
             input_sha256=sha256_file(source), input_rows=len(rows), versions=versions,
             source_sha256=sha256_file(Path(__file__)), checkpoint_verification=evidence,
             chat_template=tokenizer.chat_template, chat_template_sha256=sha256_file(Path(cfg.chat_template_file)),
             seed_rule=v1.SEED_RULE if name == "sampled" else None, model_load_seconds=load_seconds, **termination))
        generate = v1.generate_draws if name == "sampled" else greedy
        generate(cfg, rows, prompts, engine, SamplingParams, termination, gen)
        save(gen / "GENERATION_COMPLETE.json", dict(requests=len(rows), draws=len(rows)*cfg.n,
             elapsed_seconds=time.monotonic()-t0, raw_sha256=sha256_file(gen / "raw.jsonl")))
        print("Generated", name, len(rows), cfg.n, flush=True)


def score(request, out):
    row = dict(request)
    names = ["validation"]
    if row["epoch"]:
        names.append("greedy")
        if row["task"] == "gsm8k" and (row["arm"] != "R" or row["epoch"] == 16):
            names.append("sampled")
    for name in names:
        folder = out / name
        summary = score_generation(folder / "inputs.jsonl", folder / "generation", folder / "scores")
        ids = [json.loads(line)["id"] for line in (folder / "inputs.jsonl").open()]
        n = 8 if name == "sampled" else 1
        with (folder / "scores/labels.jsonl").open() as labels:
            values = v1.question_scores(ids, map(json.loads, labels), n)
        correct = {v["id"]: v["correct"] for v in values}
        if sum(correct.values()) / (n*len(ids)) != summary["accuracy"]:
            raise ValueError("Inconsistent question-level score")
        if name == "validation":
            row["val_correct"] = sum(correct.values())
        else:
            row[name] = correct
    save(out / ("row.json" if row["epoch"] else "baseline.json"), row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "score", "freeze", "check"))
    parser.add_argument("directory", type=Path)
    a = parser.parse_args()
    if a.action == "freeze":
        freeze(a.directory, REVIEW / "ENDPOINTS.json")
    elif a.action == "check":
        for student in MODELS:
            for benchmark in COUNTS:
                print(student, benchmark, {k:len(v[2]) for k,v in inputs(student, benchmark, a.directory).items()})
    else:
        (evaluate if a.action == "generate" else score)(grid.read(a.directory / "REQUEST.json"), a.directory)
