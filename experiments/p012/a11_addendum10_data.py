"""CPU-only Addendum 10 data binding and registration of the 39 exploratory fits retained under Addendum 11."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
from zipfile import ZipFile

from . import a11_addendum9 as c1, a11_addendum9_data as data, a11_grid as grid
from .data_pool import normalized
from .evaluation import EvalConfig, prompt_text, render_prompt_tokens, sha256_file
from .training_config import LI_COMMIT, training_config

PROTOCOL = "2148643bb16ea609d878d9f5c991c7838e053ecb"
AMENDMENT = "27effac9ae6d74ac5d65e482621fa743a0519352"
REVIEW = c1.REPORT / "amendment11_addendum10_review_v1"
PRIVATE = Path(".local/p012_20261111")
OUTPUT = PRIVATE / "a11/addendum10"
P1 = c1.REPORT / "amendment11_p1_s17_v1"
MAIN = grid.REVIEW / "MAIN_DATA.json"
MAIN_SHA = "18dcd892bfb5a1eb4034e2714d25ade1bfc6b4fbc91ffe5de6098841a88fdc20"
PREFIXES = c1.REPORT / "amendment11_addendum4_review_v1"
PREFIX_SHA = "d8924e28c156d26a3adf96b1455e80108090e18f98c359e4ac78b4352edc4c6a"
CONTROL_SHA = "f173fe839a51c044780d8d3ec706a0a35deeb9206a912178bcd009ce4ebed2d2"
SETTINGS = (("llama_instruct","math"), ("qwen_instruct","math"), ("llama_base","gsm8k"))
SIZES = (16, 32, 64, 128)
RATES = (1e-6, 3e-6, 1e-5)
DOSES = ((32, 2), (32, 16), (256, 2))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(blob):
    return sha256(blob).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def grid_rows():
    for model, task in SETTINGS:
        for n in SIZES:
            yield "S1", model, task, None, n, 16, 1e-5, "main"
    for draw in c1.DRAWS:
        for n, epochs in DOSES:
            for rate in RATES:
                yield "S2", "llama_instruct", "math", draw, n, epochs, rate, "main"


def identity(block, model, task, draw, n, epochs, lr, solution):
    filename = {"S1":f"S1/{task}/p{n}_k1", "S2":f"S2/{draw}/p{n}_k1"}[block]
    rate = format(lr, ".0e").replace("-", "m")
    run = f"a11_a10_{block.lower()}_{model}_{task}_{draw or 'main'}_{solution}_p{n}_e{epochs}_lr{rate}_s17_v1"
    return dict(block=block, model=model, task=task, draw=draw, n=n, epochs=epochs, lr=lr, solution=solution,
                seed=17, run_id=run, steps=n*epochs//8, data_file=f"data/{filename}.jsonl")


def recipe(repo, revision, family, epochs, lr, dataset="trainrows"):
    cfg = training_config(repo, revision, family, dataset, "inputs", "checkpoint", 17, "L" if epochs == 2 else "R")
    return dict(cfg, learning_rate=lr)


def validate(requests):
    require(len(requests) == len({r["run_id"] for r in requests}) == 39, "Incomplete or duplicate A10 grid")
    for req, cell in zip(requests, grid_rows(), strict=True):
        expected = identity(*cell)
        require(all(req[k] == v for k,v in expected.items()), "Unexpected A10 cell, step count or file")
        ref = req["block"] == "S1"
        require((req["first_loss"] is not None) == (req["first_loss_sha256"] is not None) == ref,
                "Historical loss is required only for S1")
        if ref:
            require(math.isfinite(req["first_loss"]) and len(req["first_loss_sha256"]) == 64, "Bad step-1 evidence")
        family = "qwen" if req["model"] == "qwen_instruct" else "llama3"
        require(req["family"] == family and len(req["data_sha256"]) == 64 and
                req["config"] == recipe(grid.MODEL_IDS[req["model"]], req["model_revision"],
                                        family, req["epochs"], req["lr"]), "Training config drift")
    return requests


def registered():
    """Runtime interface. Needs only the public request array."""
    return validate(c1.read(REVIEW / "REQUESTS.json"))


def rows(blob):
    return list(map(json.loads, blob.splitlines()))


def prefix(source, n, previous=None):
    lines = source.splitlines(keepends=True)
    require(len(lines) == 512 and 0 < n <= 512 and source.endswith(b"\n"), "Invalid 512-row source")
    result = b"".join(lines[:n])
    require(previous is None or result == previous, "Previous P1 prefix changed")
    return result


def endpoints(root, manifest, task):
    folder = root / "a11/addendum9/data" / task
    hold = data.checked(folder/"holdout500.jsonl", manifest["holdout500"]["sha256"]).read_bytes()
    order = data.read(data.checked(root/"c6_frozen_v1"/task/"PARENT_ORDER.json", manifest["parent_order_sha256"]))
    eligible = data.check_order(task, order)
    require([r["id"] for r in rows(hold)] == order["holdout500"], "Validation order changed")
    test = (folder/"test.jsonl").read_bytes()
    require(len(rows(test)) == len({r["id"] for r in rows(test)}) == (5000 if task == "math" else 1319),
            "Invalid full test split")
    return dict(test_sha256=digest(test), holdout500_sha256=digest(hold), test_rows=len(rows(test)),
                holdout500_rows=500, parent_order_sha256=manifest["parent_order_sha256"]), eligible, rows(test), rows(hold)


def sources(root, manifest):
    main = data.read(data.checked(MAIN, MAIN_SHA))["tasks"]
    old = data.read(data.checked(PREFIXES/"DATA.json", PREFIX_SHA))["prefixes"]
    files, primary, seeds = {}, {}, {}
    for task in ("math", "gsm8k"):
        name = "p512_k1.jsonl"
        source = data.checked(root/"a11/grid_data_v1"/task/name, main[task][name]["sha256"]).read_bytes()
        primary[task] = source
        for n in SIZES + (256,):
            file = f"p{n}_k1.jsonl"
            previous = data.checked(PREFIXES/"prefixes"/task/file, old[task]["files"][file]["sha256"])
            blob = prefix(source, n, previous.read_bytes())
            if n in SIZES:
                key = f"data/S1/{task}/{file}"
                files[key], seeds[key] = blob, digest(source)
    for draw in c1.DRAWS:
        spec = manifest["tasks"]["math"]["draws"][str(draw)]["files"]["p512_k1.jsonl"]
        source = data.checked(root/f"a11/addendum9/data/math/{draw}/p512_k1.jsonl", spec["sha256"]).read_bytes()
        for n in (32, 256):
            key = f"data/S2/{draw}/p{n}_k1.jsonl"
            files[key], seeds[key] = prefix(source, n), spec["sha256"]
    return files, primary, seeds


def archive(model, task, n, epochs):
    if n < 512:
        return P1 / f"a11_p1_{model}_{task}_p{n}_k1_e2_s17_v1_greedy_v1.zip"
    return c1.REPORT / f"tier1_{model}_{task}_s17_v1" / ("L_evidence.zip" if epochs == 2 else "R_evidence.zip")


def controls(primary, endpoints):
    evidence = []
    for model, task in SETTINGS:
        for n, epochs in [(n,2) for n in SIZES+(256,512)] + [(512,16)]:
            packet = archive(model, task, n, epochs)
            with ZipFile(packet) as z:
                manifest = z.read("training/MANIFEST.json")
                train = json.loads(manifest)
                examples = z.read("training/inputs/examples.jsonl")
                require(examples == prefix(primary[task], n) and digest(examples) == train["dataset"]["sha256"],
                        "Old measurement did not train on the same bytes")
                state = z.read("training/checkpoint/trainer_state.json")
                losses = c1.losses(json.loads(state), n*epochs//8)
                cfg = train["config"]
                dataset = "trainrows" if n < 512 else f"{task}_" + ("l" if epochs == 2 else "r")
                spec = grid.model_spec(grid.Arm("p1",model,task))
                require(train["versions"] == c1.VERSIONS and
                        cfg == recipe(spec["repo"], spec["revision"], spec["family"], epochs, 1e-5, dataset)
                        and (n == 512 or train["llamafactory_commit"] == LI_COMMIT), "Original training recipe drift")
                gen = z.read("evaluation/generation/MANIFEST.json")
                meta = json.loads(gen)
                scores = json.loads(z.read("scores/MANIFEST.json"))
                ev = meta["config"]
                test_sha = endpoints[task]["test_sha256"]
                require((ev["protocol"],ev["task"],ev["template_family"],ev["max_tokens"],ev["temperature"],
                         ev["n"],ev["seed"],ev["training_run_id"]) ==
                        ("omi2",task,spec["family"],4096,0,1,17,train["run_id"]) and
                        meta["chat_template_sha256"] == sha256_file(Path(__file__).parent/"templates"/(spec["family"]+".jinja"))
                        and dict(meta["versions"], **{"math-verify":scores["math_verify_version"]}) == grid.EVAL_VERSIONS
                        and scores["generation_manifest_sha256"] == digest(gen) and meta["input_sha256"] ==
                        scores["input_sha256"] == test_sha == digest(z.read("evaluation/inputs.jsonl")),
                        "Historical greedy measurement drift")
                for kind, member in (("labels","scores/labels.jsonl"), ("raw","evaluation/generation/raw.jsonl")):
                    with z.open(member) as fp:
                        h = sha256()
                        for part in iter(lambda:fp.read(2**20), b""):
                            h.update(part)
                    require(h.hexdigest() == scores[kind+"_sha256"], "Historical predictions or scores changed")
                evidence.append(dict(model=model,task=task,n=n,epochs=epochs,seed=17,lr=1e-5,
                    archive=str(packet),sha256=sha256_file(packet),data_sha256=digest(examples),first_loss=losses[0],
                    first_loss_sha256=digest(state),training_manifest_sha256=digest(manifest),test_sha256=test_sha,
                    labels_sha256=scores["labels_sha256"],raw_sha256=scores["raw_sha256"]))
    require(digest("".join(e["sha256"] for e in evidence).encode()) == CONTROL_SHA, "Original S1 evidence changed")
    return evidence


def check_training(blob, task, n, eligible, tok, cfg, suffix):
    items = rows(blob)
    ids = [r["parent_id"] for r in items]
    require(len(items) == len(set(ids)) == n and set(ids) <= eligible, "Duplicate or ineligible training parents")
    lengths, targets, encoded = [], [], sha256()
    for r in items:
        hashed = normalized(r["solution"])
        require(r["task"] == task and r["solution_hash"] == digest(hashed.encode())
                and r["problem"] == prompt_text(r["raw_problem"], "omi2"), "Wrong task, solution or prompt")
        user = {"role":"user","content":r["problem"]}
        prompt = render_prompt_tokens(dict(problem=r["raw_problem"]), tok, cfg)
        text = tok.apply_chat_template([user], tokenize=False, add_generation_prompt=True)
        full = tok.apply_chat_template([user,dict(role="assistant",content=r["solution"])],tokenize=False)
        require(full == text + r["solution"] + suffix, "Assistant template changed")
        # LLaMA-Factory encodes prompt and supervised target separately, without truncation.
        target = tok.encode(r["solution"] + suffix, add_special_tokens=False)
        size = len(prompt) + len(target)
        require(0 < len(target) < size <= 4096 and r["training_tokens"][cfg.template_family] == size, "Training cutoff or C5 length mismatch")
        encoded.update(json.dumps([prompt,target],separators=(",",":")).encode()+b"\n")
        lengths.append(size)
        targets.append(len(target))
    return dict(rows=n, bytes=len(blob), sha256=digest(blob), full_tokens=sum(lengths), max_full_tokens=max(lengths),
                target_tokens=sum(targets), max_target_tokens=max(targets), over_cutoff_rows=0,
                token_pairs_sha256=encoded.hexdigest(), holdout_and_demo_overlap=0,
                ordered_parents_sha256=digest(json.dumps(ids).encode()))


def tokenizer(root, model, task, meta, test, hold):
    from transformers import AutoTokenizer
    arm = grid.Arm("p1",model,task)
    spec = grid.model_spec(arm)
    folder = root/"assets"/spec["repo"].replace("/","__")
    for f in spec["files"]:
        data.checked(folder/f["path"], f["sha256"])
    tok = AutoTokenizer.from_pretrained(folder, local_files_only=True, trust_remote_code=False)
    tok.backend_tokenizer.no_truncation()
    tok.backend_tokenizer.no_padding()
    cfg, original = grid.eval_request(arm, None, c1.REPORT)
    require(rows(original) == test and (cfg["max_model_len"],cfg["batch_size"]) == (8192,len(test)),
            "Wrong test source or generation context")
    exported = data.checked(Path(cfg["chat_template_file"]), meta["template_sha256"])
    tok.chat_template = exported.read_text()
    cfg = EvalConfig(**cfg)
    proof = dict(repo=spec["repo"], revision=spec["revision"], family=arm.family, files_checked=len(spec["files"]),
        model_manifest_sha256=sha256_file(c1.REPORT/"c1"/(folder.name+"_FILES.json")),
        template_sha256=meta["template_sha256"], assistant_suffix=meta["assistant_suffix"])
    for key, batch in (("test",test),("holdout500",hold)):
        if key == "holdout500" and model != "llama_instruct":
            continue
        prompts = [render_prompt_tokens(row,tok,cfg) for row in batch]
        maximum = max(map(len,prompts))
        require(maximum+cfg.max_tokens <= cfg.max_model_len, "Insufficient generation context")
        proof[key] = dict(rows=len(batch), max_prompt_tokens=maximum,
                          ordered_prompt_tokens_sha256=digest(json.dumps(prompts).encode()))
    return tok, cfg, proof


def build(root=PRIVATE):
    source = data.read(data.checked(c1.DATA,c1.DATA_SHA))
    files, primary, parents = sources(root,source)
    splits = {task:endpoints(root,source["tasks"][task],task) for task in ("math","gsm8k")}
    split_pins = {k:v[0] for k,v in splits.items()}
    old = controls(primary, split_pins)
    refs = {(r["model"],r["n"]):r for r in old if r["n"] in SIZES}
    checks, models, requests = {}, {}, []
    for model,task in SETTINGS:
        _, eligible, test, hold = splits[task]
        family = grid.Arm("p1",model,task).family
        meta = source["tokenizers"][family]
        tok, cfg, models[model] = tokenizer(root,model,task,meta,test,hold)
        checks[model] = {}
        for cell in grid_rows():
            req = identity(*cell)
            if req["model"] != model:
                continue
            name = req["data_file"]
            if name not in checks[model]:
                audit = check_training(files[name], task, req["n"], eligible, tok, cfg, meta["assistant_suffix"])
                checks[model][name] = dict(audit, source_512_sha256=parents[name], byte_identical_rows=req["n"])
    for cell in grid_rows():
        req = identity(*cell)
        model, name = req["model"], req["data_file"]
        spec = models[model]
        old_run = refs[model,req["n"]] if req["block"] == "S1" else {}
        sha = checks[model][name]["sha256"]
        require(not old_run or old_run["data_sha256"] == sha, "S1 reference SHA mismatch")
        requests.append(dict(req, family=spec["family"],model_revision=spec["revision"],data_sha256=sha,
            first_loss=old_run.get("first_loss"),first_loss_sha256=old_run.get("first_loss_sha256"),
            config=recipe(spec["repo"],spec["revision"],spec["family"],req["epochs"],req["lr"])))
    validate(requests)
    require(len(files) == 14 and set(files) == {r["data_file"] for r in requests}, "Unexpected private input set")
    report = dict(protocol=PROTOCOL, amendment=AMENDMENT, mode="CPU registration only", requests_sha256=digest(encode(requests)),
        counts=dict(Counter(r["block"] for r in requests)), training_files=len(files),
        main_manifest_sha256=MAIN_SHA,p1_prefix_manifest_sha256=PREFIX_SHA,c1_data_sha256=c1.DATA_SHA,
        data_source_sha256=sha256_file(Path(__file__)), training_versions=c1.VERSIONS, eval_versions=grid.EVAL_VERSIONS,
        cpu_versions={k:version(k) for k in ("transformers","tokenizers")},llamafactory_commit=LI_COMMIT,
        deterministic_env=c1.DETERMINISTIC_ENV, tolerance=float(c1.TOLERANCE),
        first_loss_source="training/checkpoint/trainer_state.json in the corresponding P1 archive",
        first_loss_checks=12, s1_controls_sha256=CONTROL_SHA, s1_controls=old, endpoints=split_pins,
        models=models, training=checks)
    return files, requests, report


def prepare():
    files, requests, report = build()
    for name, blob in files.items():
        grid.add4.put(OUTPUT/name, blob)
    grid.add4.put(REVIEW/"REQUESTS.json", encode(requests))
    grid.add4.put(REVIEW/"DATA_CHECKS.json", encode(report))
    return report


if __name__ == "__main__":
    os.umask(0o077)
    proof = prepare()
    print(json.dumps(dict(counts=proof["counts"], requests_sha256=proof["requests_sha256"],
                          training_files=proof["training_files"])))
