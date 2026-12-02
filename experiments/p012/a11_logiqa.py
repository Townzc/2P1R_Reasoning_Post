"""A11 B3 independent-review candidate. All runtime files are private."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import zipfile

from .evaluation import execution_commit, sha256_file, termination_tokens
from .local_b0 import ROOT, SOURCE, launch, save, train, verify_versions
from .training_config import grid_dose, training_config
from .checkpoints import verify_checkpoint

REPORT = Path("reports/p012_20261111")
A10 = REPORT / "amendment10_training_review_v1"
PILOT = "a9_t0_logiqa_9b_train_n8_v1"
TRAINING_CUTOFF = 4352  # Owner selected A11 Addendum 1 option A for every B3 training arm.
MODELS = {"qwen": "Qwen/Qwen2.5-1.5B-Instruct", "llama3": "meta-llama/Llama-3.2-1B-Instruct"}
ARMS = {"L": ("L", "p512_k1"), "P": ("P", "p4096_k1"), "R": ("R", "p512_k1"),
        "S2": ("A8_P2048_K2_E2", "p2048_k2"), "S4": ("K4", "p1024_k4")}
VERSIONS = {"llamafactory": "0.9.2.dev0", "torch": "2.5.1", "transformers": "4.49.0",
            "datasets": "3.2.0", "accelerate": "1.2.1", "flash-attn": "2.7.4.post1", "pyarrow": "21.0.0"}


def read(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def model_spec(family):
    name = MODELS[family]
    c1 = read(REPORT / "c1" / (name.replace("/", "__") + "_FILES.json"))
    return {"repo": name, "revision": c1["revision"], "files": c1["files"], "family": family}


def read_examples(private, name):
    path = private / "training_data" / (name + ".jsonl")
    identities = read(A10 / "data" / (name + "_identities.json"))
    rows = []
    with path.open("rb") as stream:
        for line, identity in zip(stream, identities, strict=True):
            if digest(line) != identity["line_sha256"]:
                raise ValueError("A10 frozen training row changed")
            rows.append(json.loads(line))
    return path, rows


def template_tokenizer(path, family):
    from transformers import AutoTokenizer
    t = AutoTokenizer.from_pretrained(path, local_files_only=True)
    t.chat_template = (SOURCE / "templates" / f"{family}.jinja").read_text()
    return t


def full_lengths(rows, t):
    sizes = []
    for start in range(0, len(rows), 128):
        prompts, responses = [], []
        for row in rows[start:start+128]:
            user = {"role": "user", "content": row["problem"]}
            prefix = t.apply_chat_template([user], tokenize=False, add_generation_prompt=True)
            marker = "__P012_B3_TARGET__"
            full = t.apply_chat_template([user, {"role": "assistant", "content": marker}],
                                        tokenize=False, add_generation_prompt=False)
            if not full.startswith(prefix + marker):
                raise ValueError("Cannot split fixed template into LF source and target")
            prompts.append(prefix)
            responses.append(row["solution"] + full[len(prefix + marker):])
        source = t.backend_tokenizer.encode_batch(prompts, add_special_tokens=False)
        target = t.backend_tokenizer.encode_batch(responses, add_special_tokens=False)
        sizes.extend(len(x.ids) + len(y.ids) for x, y in zip(source, target, strict=True))
    return {"rows": len(sizes), "maximum_full_tokens": max(sizes), "over_4096": sum(v > 4096 for v in sizes),
            "training_cutoff": TRAINING_CUTOFF, "over_training_cutoff": sum(v > TRAINING_CUTOFF for v in sizes)}


def inputs(private, mode):
    if mode == "pilot":
        path = private / (PILOT + ".json")
        spec = read(REPORT / "amendment9_logiqa_v1/requests" / (PILOT + ".json"))
        if sha256_file(path) != spec["input_sha256"]:
            raise ValueError("Pilot input hash mismatch")
        rows = [{"id": r["id"], "messages": [{"role": "user", "content": r["prompt"]}], "gold": r["gold"]}
                for r in read(path)]
        n, draws, limit, base = 300, 8, spec["max_tokens"], spec["seed_base"]
    else:
        path = private / "evaluation1572.jsonl"
        if sha256_file(path) != read(A10 / "EVALUATION_MANIFEST.json")["private_input_sha256"]:
            raise ValueError("A10 evaluation input hash mismatch")
        rows = [json.loads(line) for line in path.open()]
        n, draws, limit, base = 1572, 1, 4096, 17
    if len(rows) != n or len({r["id"] for r in rows}) != n:
        raise ValueError("Unexpected ID set")
    return rows, draws, limit, base, sha256_file(path)


def pilot_scorer():
    path = REPORT / "amendment9_logiqa_v1/logiqa_pilot.py"
    if sha256_file(path) != "0611b495fbc796f0bd316ca9ee2f854b60971b3889238a098828d62dea7644dc":
        raise ValueError("Letter scorer has changed")
    spec = importlib.util.spec_from_file_location("frozen_pilot", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.label


def training_dir(family, arm):
    return ROOT / "training" / f"a11_b3_{family}_{arm.lower()}_s17"


def result_dir(family, arm, mode):
    return ROOT / "runs" / f"a11_b3_{family}_{arm.lower()}_{mode}_s17"


def checked_snapshot(family):
    from huggingface_hub import snapshot_download
    model = model_spec(family)
    path = Path(snapshot_download(model["repo"], revision=model["revision"], cache_dir="/p012/hf", local_files_only=True))
    for item in model["files"]:
        if sha256_file(path / item["path"]) != item["sha256"]:
            raise ValueError("Initial model or tokenizer differs from C1")
    return path


def generate(private, family, arm, mode):
    from vllm import LLM, SamplingParams
    from transformers import GenerationConfig
    verify_versions({"vllm": "0.11.0", "torch": "2.8.0", "transformers": "4.56.2"})
    model = checked_snapshot(family)
    if arm != "base":
        trained = training_dir(family, arm)
        model = trained / "checkpoint"
        verify_checkpoint(str(model), trained.name, sha256_file(trained / "CHECKPOINT_FILES.json"))
    rows, draws, limit, base, file_hash = inputs(private, mode)
    output = result_dir(family, arm, mode)
    tok = template_tokenizer(model, family)
    term = termination_tokens(tok, GenerationConfig.from_pretrained(model).eos_token_id, family)
    requests, parameters = [], []
    for i, row in enumerate(rows):
        ids = tok.apply_chat_template(row["messages"], tokenize=True, add_generation_prompt=True)
        if len(ids) + limit > 8192:
            raise ValueError("Would truncate LogiQA input or output")
        for j in range(draws):
            requests.append({"prompt_token_ids": ids})
            parameters.append(SamplingParams(n=1, temperature=0.7 if draws == 8 else 0, top_p=1, top_k=-1,
                seed=base+i*draws+j, max_tokens=limit, stop_token_ids=term["stop_token_ids"]))
    engine = LLM(model=str(model), dtype="bfloat16", max_model_len=8192, generation_config="vllm",
                 trust_remote_code=False, gpu_memory_utilization=0.85, seed=17)
    result = engine.generate(requests, parameters, use_tqdm=False)
    label = pilot_scorer()
    with (output / "raw.jsonl").open("x") as raw, (output / "labels.jsonl").open("x") as labels:
        if len(result) != len(parameters):
            raise ValueError("Missing generation")
        for i, generated in enumerate(result):
            row = rows[i // draws]
            item, = generated.outputs
            if item.finish_reason not in ("stop", "length"):
                raise ValueError("Unfinished generation")
            record = {"id": row["id"], "draw": i % draws, "sampling_seed": base+i, "text": item.text,
                      "finish_reason": item.finish_reason, "token_ids": list(item.token_ids)}
            raw.write(json.dumps(record, ensure_ascii=False) + "\n")
            labels.write(json.dumps(label(record, row["gold"])) + "\n")
    save(output / "COMPLETE.json", {"model": MODELS[family], "arm": arm, "mode": mode, "input_sha256": file_hash,
          "source_sha256": sha256_file(Path(__file__)), "code_commit": execution_commit(),
          "raw_sha256": sha256_file(output / "raw.jsonl"), "labels_sha256": sha256_file(output / "labels.jsonl"),
          "questions": len(rows), "draws": draws, "max_tokens": limit, "seed_base": base})


def counts(lines, ids, draws):
    by_id = defaultdict(dict)
    for row in map(json.loads, lines):
        key, draw = row["id"], row["draw"]
        if draw in by_id[key] or type(row["correct"]) is not bool:
            raise ValueError("Duplicate or non-Boolean label")
        by_id[key][draw] = row["correct"]
    if set(by_id) != set(ids) or any(set(v) != set(range(draws)) for v in by_id.values()):
        raise ValueError("Missing labels")
    return {k: sum(v.values()) for k, v in by_id.items()}


def outcomes(private, family, arm, mode):
    directory = result_dir(family, arm, mode)
    proof = read(directory / "COMPLETE.json")
    rows, draws, _, _, file_hash = inputs(private, mode)
    if (proof["model"], proof["arm"], proof["mode"], proof["input_sha256"]) != (MODELS[family], arm, mode, file_hash):
        raise ValueError("Evaluation binding mismatch")
    for name in ("raw", "labels"):
        if sha256_file(directory / (name + ".jsonl")) != proof[name + "_sha256"]:
            raise ValueError("Evaluation output changed")
    with (directory / "labels.jsonl").open() as labels:
        return counts(labels, [r["id"] for r in rows], draws)


def screen(private, family):
    test = outcomes(private, family, "base", "test")
    sampled = outcomes(private, family, "base", "pilot")
    folder = REPORT / "amendment9_logiqa_results_review_v1" / PILOT
    with zipfile.ZipFile(folder / "evidence.zip") as z:
        data = z.read("score/labels.jsonl")
    if digest(data) != "e66e6342e257a09c2a354a82b72f10eac7d68b97210eb075c3521bf7f1262dad":
        raise ValueError("Original teacher labels changed")
    teacher = counts(data.splitlines(), sampled, 8)
    qualified = [k for k, v in teacher.items() if v >= 4]
    difficult = sum(sampled[k] < 4 for k in qualified)
    accuracy = sum(test.values()) / len(test)
    margin = 79.77 - 100 * accuracy
    return {"accuracy": accuracy, "teacher_gap_pp": margin, "teacher_majority": len(qualified),
            "student_below_majority": difficult, "fraction": difficult / len(qualified),
            "passed": 0.3 <= accuracy <= 0.7 and margin >= 15 and difficult / len(qualified) >= 0.3}


def extension(private, family):
    from analysis.p012_registered import bootstrap_delta, differences
    endpoint_labels = [outcomes(private, family, a, "test") for a in ("P", "L")]
    high, low = [{k: bool(v) for k, v in result.items()} for result in endpoint_labels]
    contrast = bootstrap_delta(differences(high, low))
    return {"model": MODELS[family], "contrast": contrast,
            "labels_sha256": {a: sha256_file(result_dir(family, a, "test") / "labels.jsonl") for a in ("P", "L")},
            "passed": contrast["delta_pp"] >= 3 and contrast["ci_excludes_zero"]}


def full_sft(private, family, arm):
    decision = screen(private, family)
    if not decision["passed"]:
        raise ValueError("Student did not pass the preregistered screen")
    if arm in ("S2", "S4"):
        receipt = read(private / f"extension_{family}.json")
        hashes = {a: sha256_file(result_dir(family, a, "test") / "labels.jsonl") for a in ("P", "L")}
        if (receipt["model"] != MODELS[family] or receipt["labels_sha256"] != hashes or receipt["passed"] is not True
                or receipt["contrast"]["delta_pp"] < 3 or not receipt["contrast"]["ci_excludes_zero"]):
            raise ValueError("P minus L did not pass the extension rule")
    cell, name = ARMS[arm]
    model = model_spec(family)
    data, rows = read_examples(private, name)
    size = full_lengths(rows, template_tokenizer(checked_snapshot(family), family))
    if size["over_training_cutoff"]:
        raise ValueError(f"{size['over_training_cutoff']} rows exceed the approved {TRAINING_CUTOFF} cutoff")
    config = training_config(model["repo"], model["revision"], family, name, "inputs", "checkpoint", 17, cell)
    config["cutoff_len"] = TRAINING_CUTOFF
    request = {"config": config, "model": model, "cell": arm, "versions": VERSIONS, "dose": grid_dose(cell),
               "length_report": size, "dataset": {"rows": len(rows), "name": name,
                   "jsonl": data.read_text(), "sha256": sha256_file(data)}}
    mapping = {name: {"file_name": "examples.jsonl", "columns": {"prompt": "problem", "response": "solution"}}}
    train(training_dir(family, arm), request, json.dumps(mapping).encode(), 0, "GPU-1", sha256_file(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("check", "infer", "worker", "screen", "extension", "train"))
    parser.add_argument("family", choices=MODELS)
    parser.add_argument("--arm", choices=("base", *ARMS), default="base")
    parser.add_argument("--mode", choices=("test", "pilot"), default="test")
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    a = parser.parse_args()
    os.umask(0o077)
    if a.phase == "check":
        t = template_tokenizer(a.assets / MODELS[a.family].replace("/", "__"), a.family)
        for name in sorted({v[1] for v in ARMS.values()}):
            path, rows = read_examples(a.private, name)
            print(json.dumps({"file": path.name, "sha256": sha256_file(path), "family": a.family, **full_lengths(rows, t)}))
    elif a.phase == "extension":
        save(a.private / f"extension_{a.family}.json", extension(a.private, a.family))
    elif a.phase == "screen":
        print(json.dumps(screen(a.private, a.family)))
    elif a.phase == "train":
        if a.arm not in ARMS:
            parser.error("Choose a training arm")
        full_sft(a.private, a.family, a.arm)
    elif a.mode == "pilot" and a.arm != "base":
        parser.error("Pilot sampling is restricted to the untrained student")
    elif a.phase == "worker":
        generate(a.private, a.family, a.arm, a.mode)
    else:
        work = result_dir(a.family, a.arm, a.mode)
        work.mkdir(parents=True, exist_ok=False)
        launch(work, "evaluation", [sys.executable, "-m", "experiments.p012.a11_logiqa", "worker", *sys.argv[2:]],
               0, "GPU-1")


if __name__ == "__main__":
    main()
