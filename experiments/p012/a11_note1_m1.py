"""Note 1 M1. Teacher-forced accuracy and NLL on the native SFT loss mask.

Run in the frozen training environment. The caller binds the model directory
to its verified checkpoint or base weight manifest. No private text, token IDs,
model paths or host metadata are copied into the output directory.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from importlib import metadata
import json
import math
from pathlib import Path
import re
import time

from .a11_logiqa import VERSIONS
from .evaluation import sha256_file
from .local_b0 import save, verify_versions
from .training_config import LI_COMMIT

CUTOFF = 4096
IGNORE = -100
MODEL_TYPES = {"qwen": "qwen2", "llama3": "llama"}
TERMINATORS = {"qwen": "<|im_end|>\n", "llama3": "<|eot_id|>"}
TOKENIZER_FILES = ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
                   "added_tokens.json", "merges.txt", "vocab.json", "tokenizer.model")


def digest(blob):
    return sha256(blob).hexdigest()


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


@dataclass
class Example:
    ids: list[int]
    labels: list[int]
    record: dict


def encoder(path, family, template_text):
    from transformers import AutoTokenizer
    from llamafactory.data.processor.supervised import SupervisedDatasetProcessor
    from llamafactory.data.template import get_template_and_fix_tokenizer
    from llamafactory.hparams import DataArguments

    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    args = DataArguments(template=family, cutoff_len=CUTOFF, packing=False, train_on_prompt=False)
    template = get_template_and_fix_tokenizer(tokenizer, args)
    if template.efficient_eos or template._get_jinja_template(tokenizer) != template_text:
        raise ValueError("Training template mismatch")
    processor = SupervisedDatasetProcessor(template, tokenizer, None, args)
    return tokenizer, processor


def encode(line, index, family, tokenizer, processor, template_text):
    row = json.loads(line)
    if any(not isinstance(row.get(k), str) or not row[k].strip() for k in ("problem", "solution")):
        raise ValueError(f"Invalid training row at index {index}")
    user = {"role": "user", "content": row["problem"]}
    answer = {"role": "assistant", "content": row["solution"]}
    # Freeze the source/response boundary independently of the LF processor.
    # A single encode of the concatenation could merge tokens at that boundary.
    source = tokenizer.apply_chat_template([user], chat_template=template_text,
                                           tokenize=True, add_generation_prompt=True)
    suffix = TERMINATORS[family]
    target = tokenizer.encode(row["solution"] + suffix, add_special_tokens=False)
    end = tokenizer.encode(suffix, add_special_tokens=False)
    ids = source + target
    labels = [IGNORE] * len(source) + target
    if not source or not end or len(target) <= len(end) or target[-len(end):] != end:
        raise ValueError(f"Missing prompt, solution or training terminator at index {index}")
    if len(ids) > CUTOFF:
        raise ValueError(f"Refusing to truncate row at index {index}")
    if "training_tokens" in row and row["training_tokens"][family] != len(ids):
        raise ValueError(f"Frozen training length mismatch at index {index}")
    native = processor.preprocess_dataset({
        "_prompt": [[user]], "_response": [[answer]], "_system": [""], "_tools": [""],
        "_images": [None], "_videos": [None], "_audios": [None],
    })
    if (native["input_ids"] != [ids] or native["labels"] != [labels]
            or native["attention_mask"] != [[1] * len(ids)]):
        raise ValueError(f"LLaMA-Factory input, attention or label mismatch at index {index}")
    record = dict(index=index, row_sha256=digest(line), prompt_tokens=len(source),
                  target_tokens=len(target), input_ids_sha256=digest(json_bytes(ids)),
                  labels_sha256=digest(json_bytes(labels)))
    return Example(ids, labels, record)


def prepare(path, family, tokenizer, processor, template_text):
    hasher = sha256()
    examples = []
    with path.open("rb") as stream:
        for index, line in enumerate(stream):
            hasher.update(line)
            examples.append(encode(line, index, family, tokenizer, processor, template_text))
    if not examples:
        raise ValueError("Empty input")
    return hasher.hexdigest(), examples


def batches(examples, batch_size, max_batch_tokens):
    """Length buckets with a strict bound on the number of padded decoder positions."""
    pending = []
    for row in sorted(examples, key=lambda e: len(e.ids)):
        length = len(row.ids)
        if length > max_batch_tokens:
            raise ValueError("Batch token budget smaller than one example")
        if pending and (len(pending) == batch_size or (len(pending) + 1) * length > max_batch_tokens):
            yield pending
            pending = []
        pending.append(row)
    if pending:
        yield pending


def score_batch(model, batch, device, pad_id, chunk_tokens):
    """Use the HF decoder and original LM head, keeping only one chunk of logits."""
    import torch
    from torch.nn.functional import cross_entropy

    width = max(len(e.ids) for e in batch)
    ids = torch.full((len(batch), width), pad_id, dtype=torch.long)
    labels = torch.full_like(ids, IGNORE)
    mask = torch.zeros_like(ids)
    counts = []
    for i, e in enumerate(batch):
        n = len(e.ids)
        ids[i, :n] = torch.tensor(e.ids)
        labels[i, :n] = torch.tensor(e.labels)
        mask[i, :n] = 1
        counts.append(e.record["target_tokens"])
    # labels[:, 1:] is indexed by the position of its previous hidden state.
    # CPU nonzero returns row-major positions, so split by per-example counts.
    rows, prev = labels[:, 1:].ne(IGNORE).nonzero(as_tuple=True)
    if torch.bincount(rows, minlength=len(batch)).tolist() != counts:
        raise ValueError("Shifted loss mask count mismatch")
    targets = labels[rows, prev + 1].to(device)
    with torch.inference_mode():
        hidden = model.base_model(input_ids=ids.to(device), attention_mask=mask.to(device),
                                  use_cache=False, return_dict=True).last_hidden_state
        selected = hidden[rows.to(device), prev.to(device)]
        del hidden
        head = model.get_output_embeddings()
        hits, losses = [], []
        for start in range(0, len(rows), chunk_tokens):
            sl = slice(start, start + chunk_tokens)
            logits = head(selected[sl]).float()
            hits.append(logits.argmax(dim=-1).eq(targets[sl]))
            losses.append(cross_entropy(logits, targets[sl], reduction="none"))
            del logits
        correct = torch.cat(hits).cpu().split(counts)
        nll = torch.cat(losses).cpu().split(counts)
        result = []
        for hit, loss in zip(correct, nll, strict=True):
            total = math.fsum(loss.tolist())
            if not math.isfinite(total) or total < 0:
                raise ValueError("Invalid teacher-forcing loss")
            result.append(dict(correct=int(hit.sum()), loss_sum=total))
        return result


def forward(model, examples, pad_id, batch_size, max_batch_tokens, chunk_tokens, device="cuda"):
    results = [None] * len(examples)
    for batch in batches(examples, batch_size, max_batch_tokens):
        metrics = score_batch(model, batch, device, pad_id, chunk_tokens)
        for e, row in zip(batch, metrics, strict=True):
            results[e.record["index"]] = row
    return results


def write_group(path, input_sha256, examples, metrics):
    """Hash check-only records identically in both modes and pool over tokens."""
    mask = sha256()
    with path.open("xb") as stream:
        for index, e in enumerate(examples):
            line = json_bytes(e.record) + b"\n"
            mask.update(line)
            if metrics is not None:
                line = json_bytes({**e.record, **metrics[index]}) + b"\n"
            stream.write(line)
    tokens = sum(e.record["target_tokens"] for e in examples)
    summary = dict(rows=len(examples), prompt_tokens=sum(e.record["prompt_tokens"] for e in examples),
                   target_tokens=tokens, input_sha256=input_sha256, output_sha256=sha256_file(path),
                   mask_sha256=mask.hexdigest())
    if metrics is not None:
        total = math.fsum(r["loss_sum"] for r in metrics)
        correct = sum(r["correct"] for r in metrics)
        summary.update(loss_sum=total, correct=correct, accuracy=correct / tokens, mean_loss=total / tokens)
    return summary


def data_paths(specs):
    paths = {}
    for spec in specs:
        name, _, path = spec.partition("=")
        if (not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", name)
                or name in paths or not Path(path).is_absolute()):
            raise ValueError("Expected distinct safe names and absolute input paths")
        paths[name] = Path(path)
    return paths


def load_model(path, family):
    import torch
    from transformers import AutoModelForCausalLM

    torch.manual_seed(17)
    model = AutoModelForCausalLM.from_pretrained(
        path, torch_dtype=torch.bfloat16, attn_implementation="flash_attention_2",
        local_files_only=True, trust_remote_code=False,
    ).to("cuda").eval()
    if (model.config.model_type != MODEL_TYPES[family] or model.config._attn_implementation != "flash_attention_2"
            or model.dtype != torch.bfloat16 or getattr(model.config, "pretraining_tp", 1) != 1):
        raise ValueError("Unexpected M1 decoder or LM head configuration")
    model.config.use_cache = False
    return model


def run(args):
    started = time.monotonic()
    paths = data_paths(args.data)
    tok_dir = args.tokenizer or args.model
    if not all(p.is_absolute() for p in (args.model, tok_dir, args.out)):
        raise ValueError("Use absolute model, tokenizer and output paths")
    if min(args.batch_size, args.max_batch_tokens, args.chunk_tokens) < 1:
        raise ValueError("Positive batch and projection sizes required")
    versions = verify_versions(VERSIONS)
    origin = json.loads(metadata.distribution("llamafactory").read_text("direct_url.json"))
    if origin.get("vcs_info", {}).get("commit_id") != LI_COMMIT:
        raise ValueError("LLaMA-Factory commit mismatch")
    config = (args.model / "config.json").read_bytes()
    if json.loads(config)["model_type"] != MODEL_TYPES[args.family]:
        raise ValueError("Model family mismatch")
    template = Path(__file__).parent / "templates" / (args.family + ".jinja")
    template_text = template.read_text()
    tokenizer_hashes = {file: sha256_file(tok_dir / file) for file in TOKENIZER_FILES if (tok_dir / file).is_file()}
    if not tokenizer_hashes:
        raise ValueError("Missing local tokenizer")
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out / "MANIFEST.json", dict(
        mode=args.mode, family=args.family, versions=versions, llamafactory_commit=LI_COMMIT,
        code_sha256=sha256_file(Path(__file__)), config_sha256=digest(config), tokenizer_sha256=tokenizer_hashes,
        template_sha256=sha256_file(template), cutoff_len=CUTOFF, train_on_prompt=False, packing=False,
        batch_size=args.batch_size, max_batch_tokens=args.max_batch_tokens, chunk_tokens=args.chunk_tokens,
        dtype="bfloat16", attention="flash_attention_2", cross_entropy="float32", reduction="float64",
        seed=17, groups=list(paths),
    ))
    tok, processor = encoder(tok_dir, args.family, template_text)
    prepared = {name: prepare(path, args.family, tok, processor, template_text) for name, path in paths.items()}
    checked = time.monotonic()
    model = load_model(args.model, args.family) if args.mode == "forward" else None
    loaded = time.monotonic()
    groups = {}
    for name, (input_hash, examples) in prepared.items():
        metrics = None
        if model is not None:
            metrics = forward(model, examples, tok.pad_token_id, args.batch_size, args.max_batch_tokens,
                              args.chunk_tokens)
        groups[name] = write_group(args.out / (name + ".jsonl"), input_hash, examples, metrics)
    summary = dict(mode=args.mode, family=args.family, groups=groups,
                   manifest_sha256=sha256_file(args.out / "MANIFEST.json"),
                   check_seconds=checked - started, load_seconds=loaded - checked,
                   wall_seconds=time.monotonic() - started)
    if model is not None:
        import torch
        summary["peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
    save(args.out / "SUMMARY.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "forward"))
    parser.add_argument("--family", choices=MODEL_TYPES, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path)
    parser.add_argument("--data", action="append", required=True, metavar="NAME=/path/to/data.jsonl")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--max-batch-tokens", type=int, default=16384)
    parser.add_argument("--chunk-tokens", type=int, default=1024)
    print(json.dumps(run(parser.parse_args()), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
