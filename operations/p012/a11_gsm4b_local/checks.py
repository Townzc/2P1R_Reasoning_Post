"""CPU verification with synthetic labels and the actual Qwen3.5 implementation."""

from __future__ import annotations

import copy
import tempfile
from pathlib import Path

from . import core as c


def tiny():
    import torch
    from transformers.models.qwen3_5.modeling_qwen3_5 import (
        Qwen3_5ForCausalLM,
        Qwen3_5TextConfig,
    )

    from . import adapter, phase

    c.need(not torch.cuda.is_initialized(), "CPU checks only")
    torch.manual_seed(12345)
    cfg = Qwen3_5TextConfig(
        vocab_size=128,
        hidden_size=64,
        intermediate_size=96,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=2,
        head_dim=16,
        linear_num_key_heads=2,
        linear_num_value_heads=4,
        linear_key_head_dim=16,
        linear_value_head_dim=16,
        layer_types=["linear_attention", "full_attention"],
        tie_word_embeddings=True,
        attention_dropout=0.0,
        rope_parameters={
            "rope_type": "default",
            "rope_theta": 10000.0,
            "mrope_section": [1, 1, 1],
            "partial_rotary_factor": 0.5,
        },
    )
    cfg._attn_implementation = "sdpa"
    base = Qwen3_5ForCausalLM(cfg)
    model = copy.deepcopy(base)
    mods, totals = adapter.attach(model, rank=4)
    c.need(len(mods) == 14 and all(n > 0 for n in totals.values()), "Missing tiny layer")
    params = phase.parameters(model)
    frozen = {k: v.detach().clone() for k, v in model.named_parameters() if not v.requires_grad}
    items = [[list(range(1, k + 8)), k % 4 + 1] for k in range(8)]
    ids, pos, gold = adapter.microbatch(items, "cpu")
    with torch.no_grad():
        ref = base(input_ids=ids, use_cache=False).logits
        raw = model.model(input_ids=ids, use_cache=False).last_hidden_state
        logits = model.lm_head(raw)
        torch.testing.assert_close(logits, ref, rtol=0, atol=0)
        target = torch.full_like(ids, -100)
        for i, (seq, first) in enumerate(items):
            target[i, first - 1 : len(seq) - 1] = torch.tensor(seq[first:])
            # Right padding must not affect real positions, including the last supervised one.
            single = base(input_ids=torch.tensor([seq[:-1]]), use_cache=False).logits
            torch.testing.assert_close(logits[i, : len(seq) - 1], single[0], atol=2e-5, rtol=2e-5)
        c.need(
            torch.equal(torch.where(target.flatten() != -100)[0], pos)
            and torch.equal(target.flatten()[pos], gold),
            "Wrong shifted positions",
        )
        dense = torch.nn.functional.cross_entropy(ref.flatten(0, 1), target.flatten())
    x = {"training": items, "batches": [list(range(8))], "rates": {"L": [0.001]}}
    opt = phase.optimizer(params, False)
    result = phase.step(model, params, opt, x, "L", 0, "cpu")
    c.need(abs(dense.item() - result["loss"]) < 2e-6 and result["grad_norm"] > 0, "Batch scaling")
    c.need(all(torch.equal(model.get_parameter(n), v) for n, v in frozen.items()), "Modified base")
    c.need(
        all(p.grad is not None and torch.isfinite(p.grad).all().item() for p in params.values()),
        "Missing or infinite gradient",
    )
    c.need(all(p.abs().sum() > 0 for m in mods.values() for p in m.up), "No learning")
    with torch.no_grad():
        for op in mods.values():
            inpt = torch.randn(2, 3, op.base.in_features)
            weight = op.merged()
            torch.testing.assert_close(
                op(inpt), torch.nn.functional.linear(inpt, weight), rtol=2e-5, atol=2e-5
            )
        c.need(
            not torch.equal(model.lm_head.merged(), model.model.embed_tokens.weight),
            "The head must be untied on export",
        )
    with tempfile.TemporaryDirectory() as root:
        root = Path(root)
        for k in (64, 128, 192):
            phase.checkpoint(root, "R", k, params, opt)
        files = sorted(p.name for p in root.glob("*.pt"))
        c.need(files == ["state-128.pt", "state-192.pt"], "Checkpoint rotation")
        saved = torch.load(root / files[-1], map_location="cpu", weights_only=True)
        c.need(
            saved["step"] == 192 and all(torch.equal(saved["lora"][k], v) for k, v in params.items()),
            "Adapter state differs",
        )
        opt2 = phase.optimizer(params, False)
        opt2.load_state_dict(saved["optimizer"])
        for p in params.values():
            for key in ["step", "exp_avg", "exp_avg_sq"]:
                torch.testing.assert_close(opt.state[p][key], opt2.state[p][key], rtol=0, atol=0)
    c.need(not torch.cuda.is_initialized(), "Unexpected GPU")
    return {
        "tiny_layers": 2,
        "projections": len(mods),
        "synthetic_rows": 8,
        "zero_delta_exact": True,
        "padding_and_supervision": True,
        "normalized_two_parts": True,
        "frozen_base": True,
        "gradients": True,
        "separate_output": True,
        "merge_and_rotate": True,
        "optimizer_round_trip": True,
        "cuda_initialized": False,
    }


def rounding():
    import torch

    from . import adapter, quality

    c.need(not torch.cuda.is_initialized(), "CPU only")

    def gen(seed=quality.SEED):
        return torch.Generator(device="cpu").manual_seed(seed)

    # Four interior points on the same BF16 grid, reflected around zero.
    offsets = torch.tensor([0.0, 0.125, 0.25, 0.5, 0.75, 0.875, 1.0], dtype=torch.float64)
    w = 1.0 + offsets / 128
    full = torch.cat([w, -w]).repeat(100000, 1)
    rounded = adapter.stochastic(full, gen())
    c.need(torch.equal(rounded, adapter.stochastic(full, gen())), "RNG not replayable")
    c.need(not torch.equal(rounded, adapter.stochastic(full, gen(999))), "No seed effect")
    converted = (rounded.double().abs() - 1) * 128
    c.need(
        ((converted == 0) | (converted == 1)).all().item() and (rounded.sign() == full.sign()).all().item(),
        "Rounded outside brackets",
    )
    error = (converted.mean(0) - offsets.repeat(2)).abs().max().item()
    c.need(error < 0.006, "Biased grid frequency")
    grid = torch.tensor(
        [0.0, -0.0, 2.0**-126, -(2.0**-126), -0.5, 0.25, 1.0, -1.0, 4.0, -4.0], dtype=torch.float64
    )
    c.need(torch.equal(adapter.stochastic(grid, gen()).double(), grid), "Representable input changed")
    # The three fused slices are given different signed updates.
    base = torch.nn.Linear(128, 512, bias=False, dtype=torch.bfloat16)
    rng = gen()
    base.weight.data.fill_(0.0625)
    op = adapter.Project(base, [128, 128, 256], rng, rank=4)
    for i, (a, b) in enumerate(zip(op.down, op.up, strict=True)):
        a.data.fill_(1 / 128)
        b.data.fill_([0.005, -0.002, 0.006][i])
    result = op.merged(gen())
    delta = torch.cat([b.double() @ a.double() for a, b in zip(op.down, op.up, strict=True)])
    expected = torch.stack([((result.double() - base.weight.double()) * delta).sum(), delta.square().sum()])
    dot, norm = op.retention(result)
    torch.testing.assert_close(torch.tensor([dot, norm], dtype=torch.float64), expected)
    c.need(0.98 <= dot / norm <= 1.02, "Fused projection attenuation")
    near = (base.weight.double() + delta).to(torch.bfloat16)
    c.need(op.retention(near)[0] == 0.0, "Synthetic sensitivity control")
    c.need(not torch.cuda.is_initialized(), "Unexpected device")
    return {
        "cuda_initialized": False,
        "reproducible": True,
        "other_seed_changes_draws": True,
        "seed": quality.SEED,
        "rows": len(full),
        "max_abs_frequency_error": error,
        "bracketed": True,
        "fused_retention": dot / norm,
        "nearest_retention": 0.0,
        "exact_grid": True,
    }


def real(base):
    import torch

    from . import adapter

    c.need(not torch.cuda.is_initialized(), "CPU only")
    model, mods, totals = adapter.load(base, "cpu")
    with torch.inference_mode():
        h = model.model(input_ids=torch.tensor([[1, 3, 7, 2]]), use_cache=False).last_hidden_state
        out = model.lm_head(h[0, -1])
        c.need(
            list(out.shape) == [248320] and torch.isfinite(out).all().item() and out.dtype == torch.bfloat16,
            "Real forward smoke failed",
        )
    c.need(len(mods) == 201 and not torch.cuda.is_initialized(), "Unexpected GPU or module count")
    from safetensors import safe_open

    from . import gate

    assets = gate.confirm_assets(base, gate.STAGE / "assets.json")
    checked = 0
    with tempfile.TemporaryDirectory(dir=base.parent) as temp:
        target = Path(temp) / "zero"
        adapter.export(base, target, mods)
        idx = c.read(target / "model.safetensors.index.json")["weight_map"]
        original = c.read(base / "model.safetensors.index.json")["weight_map"]
        c.need(set(idx) == set(original) | {"lm_head.weight"} and len(idx) == 739, "Export index")
        config = c.read(target / "config.json")
        c.need(
            not config["tie_word_embeddings"] and not config["text_config"]["tie_word_embeddings"],
            "Head remained tied",
        )
        for shard in sorted(set(original.values())):
            with (
                safe_open(base / shard, framework="pt") as old,
                safe_open(target / shard, framework="pt") as new,
            ):
                c.need(set(old.keys()) == set(new.keys()), "Export inventory")
                for k in sorted(old.keys()):
                    c.need(torch.equal(old.get_tensor(k), new.get_tensor(k)), "Zero-delta merge drift")
                    checked += 1
        with safe_open(target / idx["lm_head.weight"], framework="pt") as f:
            c.need(
                torch.equal(f.get_tensor("lm_head.weight"), model.model.embed_tokens.weight),
                "Unadapted head mismatch",
            )
            checked += 1
        c.need(checked == 739, "Missing export tensor")
        reloaded = adapter.load(target, "cpu", reloaded=True)
        with torch.inference_mode():
            hh = reloaded.model(input_ids=torch.tensor([[1, 3, 7, 2]]), use_cache=False).last_hidden_state
            check = reloaded.lm_head(hh[0, -1])
            torch.testing.assert_close(check, out, atol=0, rtol=0)
        c.need(not torch.cuda.is_initialized(), "Unexpected GPU")
    return {
        "verified_files": assets,
        "zero_export_tensors": checked,
        "untied_zero_forward_exact": True,
        "language_tensors": 426,
        "modules": len(mods),
        "trainable": totals,
        "finite_forward": True,
        "synthetic_tokens": 4,
        "cuda_initialized": False,
    }


def inference(base):
    import torch
    from vllm import SamplingParams
    from vllm.config import CompilationConfig
    from vllm.engine.arg_utils import EngineArgs
    from vllm.model_executor.models.qwen3_5 import Qwen3_5ForConditionalGeneration
    from vllm.tokenizers import get_tokenizer
    from vllm.transformers_utils.config import get_config

    from . import phase

    conf = get_config(str(base), trust_remote_code=False)
    c.need(conf.architectures == [Qwen3_5ForConditionalGeneration.__name__], "Wrong vLLM model")
    engine = EngineArgs(**phase.engine_kwargs(base))
    tokenizer = get_tokenizer(str(base), trust_remote_code=False)
    c.need(engine.max_num_seqs == 8 and tokenizer.eos_token_id == c.EOS, "Unexpected engine or tokenizer")
    CompilationConfig(**phase.engine_kwargs(base)["compilation_config"])
    sp = SamplingParams(**phase.sample_kwargs(0))
    sp.update_from_generation_config({}, c.EOS)
    c.need(
        sp.eos_token_id is None and sp.stop_token_ids == [c.EOS] and not torch.cuda.is_initialized(),
        "Sampling stop rules",
    )
    return {
        "engine_arguments": True,
        "tokenizer": True,
        "config": conf.model_type,
        "sampling_parameters": True,
        "stop_id": c.EOS,
        "cuda_initialized": False,
    }


if __name__ == "__main__":
    import sys

    fun = {"tiny": tiny, "real": real, "inference": inference, "rounding": rounding}[sys.argv[1]]
    print(c.enc(fun(*(Path(k) for k in sys.argv[2:]))).decode(), end="")
