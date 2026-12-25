"""CPU-only Note 1 M2 and M3 registration replay with original C1 tokenizer assets."""

from __future__ import annotations

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import platform

from experiments.p012 import a11_note1_eval as note, evaluation, scoring
from experiments.p012.a11_addendum9 import read, describe as training_check
from experiments.p012.evaluation import sha256_file

REVIEW = note.train.REPORT / "amendment11_addendum9_review_b_v3"
PRIOR = note.c1.REVIEW / "CHECKS.json"
PRIOR_SHA = "8e6f5682bb902a090c0ebcb668cea24d2050fc6c48575053a3e41d366f195ed9"
A_CHECKS = note.train.DATA.with_name("CHECKS.json")
A_SHA = "175ff24ad7a29c40ed263cca6c33ce6396fb88a6c6d97abfee96985433e8fee5"
NAMES = dict(a="omi2", b="li_release_math", c="custom")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def ordered_hash(values):
    return note.digest(json.dumps(values).encode())


def public_bytes(obj):
    return (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode()


def encode_all(tok, cfg, rows, key):
    ids = [note.render(key, row, tok, cfg) for row in rows]
    if key == "a":
        require(all(sequence == evaluation.render_prompt_tokens(row, tok, cfg)
                    for row, sequence in zip(rows, ids, strict=True)), "C1 prompt token IDs changed")
    counts = list(map(len, ids))
    require(min(counts) > 0 and max(counts) + cfg.max_tokens <= cfg.max_model_len,
            "Empty prompt or context overflow")
    return {"count": len(ids), "ordered_prompt_ids_sha256": ordered_hash(ids), "min_tokens": min(counts),
            "max_tokens": max(counts), "total_tokens": sum(counts), "over_context": 0}


def audit_student(private, root, student, package_a):
    from transformers import AutoTokenizer

    spec = note.grid.model_spec(note.grid.Arm("m2", student, "math"))
    asset = private / "assets" / spec["repo"].replace("/", "__")
    for f in spec["files"]:
        note.grid.checked(asset / f["path"], f["sha256"])
    tok = AutoTokenizer.from_pretrained(asset, local_files_only=True)
    report = dict(repo=spec["repo"], revision=spec["revision"], files_verified=len(spec["files"]),
                  assets_sha256=sha256_file(note.train.REPORT / "c1" / (asset.name + "_FILES.json")),
                  tasks={})
    for task in note.c1.COUNTS:
        val = dict(mode="m2_val", model=student, task=task)
        measured = note.describe(val, root)
        reference = package_a["models"][student]["validation"][task]
        require(reference["input_sha256"] == measured["input_sha256"], "Validation data differ")
        # All validation counts below are fixtures to exercise routing only.
        candidates = {}
        for key in NAMES:
            mock = {k: int(k == key) for k in NAMES}
            req = dict(val, mode="m2_test", validation_correct=mock)
            entry = note.describe(req, root)
            require(entry["stages"] == {"test": key}, "Unexpected test prompt")
            entry["synthetic_validation_counts_for_routing_only"] = True
            candidates[key] = entry
        splits = {}
        for split, req in (("validation", val), ("test", candidates["a"]["request"])):
            cfg, blob, rows = note.inputs(req, root)
            tok.chat_template = Path(cfg.chat_template_file).read_text()
            by_key = {k: encode_all(tok, cfg, rows, k) for k in NAMES}
            if split == "validation":
                require(reference["ordered_prompt_ids_sha256"] == by_key["a"]["ordered_prompt_ids_sha256"],
                        "Package A prompt replay mismatch")
            else:
                require(all(e["input_sha256"] == note.digest(blob) for e in candidates.values()),
                        "Prompt candidates differ in test bytes")
                if task == "math":
                    math_ids = [r["id"] for r in rows]
            splits[split] = {"input_sha256": note.digest(blob), "ordered_ids_sha256": ordered_hash([r["id"] for r in rows]),
                             "questions": len(rows), "prompt_token_checks": by_key,
                             "chat_template_sha256": sha256_file(Path(cfg.chat_template_file))}
        report["tasks"][task] = {
            "splits": splits, "validation_a": "Reuse verified C1 untuned validation endpoint",
            "validation_a_matches_package_a": True, "validation_bc": measured, "test_candidates": candidates,
        }
    return report, math_ids


def review(private):
    root = private / "a11/addendum9"
    policy = read(REVIEW / "PREDICTIONS.json")
    require(policy["m2"]["custom"] == note.PROMPTS["c"] and policy["m2"]["order"] == list(NAMES.values()),
            "Frozen M2 definitions changed")
    require(policy["m3"]["n"] == 1 and policy["m3"]["temperature"] == 0.7
            and policy["m1_and_m3_prediction_lr"] == 3e-6, "Frozen M3 settings changed")
    prior = {r["run_id"]: r for r in read(note.grid.checked(PRIOR, PRIOR_SHA))}
    package_a = read(note.grid.checked(A_CHECKS, A_SHA))
    m2, m3, test_ids = {}, [], None
    for model in note.train.FAMILIES:
        m2[model], ids = audit_student(private, root, model, package_a)
        require(ids == [f"math/test/{i:04d}" for i in range(5000)] and test_ids in (None, ids),
                "Wrong MATH test order")
        test_ids = ids
        math_test = m2[model]["tasks"]["math"]["splits"]["test"]
        for draw in note.train.DRAWS:
            for arm in note.train.SHAPES:
                request = note.m3_request(model, draw, arm)
                result = note.describe(request, root)
                reg = training_check(*note.selection(request), root, verify_recipes=True)
                require(reg == prior[result["run"]] and reg["config"]["num_train_epochs"] == request["epoch"],
                        "Final training binding differs from B v2")
                cfg = result["config"]
                require((cfg["temperature"], cfg["n"], cfg["top_p"], cfg["max_tokens"], cfg["protocol"])
                        == (0.7, 1, 1.0, 4096, "omi2") and result["input_sha256"] == math_test["input_sha256"]
                        and result["template_sha256"] == math_test["chat_template_sha256"]
                        and result["stages"] == {"sampled": "a"}, "M3 sampling request mismatch")
                result["training"] = dict(input_sha256=reg["data"]["sha256"], steps=reg["dose"]["expected_updates"],
                                          seed=reg["seed"], matches_b_v2=True, changes_to_c1_training_config={})
                result["ordered_prompt_ids_sha256"] = math_test["prompt_token_checks"]["a"]["ordered_prompt_ids_sha256"]
                m3.append(result)
    checks = [entry for model in m2.values() for task in model["tasks"].values()
              for split in task["splits"].values() for entry in split["prompt_token_checks"].values()]
    require(sum(x["count"] for x in checks) == 43914 and len(checks) == 24 and len(m3) == 24
            and len({r["run"] for r in m3}) == 24, "Incomplete review")
    seeds = [note.v1.sample_seed(i, 1, 0) for i in range(len(test_ids))]
    require(seeds == list(range(20261203, 20266203))
            and all(r["ordered_seeds_sha256"] == ordered_hash(seeds) for r in m3), "Seed rule mismatch")
    seed_file = public_bytes(dict(rule=note.SEED_RULE, draws_per_question=1, zero_based_draw=0,
                                  input_sha256=m3[0]["input_sha256"], ordered_seeds_sha256=ordered_hash(seeds),
                                  seed_by_question_id=dict(zip(test_ids, seeds, strict=True))))
    sources = [Path(__file__), Path(note.__file__), Path(note.v1.__file__), Path(note.c1.__file__),
               Path(evaluation.__file__), Path(scoring.__file__), Path(note.train.__file__)]
    report = {
        "cpu_only": True, "new_model_calls": 0, "python": platform.python_version(),
        "versions": {k: version(k) for k in ("tokenizers", "transformers")},
        "predictions_sha256": sha256_file(REVIEW / "PREDICTIONS.json"),
        "source_sha256": {p.name: sha256_file(p) for p in sources},
        "c1": {"package_a_checks_sha256": A_SHA, "package_a_data_sha256": note.train.DATA_SHA,
               "package_b_v2_checks_sha256": PRIOR_SHA, "package_b_v2_endpoints_sha256": note.ENDPOINT_SHA},
        "input_and_token_hash_method": "SHA-256 of raw JSONL for inputs and UTF-8 Python json.dumps of ordered arrays for IDs",
        "prompts": {k: dict(name=NAMES[k], template=v, template_sha256=note.digest(v.encode()))
                    for k, v in note.PROMPTS.items()},
        "tokenization": {"prompt_count": sum(x["count"] for x in checks), "max_tokens": max(x["max_tokens"] for x in checks),
                         "context": 8192, "output_tokens_reserved": 4096, "C1_validation_prompts_matched": 2000},
        "scoring": "OMI-2 last balanced boxed answer on both tasks for every prompt, with original C1 task scorers",
        "m2_policy": "All candidate counts are synthetic for routing checks. Only the first validation maximum runs on test.",
        "m2": m2, "m3": m3,
        "m3_status": "Final checkpoints only. Native weight and manifest verification is required at generation time.",
        "m3_seed_file": {"file": "M3_SEEDS.json", "sha256": note.digest(seed_file), "rule": note.SEED_RULE},
    }
    return {"EVAL_CHECKS.json": public_bytes(report), "M3_SEEDS.json": seed_file}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--private", type=Path, required=True, help="Private P012 data and asset root")
    cli.add_argument("--output", type=Path, default=REVIEW)
    cli.add_argument("--verify", action="store_true", help="Rebuild in memory and compare with the two released files")
    args = cli.parse_args()
    for filename, blob in review(args.private).items():
        path = args.output / filename
        if args.verify:
            require(path.read_bytes() == blob, "Replay mismatch for " + filename)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(blob)
        print(filename, note.digest(blob))
