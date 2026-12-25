"""Offline Addendum 9 T1/T2 requests, rendering preflight and T2-0 gate.

No service client is constructed. Review requests are deliberately non-admitted.
The 512-row prefixes already exist. Full 4096-row hashes can only be bound after
T0 freezes both datasets and the independent review confirms them.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from zipfile import ZipFile

from . import tinker_lora as old
from .evaluation import extract_answer, prompt_text, sha256_file
from .training_config import grid_dose

PROTOCOL = "29c90cacc67c09bf7a72e7457857d9a206b43e03"
REPORT = Path("reports/p012_20261111")
REVIEW = REPORT / "amendment11_addendum9_review_t_v1"
PRIVATE = Path(".local/p012_20261111")
ASSETS = PRIVATE / "tinker_assets_v1"
M4, M8 = "Qwen/Qwen3.5-4B", "Qwen/Qwen3-8B"
MODELS = {"T1": M4, "T2": M8}
RATES = {M4: 0.0004905250962784578, M8: 0.00047297908091376354}
RENDERERS = {M4: "qwen3_5_disable_thinking", M8: "qwen3_disable_thinking"}
FROZEN = {
    "long": (REPORT / "a6_2_9b_m512_v1/long.jsonl",
             "2d597318d53c922400089a9e14df58c13c906854ad629468b51cce17118252c6"),
    "concise": (REPORT / "a7_1_concise_data_v1/9b/concise.jsonl",
                "090ef4576c05498e2a35bfd7ccd2e621bbee418cba2156d55d06a074b60819f9"),
}
MATH = {500: (PRIVATE / "c7_prepared_v1/math_baseline0.jsonl",
              "1f9808fcfa5c96e8c2f5bf91c662cd872b41437f2b2879e02e70ddabb772db3d"),
        5000: (PRIVATE / "main_eval/inputs_v1/math5000.jsonl",
               "19019b07cca9bedc519149cef9fad8765cc40cb0fc1129b28485dab0d750848d")}
PRIOR = {
    ("L", 17): "09038dbb08f6cb8c15a7cd9d918b413d86aee3efa0d1169253263c982e0c43ca",
    ("P", 17): "1a19aace0e04e0b3091e349d865ba107f79fc0799aee4043fb8a345b39adcdd5",
    ("R", 17): "f9cdd5c35d9d6cf1758fc8ed1734d5e978a002b123c0f78c9cf31b42daa7480a",
    ("L", 29): "90c010cb8b72b7e34a987a53eb726549318e554a01a18e3b951a6e6d40080061",
    ("P", 29): "1620ae19cf50d24dfd3466fb3d9450d50b323e62eb8b424934ed79dd641af924",
    ("R", 29): "b36a5a42d37d380f1297224945c7116ef027794b946730db62a98fdaf21771b4",
}
BASE4 = "d4f7a5b09f4a435ef535712736c5b8ab26faa2173892e1b6c294f117901d9684"
REV8 = "b968826d9c46dd6066d109eabc6255188de91218"
TOKENIZER8 = {
    "config.json": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
    "merges.txt": "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5",
    "tokenizer.json": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
    "tokenizer_config.json": "d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101",
    "vocab.json": "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910",
}
COOKBOOK = "8486b8df2fc32e9713cf96dd5f75d43c7ef70a17"
COOKBOOK_FILES = {
    "hyperparam_utils.py": "fc9c7dc3bbe3fd642605d4c42a479a4a5666cc9a8929dedc339480f7e47e4d58",
    "renderers/qwen3.py": "3e5388721083a5074883f6e4705fbbad6171a62a4b91205994ae662983d3250b",
    "renderers/qwen3_5.py": "74131b11bf356d9e582df63d6417825b2a43a26aae6150f97833bf72ad2eec10",
}
VERSIONS = {"tinker": "0.39.0", "tinker-cookbook": "0.6.1", "torch": "2.15.0", "transformers": "5.23.0"}
OPTIMIZER = dict(name="Adam", beta1=0.9, beta2=0.999, eps=1e-8, weight_decay=0,
                 grad_clip_norm=1.0, schedule="cosine", warmup_steps=0)
BUDGET = Decimal("240")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checked(path, sha):
    require(sha256_file(path) == sha, f"Binding mismatch for {path.name}")
    return path


def read(path):
    return json.loads(path.read_bytes())


def jsonl(path):
    with path.open() as f:
        return [json.loads(line) for line in f]


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def eval_config(seed):
    return dict(protocol="omi2", task="math", n=1, temperature=0.0, top_p=1.0,
                top_k=-1, max_tokens=4096, max_model_len=8192, seed=seed)


def evaluation(n, seed):
    path, digest = MATH[n]
    return dict(mode="generate", evaluation={"task": "math", "path": str(path), "sha256": digest},
                shots=0, questions=n, sampling_concurrency=32, **eval_config(seed))


def admission(charged, outstanding, forecast):
    """Prospective only. A passing amount does not override any review or data gate."""
    amounts = [Decimal(str(n)) for n in (charged, outstanding, forecast)]
    require(all(n.is_finite() and n >= 0 for n in amounts) and amounts[-1] > 0, "Invalid forecast")
    total = amounts[0] + amounts[1] + Decimal("1.5")*amounts[2]
    return {"upper_usd": str(total), "within_cap": total <= BUDGET, "cap_usd": 240}


def asset8():
    root = ASSETS / "Qwen__Qwen3-8B"
    files = [{"path": name, "bytes": checked(root/name, digest).stat().st_size, "sha256": digest}
             for name, digest in TOKENIZER8.items()]
    return {"repo": M8, "revision": REV8, "path": str(root), "files": files,
            "upstream": f"https://huggingface.co/Qwen/Qwen3-8B/tree/{REV8}"}


def load_renderer(model, asset):
    """Use the model-specific cookbook disable-thinking renderer offline."""
    from transformers import AutoTokenizer
    from tinker_cookbook import hyperparam_utils, renderers
    require(old.COOKBOOK_COMMIT == COOKBOOK and model in RATES and asset["repo"] == model,
            "Unregistered renderer")
    require({p: version(p) for p in VERSIONS} == VERSIONS, "Different Tinker environment")
    for file, digest in COOKBOOK_FILES.items():
        checked(Path(hyperparam_utils.__file__).parent/file, digest)
    require(hyperparam_utils.get_lr(model, is_lora=True) == RATES[model], "Cookbook LR changed")
    if model == M8:
        require(asset == asset8(), "Wrong Qwen3-8B revision or tokenizer")
    else:
        require(asset == prior_asset(), "Wrong Qwen3.5-4B revision or tokenizer")
    root = Path(asset["path"])
    for f in asset["files"]:
        checked(root/f["path"], f["sha256"])
    tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True, trust_remote_code=False)
    renderer = renderers.get_renderer(RENDERERS[model], tokenizer)
    for token in ("<|im_start|>", "<|im_end|>", "<think>", "</think>"):
        ids = tokenizer.encode(token, add_special_tokens=False)
        require(len(ids) == 1 and tokenizer.decode(ids) == token, "Special-token drift")
    require(renderer.get_stop_sequences() == [tokenizer.convert_tokens_to_ids("<|im_end|>")],
            "Wrong EOS for model")
    return tokenizer, renderer


def prompt_ids(row, tokenizer, renderer):
    messages = old.generation_messages(row)
    require(messages == [{"role": "user", "content": prompt_text(row["problem"], "omi2")}],
            "Expected exactly one OMI-2 user message")
    ids = renderer.build_generation_prompt(messages).to_ints()
    hf = tokenizer.apply_chat_template(messages, add_generation_prompt=True, enable_thinking=False, return_dict=False)
    require(ids == hf and len(ids)+4096 <= 8192, "Generation prefix or context mismatch")
    require(tokenizer.decode(ids).endswith("<think>\n\n</think>\n\n"), "Thinking is enabled")
    return ids


def prior_path(cell, seed):
    name = f"tinker_lora_qwen3_5_4b_math_{cell.lower()}_s{seed}_v1"
    return checked(REPORT / name / "evidence.zip", PRIOR[cell, seed])


def prior_asset():
    with ZipFile(prior_path("L", 17)) as z:
        return json.loads(z.read("training/REQUEST.json"))["asset"]


def replay_recipes(asset):
    receipts = {}
    for cell, seed in PRIOR:
        path = prior_path(cell, seed)
        dose = grid_dose(cell)
        with ZipFile(path) as z:
            run = json.loads(z.read("training/REQUEST.json"))
            evaluator = json.loads(z.read("evaluation/REQUEST.json"))
            generation = json.loads(z.read("evaluation/generation/MANIFEST.json"))
            for step in ("training", "evaluation"):
                require(json.loads(z.read(step+"/VERSIONS.json")) == VERSIONS, "Recipe version drift")
            for spec in (run, evaluator):
                require((spec["asset"], spec["model"], spec["rank"], spec["seed"], spec["learning_rate"],
                         spec["cookbook_commit"], spec["sampling_concurrency"]) ==
                        (asset, M4, 32, seed, RATES[M4], COOKBOOK, 32), "Recipe model or LoRA drift")
            require(run["cell"] == cell and run["dose"] == dose and generation["renderer"] == RENDERERS[M4],
                    "Recipe dose or renderer drift")
            require(evaluator["evaluation"] == evaluation(5000, seed)["evaluation"] and
                    all(generation["config"][k] == v for k, v in eval_config(seed).items()),
                    "Greedy evaluation recipe drift")
            order = [i for e in range(dose["epochs"]) for i in old.epoch_order(dose["distinct_rows"], seed, e)]
            require(order == json.loads(z.read("training/ROW_ORDER.json")), "Training shuffle drift")
            losses = list(map(json.loads, z.read("training/train_loss.jsonl").splitlines()))
            steps = dose["expected_updates"]
            require(len(losses) == steps and all(
                x["step"] == i+1 and x["row_indices"] == order[i*8:(i+1)*8]
                and x["learning_rate"] == old.cosine_lr(RATES[M4], i, steps)
                for i, x in enumerate(losses)), "Training schedule drift")
            receipts[f"{cell}_s{seed}"] = {"archive": str(path), "sha256": PRIOR[cell, seed],
                "training_source_sha256": run["source_sha256"], "evaluation_source_sha256": evaluator["source_sha256"],
                "matched_row_order_sha256": fingerprint(order), "matched_learning_rates": steps,
                "dose": dose, "matched_greedy_config": True}
    return receipts


def paired_inputs(directory=None, full_hashes=None):
    """Check both frozen prefixes, then bind the full T0 pair if supplied."""
    datasets = {}
    for kind, (prefix, digest) in FROZEN.items():
        fixed = checked(prefix, digest).read_bytes()
        if directory is None:
            blob, n = fixed, 512
        else:
            require(full_hashes and set(full_hashes) == set(FROZEN), "Both T0 hashes are required")
            blob = checked(Path(directory)/prefix.name, full_hashes[kind]).read_bytes()
            require(blob.startswith(fixed), "T0 prefix differs from the frozen 9B data")
            n = 4096
        rows = list(map(json.loads, blob.splitlines()))
        require(len(rows) == len({x["parent_id"] for x in rows}) == n, "Incomplete T0 data or duplicate")
        for row in rows:
            require(row["task"] == "math" and row["problem"] == prompt_text(row["raw_problem"], "omi2")
                    and row["solution_hash"] == sha256(row["solution"].encode()).hexdigest(),
                    "Changed T0 solution or prompt")
        datasets[kind] = rows
    for x, y in zip(datasets["long"], datasets["concise"], strict=True):
        require(all(x[f] == y[f] for f in ("parent_id", "problem", "raw_problem", "gold")), "Unpaired T0 rows")
    return datasets


def request(track, kind, cell, seed):
    require(track in MODELS and kind in FROZEN and (cell, seed) in PRIOR, "Unregistered T1/T2 grid")
    model, dose = MODELS[track], grid_dose(cell)
    prefix, digest = FROZEN[kind]
    dataset = {"path": str(prefix) if cell != "P" else None, "sha256": digest if cell != "P" else None,
               "rows": dose["distinct_rows"], "frozen_prefix_512_sha256": digest,
               "required_T0_file": prefix.name, "status": "pending_T0_4096" if cell == "P" else "frozen_prefix"}
    return {"run_id": f"a11_9_{track.lower()}_{kind}_{cell.lower()}_s{seed}", "track": track,
            "model": model, "asset_key": model, "renderer": RENDERERS[model], "enable_thinking": False,
            "task": "math", "mode": "train", "cell": cell, "seed": seed, "data_kind": kind, "dataset": dataset,
            "dose": dose, "learning_rate": RATES[model], "optimizer": OPTIMIZER, "rank": 32,
            "train_mlp": True, "train_attn": True, "train_unembed": True, "max_length": 4096,
            "loss": "cross_entropy", "normalization": "batch_supervised_tokens", "include_eos": True,
            "shuffle": "torch.randperm(seed+epoch)", "cookbook_commit": COOKBOOK,
            "reference_sha256": PRIOR[cell, seed], "post": evaluation(5000, seed),
            "changes_from_reference": ["dataset"] + (["model", "tokenizer", "renderer", "learning_rate"]
                                                       if track == "T2" else []),
            "prerequisites": ["packet_T_accepted", "T0_4096_frozen_and_reviewed", "live_budget"]
                             + (["T1_complete", "T2-0_passed"] if track == "T2" else []),
            "forecast": {"admitted": False}}


def baseline_request():
    return {**evaluation(500, 17), "model": M8, "asset_key": M8, "renderer": RENDERERS[M8],
            "enable_thinking": False, "run_id": "a11_9_t2_0_baseline", "sampler_path": None,
            "learning_rate": RATES[M8], "cookbook_commit": COOKBOOK, "forecast": {"admitted": False},
            "prerequisites": ["packet_T_accepted", "T0_4096_frozen_and_reviewed", "T1_complete", "live_budget"]}


def gate_counts(correct, normal, boxed):
    require(all(type(x) is int for x in (correct, normal, boxed)) and
            0 <= correct <= 500 and 0 <= boxed <= normal <= 500, "Invalid T2-0 counts")
    rules = {"accuracy_40_to_85_pct": 200 <= correct <= 425, "normal_at_least_95_pct": normal >= 475,
             "boxed_among_normal_at_least_95_pct": normal > 0 and 100*boxed >= 95*normal}
    return {"questions": 500, "correct": correct, "normal": normal, "boxed_among_normal": boxed,
            "accuracy": correct/500, "normal_fraction": normal/500, "boxed_fraction": boxed/normal if normal else None,
            "rules": rules, "T2-0": all(rules.values()), "continue_T2": all(rules.values())}


def gate_rows(inputs, raw, labels):
    require(len(inputs) == len(raw) == len(labels) == len({x["id"] for x in inputs}) == 500,
            "Expected exactly 500 paired MATH-500 questions")
    correct = normal = boxed = 0
    for i, (q, r, y) in enumerate(zip(inputs, raw, labels, strict=True)):
        require(q["id"] == r["id"] == y["id"] and r["draw"] == y["draw"] == 0
                and r["sampling_seed"] == 17+i and type(y["correct"]) is bool and y["metric"] == "math_verify",
                "Unexpected baseline identity or grader")
        stop = r["finish_reason"] == "stop"
        require(r["finish_reason"] in ("stop", "length") and r["length_capped"] is (not stop)
                and r["stopped_on_terminator"] is stop and r["string_stop"] is False,
                "Inconsistent Tinker termination")
        answer = extract_answer(r["text"], "omi2")
        require(y["answer"] == answer and (not y["correct"] or answer is not None), "Boxed label mismatch")
        correct += y["correct"]
        normal += stop
        boxed += stop and answer is not None
    return gate_counts(correct, normal, boxed)


def check_t2(directory):
    """Verify a completed T2-0 evaluation and compute the three continuation rules."""
    src, digest = MATH[500]
    inputs = jsonl(checked(src, digest))
    generation, scores = directory/"generation", directory/"scores"
    req = read(directory/"REQUEST.json")
    spec = baseline_request()
    require(all(req.get(k) == spec[k] for k in ("run_id", "model", "renderer", "mode", "evaluation", "n", "seed"))
            and not req.get("sampler_path"), "Expected untuned Qwen3-8B")
    manifest = read(generation/"MANIFEST.json")
    require(manifest["input_sha256"] == digest and manifest["renderer"] == RENDERERS[M8] and
            manifest["config"]["model"] in (M8, "tinker_lora") and
            manifest["stop_sequences"] == [151645] and all(manifest["config"][k] == v for k, v in eval_config(17).items()),
            "Incorrect T2-0 generation config")
    sm = read(scores/"MANIFEST.json")
    require(sm["input_sha256"] == digest, "Unbound T2-0 labels")
    checked(generation/"MANIFEST.json", sm["generation_manifest_sha256"])
    complete = read(generation/"GENERATION_COMPLETE.json")
    require(complete["requests"] == complete["draws"] == 500 and complete["raw_sha256"] == sm["raw_sha256"],
            "Incomplete T2-0 generation")
    raw = jsonl(checked(generation/"raw.jsonl", sm["raw_sha256"]))
    labels = jsonl(checked(scores/"labels.jsonl", sm["labels_sha256"]))
    tokenizer, renderer = load_renderer(M8, asset8())
    for q, r in zip(inputs, raw, strict=True):
        require(r["prompt_token_ids"] == prompt_ids(q, tokenizer, renderer) and len(r["token_ids"]) <= 4096
                and tokenizer.decode(r["token_ids"], skip_special_tokens=False) == r["text"],
                "T2-0 prompt or completion token mismatch")
    return {**gate_rows(inputs, raw, labels), "input_sha256": digest,
            "labels_sha256": sm["labels_sha256"], "raw_sha256": sm["raw_sha256"]}


def distribution(values):
    seq = sorted(values)
    return {"count": len(seq), "total": sum(seq), "mean": sum(seq)/len(seq), "min": seq[0],
            "p50": seq[(len(seq)-1)//2], "p95": seq[(95*len(seq)-1)//100], "max": seq[-1]}


def rendering_audit(model, asset, datasets):
    tokenizer, renderer = load_renderer(model, asset)
    receipt = {"stop_sequences": renderer.get_stop_sequences(), "training": {}, "evaluation": {}}
    for kind, rows in datasets.items():
        targets, lengths, digests = [], [], []
        for row in rows:
            datum, info = old.rendered_datum(row, tokenizer, renderer, max_length=4096)
            ids = info["input_token_ids"]
            require(ids[:info["prompt_tokens"]] == prompt_ids({"problem": row["raw_problem"]}, tokenizer, renderer)
                    and datum.model_input.length == len(ids)-1, "T0 train/eval prompt or loss shift mismatch")
            targets.append(info["target_tokens"])
            lengths.append(len(ids))
            digests.append(fingerprint([ids, info["loss_weights"]]))
        receipt["training"][kind] = {"target_tokens": distribution(targets), "sequence_tokens": distribution(lengths),
            "tokens_and_masks_sha256": fingerprint(digests), "all_generation_and_training_parity": True}
    full = {}
    for n in (5000, 500):
        prompts, lengths = [], []
        for row in jsonl(checked(*MATH[n])):
            ids = prompt_ids(row, tokenizer, renderer)
            digest = fingerprint([row["id"], row["gold"], ids])
            if n == 5000:
                full[row["id"]] = digest
            else:
                require(digest == full[row["id"]], "Different MATH-500 prompt or gold")
            prompts.append(digest)
            lengths.append(len(ids))
        require(len(set(prompts)) == n, "MATH prompt count drift")
        receipt["evaluation"][n] = {"input_sha256": MATH[n][1], "prompt_tokens": distribution(lengths),
                                     "prompt_and_gold_sha256": fingerprint(prompts), "hf_parity": True}
    return receipt


def bind_frozen(track, directory, hashes, t0_review, t2_directory=None):
    """Bind 12 requests to reviewed T0 bytes. The separate budget gate stays closed."""
    require(track in MODELS and t0_review.get("verdict") == "accepted"
            and t0_review.get("long_sha256") == hashes["long"]
            and t0_review.get("concise_sha256") == hashes["concise"],
            "Need T0 review of these exact long and concise files")
    root = Path(directory)
    require(not root.is_absolute() and ".." not in root.parts, "Use a repository-relative dataset path")
    datasets = paired_inputs(root, hashes)
    if track == "T2":
        require(t2_directory is not None and check_t2(t2_directory)["continue_T2"], "T2-0 did not pass")
    model = MODELS[track]
    receipt = rendering_audit(model, prior_asset() if model == M4 else asset8(), datasets)
    specs = []
    for kind in FROZEN:
        for cell, seed in PRIOR:
            spec = request(track, kind, cell, seed)
            if cell == "P":
                spec["dataset"].update(path=str(root/FROZEN[kind][0].name), sha256=hashes[kind],
                                       status="reviewed_T0_4096")
            spec["reviewed_T0_sha256"] = hashes[kind]
            specs.append(spec)
    return specs, receipt


def prior_baseline():
    path = checked(REPORT / "tinker_lora_pre_math_v1/4b_evidence.zip", BASE4)
    with ZipFile(path) as z:
        req = json.loads(z.read("baseline0/result/REQUEST.json"))
        require(req["model"] == M4 and req["evaluation"] == evaluation(500, 17)["evaluation"]
                and req["n"] == 1 and req["seed"] == 17, "Wrong 4B baseline")
        labels = list(map(json.loads, z.read("baseline0/scores/labels.jsonl").splitlines()))
        require([q["id"] for q in labels] == [q["id"] for q in jsonl(checked(*MATH[500]))],
                "Unpaired 4B baseline")
        return {"archive": str(path), "sha256": BASE4, "input_sha256": MATH[500][1],
                "correct": sum(q["correct"] for q in labels), "questions": len(labels)}


def build():
    assets = {M4: prior_asset(), M8: asset8()}
    requests = [request(t, kind, c, seed) for t in MODELS for kind in FROZEN for c, seed in PRIOR]
    plans = {"protocol": PROTOCOL, "status": "CPU review only, no calls admitted",
             "order": ["T0", "T1", "T2-0", "T2 conditional on T2-0"], "budget_usd": 240, "margin": 1.5,
             "cookbook_commit": COOKBOOK, "learning_rate_source": "tinker_cookbook.hyperparam_utils.get_lr(model, is_lora=True)",
             "assets": assets, "training": requests, "T2-0": baseline_request()}
    datasets = paired_inputs()
    checks = {"protocol": PROTOCOL, "versions": VERSIONS, "cookbook_sources": COOKBOOK_FILES,
              "legacy_source_sha256": sha256_file(Path(old.__file__)), "prior_4b": replay_recipes(assets[M4]),
              "4b_untuned_math500": prior_baseline(), "training_requests": len(requests),
              "all_4096_inputs_pending": True, "prefix_rows_per_kind": 512, "provider_calls": 0,
              "renderer": {m: rendering_audit(m, assets[m], datasets) for m in assets}}
    return plans, checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--review", action="store_true")
    mode.add_argument("--check-t2", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.review:
        plan, checks = build()
        folder = args.output or REVIEW
        folder.mkdir(parents=True, exist_ok=True)
        old.write_json(folder/"T12_REQUESTS.json", plan)
        old.write_json(folder/"T12_CHECKS.json", checks)
    else:
        if not args.output:
            parser.error("Specify a new file for the gate receipt")
        old.write_json(args.output, check_t2(args.check_t2))
