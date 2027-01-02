"""One child process per phase. The parent holds the same GPU lock as C1/B/S1."""

from __future__ import annotations

import fcntl
import json
import math
import os
import sys
from importlib import metadata
from pathlib import Path

from . import core as c
from . import quality


def parameters(model):
    return {n: p for n, p in model.named_parameters() if p.requires_grad}


def optimizer(params, cuda):
    import torch

    return torch.optim.AdamW(
        list(params.values()), lr=1.0, betas=(0.9, 0.999), eps=1e-8, weight_decay=0.0, fused=cuda
    )


def step(model, params, opt, x, arm, i, device):
    """Sum over supervised positions, divide once by the count for all eight rows."""
    import torch

    from . import adapter

    batch = x["batches"][i]
    lr = x["rates"][arm][i]
    items = [x["training"][j] for j in batch]
    n = sum(len(ids) - start for ids, start in items)
    opt.zero_grad(set_to_none=True)
    opt.param_groups[0]["lr"] = lr
    parts = []
    used = 0
    for half in (items[:4], items[4:]):
        loss, count = adapter.loss(model, half, device)
        (loss / n).backward()
        parts.append(loss.detach())
        used += count
    c.need(used == n and len(batch) == 8, "Normalization or batch changed")
    c.need(all(p.grad is not None for p in params.values()), "Missing projected gradient")
    norm = torch.nn.utils.clip_grad_norm_(list(params.values()), 1.0, error_if_nonfinite=True)
    mean = (sum(parts) / n).item()
    c.need(math.isfinite(mean) and mean >= 0, "Invalid loss")
    opt.step()
    return {
        "step": i + 1,
        "order_sha256": c.sha(c.enc(batch)),
        "targets": n,
        "lr": lr,
        "loss": mean,
        "grad_norm": norm.item(),
    }


def checkpoint(work, arm, k, params, opt):
    import torch

    c.need(k % 64 == 0 and 0 < k <= c.STEPS[arm], "Unexpected checkpoint")
    dest = work / f"state-{k}.pt"
    part = dest.with_suffix(".part")
    with part.open("xb") as f:
        torch.save(
            {
                "arm": arm,
                "step": k,
                "input_sha256": c.BOUND,
                "lora": params,
                "optimizer": opt.state_dict(),
                "cpu_rng": torch.get_rng_state(),
                "cuda_rng": torch.cuda.get_rng_state() if next(iter(params.values())).is_cuda else None,
            },
            f,
        )
        f.flush()
        os.fsync(f.fileno())
    os.link(part, dest)
    part.unlink()
    rec = {"step": k, "bytes": dest.stat().st_size, "sha256": c.digest(dest)}
    c.write(dest.with_suffix(".json"), rec)
    # Rotate only this run's redundant intermediate states, after the next two are durable.
    if k > 128:
        older = work / f"state-{k - 128}.pt"
        c.need(c.digest(older) == c.read(older.with_suffix(".json"))["sha256"], "State changed")
        older.unlink()
    return rec


def line(f, obj):
    f.write(c.enc(obj))
    f.flush()
    os.fsync(f.fileno())


def train(work, base, merged, arm, x):
    import torch
    from transformers.models.qwen3_5 import modeling_qwen3_5 as q

    from . import adapter

    c.need(q.chunk_gated_delta_rule is not None, "FLA Gated Delta kernel unavailable")
    c.need(torch.cuda.device_count() == 1, "Expected a single visible card")
    torch.manual_seed(c.SEED)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    model, modules, totals = adapter.load(base, "cuda")
    model.train()
    params = parameters(model)
    c.need(
        len(modules) == 201
        and sum(p.numel() for p in params.values()) == sum(c.ADAPTER.values())
        and all(p.dtype == torch.float32 for p in params.values()),
        "Unexpected trainable weights",
    )
    opt = optimizer(params, True)
    states = []
    with (work / "train.jsonl").open("xb") as f:
        for i in range(c.STEPS[arm]):
            row = step(model, params, opt, x, arm, i, "cuda")
            line(f, row)
            if (i + 1) % 64 == 0:
                states.append(checkpoint(work, arm, i + 1, params, opt))
                print(arm, "saved", i + 1, flush=True)
    c.check_training(list(map(json.loads, (work / "train.jsonl").read_bytes().splitlines())), x, arm)
    model.eval()
    opt.zero_grad(set_to_none=True)
    adapter.export(base, merged, modules)
    check = adapter.preflight(arm, x, model, modules, merged, "cuda")
    c.write(work / "MERGE.json", check)
    quality.check(check, arm)
    torch.cuda.synchronize()
    return {
        "arm": arm,
        "phase": "train",
        "counts": totals,
        "states": states,
        "fused_delta": True,
        "trace_sha256": c.digest(work / "train.jsonl"),
        "merge_sha256": c.digest(work / "MERGE.json"),
        "merged": {f.name: c.digest(f) for f in sorted(merged.iterdir())},
        "peak_bytes": torch.cuda.max_memory_allocated(),
    }


def sample_kwargs(i):
    return {
        "n": 1,
        "temperature": 0.0,
        "top_k": -1,
        "top_p": 1.0,
        "seed": c.SEED + i,
        "max_tokens": c.MAX_OUT,
        "stop_token_ids": [c.EOS],
        "ignore_eos": True,
        "detokenize": False,
    }


def engine_kwargs(merged):
    return {
        "model": str(merged),
        "dtype": "bfloat16",
        "tensor_parallel_size": 1,
        "seed": c.SEED,
        "max_model_len": 8192,
        "max_num_seqs": 8,
        "max_num_batched_tokens": 8192,
        "gpu_memory_utilization": 0.85,
        "enable_prefix_caching": False,
        "enforce_eager": False,
        "compilation_config": {"cudagraph_capture_sizes": [1, 2, 4, 8]},
        "generation_config": "vllm",
        "trust_remote_code": False,
        "limit_mm_per_prompt": {"image": 0, "video": 0},
        "disable_log_stats": True,
    }


def generate(work, arm, prompts, engine, sampling):
    """Write consecutive batches of token-only responses. No prompt or response is published."""
    raw = work / "answers.jsonl"
    count = 0
    with raw.open("xb") as f:
        for begin in range(0, len(prompts), 128):
            sub = prompts[begin : begin + 128]
            reqs = [{"prompt_token_ids": v} for v in sub]
            kwargs = [sampling(**sample_kwargs(begin + j)) for j in range(len(sub))]
            answers = engine.generate(reqs, sampling_params=kwargs, use_tqdm=False)
            for prompt, answer in zip(sub, answers, strict=True):
                c.need(
                    answer.finished and answer.prompt_token_ids == prompt and len(answer.outputs) == 1,
                    "Wrong prompt, multiple responses or partial answer",
                )
                value = answer.outputs[0]
                row = {
                    "index": count,
                    "seed": c.SEED + count,
                    "prompt_sha256": c.sha(c.enc(prompt)),
                    "tokens": list(value.token_ids),
                    "finish": value.finish_reason,
                    "stop": value.stop_reason,
                }
                c.check_output(row, count, prompt)
                line(f, row)
                count += 1
            print(arm, "generated", count, flush=True)
    c.need(count == c.N, "Incomplete evaluation")
    return {"arm": arm, "phase": "eval", "questions": count, "answers_sha256": c.digest(raw)}


def evaluate(work, merged, arm, x):
    fit = c.read(work / "train.json")
    quality.validate(work, fit, arm)
    c.need(
        fit["arm"] == arm
        and fit["trace_sha256"] == c.digest(work / "train.jsonl")
        and {p.name: c.digest(p) for p in merged.iterdir()} == fit["merged"],
        "Checkpoint changed",
    )
    from vllm import LLM, SamplingParams

    engine = LLM(**engine_kwargs(merged))
    return generate(work, arm, x["prompts"], engine, SamplingParams)


def entry(work, arm, phase, fd):
    from . import gate

    c.need(arm in c.ORDER and phase in ("train", "eval"), "Unregistered job")
    c.need(os.path.samestat(os.fstat(fd), gate.LOCK.stat()), "Wrong GPU lock")
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    root = work.parent
    c.need(work.name == arm and not work.is_symlink(), "Bad workspace")
    proof = c.read(root / "START.json")
    gate.verify_start(proof)
    c.need(
        c.read(root / "active.json")
        == {"arm": arm, "phase": phase, "parent": os.getppid(), "proof": c.sha(c.enc(proof))},
        "Wrong child",
    )
    ticket = proof["ticket"]
    gate.sources(ticket)
    env = ticket["environment"][phase]
    c.need(all(metadata.version(k) == v for k, v in env.items()), "Dependency mismatch")
    c.need(not (work / f"{phase}.json").exists(), "Duplicate phase")
    x = c.read(root.parent / "private" / "local4_private.json")
    c.verify_input(x, c.BOUND)
    base = Path(proof["base"])
    merged = Path(proof["scratch"]) / arm
    if phase == "train":
        result = train(work, base, merged, arm, x)
    else:
        result = evaluate(work, merged, arm, x)
    c.write(work / f"{phase}.json", dict(result, environment=env))


if __name__ == "__main__":
    os.umask(0o077)
    entry(Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]))
