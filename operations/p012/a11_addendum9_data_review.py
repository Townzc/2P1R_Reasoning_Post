"""Audit the frozen C1 files with both local Instruct tokenizers, without loading weights."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from experiments.p012 import a11_addendum9_data as data
from experiments.p012 import a11_grid as grid
from experiments.p012.evaluation import EvalConfig, render_prompt_tokens
from experiments.p012.training_config import grid_dose

MODELS = ("llama_instruct", "qwen_instruct")
CELLS = {"L": "p512_k1.jsonl", "R": "p512_k1.jsonl", "P": "p4096_k1.jsonl", "K8": "p512_k8.jsonl"}


def lengths(tok, texts):
    for start in range(0, len(texts), 256):
        batch = tok.backend_tokenizer.encode_batch(texts[start:start + 256], add_special_tokens=False)
        yield from (len(item.ids) for item in batch)


def check_tokens(tok, rows, family, suffix):
    prompts, solutions = {}, []
    for r in rows:
        src = r["problem"]
        if src != data.prompt_text(r["raw_problem"], "omi2"):
            raise ValueError("Wrong training prompt")
        if src not in prompts:
            prompts[src] = tok.apply_chat_template(
                [{"role": "user", "content": src}], tokenize=False, add_generation_prompt=True
            )
        solutions.append(r["solution"] + suffix)
    counts = dict(zip(prompts, lengths(tok, list(prompts.values())), strict=True))
    observed = [counts[r["problem"]] + n for r, n in zip(rows, lengths(tok, solutions), strict=True)]
    if observed != [r["training_tokens"][family] for r in rows] or max(observed) > 4096:
        raise ValueError("Local Instruct tokenizer disagrees with frozen C5 lengths")
    return max(observed)


def replay(private, inputs, manifest):
    from transformers import AutoTokenizer, __version__ as version

    meta = data.read(manifest)
    if meta["protocol"] != data.PROTOCOL:
        raise ValueError("Wrong protocol")
    result = {"protocol": data.PROTOCOL, "data_manifest_sha256": data.sha256_file(manifest),
              "transformers": version, "cpu_only": True, "models": {}, "checks": []}
    for student in MODELS:
        model = grid.model_spec(grid.Arm("c1", student, "gsm8k"))
        family = model["family"]
        folder = private / "assets" / model["repo"].replace("/", "__")
        for f in model["files"]:
            data.checked(folder / f["path"], f["sha256"])
        tok = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        tok.backend_tokenizer.no_truncation()
        tok.backend_tokenizer.no_padding()
        template = Path(data.__file__).parent / "templates" / (family + ".jinja")
        proof = meta["tokenizers"][family]
        tok.chat_template = data.checked(template, proof["template_sha256"]).read_text()
        receipt = result["models"][student] = {
            "repo": model["repo"], "revision": model["revision"], "files_checked": len(model["files"]),
            "snapshot_manifest_sha256": data.sha256_file(data.REPORT / "c1" / (folder.name + "_FILES.json")),
            "validation": {}, "training_row_lengths_checked": 0,
        }
        for task in data.ELIGIBLE:
            spec = meta["tasks"][task]
            val = data.checked(inputs / task / "holdout500.jsonl", spec["holdout500"]["sha256"])
            cfg, _ = grid.eval_request(grid.Arm("c1", student, task), None, data.REPORT)
            config = EvalConfig(**cfg)
            config.validate()
            if (config.protocol, config.temperature, config.n, config.max_tokens) != ("omi2", 0, 1, 4096):
                raise ValueError("Unexpected greedy protocol")
            token_ids = [render_prompt_tokens(json.loads(line), tok, config) for line in val.read_bytes().splitlines()]
            max_len = max(map(len, token_ids))
            if len(token_ids) != 500 or max_len + config.max_tokens > config.max_model_len:
                raise ValueError("Incorrect validation set or insufficient model context")
            receipt["validation"][task] = {
                "rows": len(token_ids), "input_sha256": spec["holdout500"]["sha256"],
                "max_prompt_tokens": max_len, "model_context": config.max_model_len,
                "ordered_prompt_ids_sha256": sha256(json.dumps(token_ids).encode()).hexdigest(),
            }
            for draw in map(str, data.REDRAWS):
                files = spec["draws"][draw]["files"]
                for name in set(CELLS.values()):
                    path = data.checked(inputs / task / draw / name, files[name]["sha256"])
                    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
                    maximum = check_tokens(tok, rows, family, proof["assistant_suffix"])
                    if len(rows) != files[name]["rows"] or maximum != files[name]["training_tokens"][family]["max"]:
                        raise ValueError("Wrong file summary")
                    receipt["training_row_lengths_checked"] += len(rows)
                for cell, name in CELLS.items():
                    dose = grid_dose(cell)
                    if files[name]["rows"] != dose["distinct_rows"]:
                        raise ValueError("Incorrect arm dose")
                    result["checks"].append({
                        "task": task, "student": student, "draw": int(draw), "cell": cell, "seed": 17,
                        "file": name, "sha256": files[name]["sha256"], "dose": dose,
                        "max_training_tokens": files[name]["training_tokens"][family]["max"],
                    })
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "inputs", "manifest", "receipt"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    checks = replay(args.private, args.inputs, args.manifest)
    with args.receipt.open("x") as stream:
        json.dump(checks, stream, indent=2)
        stream.write("\n")
