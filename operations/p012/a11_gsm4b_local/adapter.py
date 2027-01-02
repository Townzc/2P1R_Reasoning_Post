"""Rank-32 LoRA on the language model, with independent deltas for fused Q, K and V."""

from __future__ import annotations

import math
import shutil
from pathlib import Path

import torch
import torch.nn.functional as F
from torch import nn

from .core import ADAPTER, SEED, need, read, write


class Project(nn.Module):
    """Frozen linear projection plus zero-initialized low-rank updates. Alpha/rank = 1."""

    def __init__(self, linear, outputs, generator, rank=32):
        super().__init__()
        need(
            isinstance(linear, nn.Linear) and linear.bias is None and sum(outputs) == linear.out_features,
            "Linear shape mismatch",
        )
        self.base = linear.requires_grad_(False)
        self.down, self.up = nn.ParameterList(), nn.ParameterList()
        d = linear.in_features
        for width in outputs:
            a = torch.empty(rank, d, dtype=torch.float32, device="cpu")
            a.uniform_(-1 / math.sqrt(d), 1 / math.sqrt(d), generator=generator)
            self.down.append(nn.Parameter(a.to(linear.weight.device)))
            self.up.append(
                nn.Parameter(torch.zeros(width, rank, dtype=torch.float32, device=linear.weight.device))
            )

    def forward(self, x):
        deltas = [
            F.linear(F.linear(x, a.to(x.dtype)), b.to(x.dtype))
            for a, b in zip(self.down, self.up, strict=True)
        ]
        return self.base(x) + (deltas[0] if len(deltas) == 1 else torch.cat(deltas, dim=-1))

    @torch.no_grad()
    def merged(self):
        # Only the output head is adapted. Its frozen weights may also back the input table.
        weight = self.base.weight
        out = torch.empty_like(weight, device="cpu")
        cursor = 0
        for a, b in zip(self.down, self.up, strict=True):
            for part in b.split(4096):
                sl = slice(cursor, cursor + len(part))
                out[sl].copy_((weight[sl].float() + part @ a).to(weight.dtype))
                cursor += len(part)
        need(cursor == len(weight), "Merge width")
        return out


def attach(model, rank=32, expected=None):
    model.requires_grad_(False)
    modules, totals = {}, {"mlp": 0, "attn": 0, "unembed": 0}
    generator = torch.Generator(device="cpu").manual_seed(SEED)

    def add(module, field, prefix, section, dims=None):
        layer = getattr(module, field)
        wrapper = Project(layer, dims or [layer.out_features], generator, rank=rank)
        name = prefix + field + ".weight"
        need(name not in modules, "Duplicate projection")
        setattr(module, field, wrapper)
        modules[name] = wrapper
        totals[section] += sum(q.numel() for q in wrapper.parameters() if q.requires_grad)

    for i, layer in enumerate(model.model.layers):
        prefix = f"model.language_model.layers.{i}."
        if hasattr(layer, "linear_attn"):
            a = layer.linear_attn
            add(a, "in_proj_qkv", prefix + "linear_attn.", "attn", [a.key_dim, a.key_dim, a.value_dim])
            for field in ("in_proj_z", "out_proj"):
                add(a, field, prefix + "linear_attn.", "attn")
        else:
            for field in ("q_proj", "k_proj", "v_proj", "o_proj"):
                add(layer.self_attn, field, prefix + "self_attn.", "attn")
        for field in ("gate_proj", "up_proj", "down_proj"):
            add(layer.mlp, field, prefix + "mlp.", "mlp")
    add(model, "lm_head", "", "unembed")
    if expected is not None:
        need(totals == expected, "LoRA parameter counts changed")
    need(
        sum(totals.values()) == sum(q.numel() for q in model.parameters() if q.requires_grad),
        "Unexpected trainable parameters",
    )
    return modules, totals


def load(model_dir, device):
    """The 426 language tensors are mapped explicitly. Vision and MTP are excluded."""
    from safetensors import safe_open
    from transformers.initialization import no_init_weights
    from transformers.models.qwen3_5.modeling_qwen3_5 import (
        Qwen3_5ForCausalLM,
        Qwen3_5TextConfig,
    )

    cfg = read(model_dir / "config.json")["text_config"]
    need(cfg["tie_word_embeddings"] and cfg["num_hidden_layers"] == 32, "Unexpected Qwen config")
    cfg = Qwen3_5TextConfig(**cfg)
    cfg._attn_implementation = "sdpa"
    dtype = torch.get_default_dtype()
    try:
        torch.set_default_dtype(torch.bfloat16)
        with no_init_weights():
            model = Qwen3_5ForCausalLM(cfg)
    finally:
        torch.set_default_dtype(dtype)
    index = read(model_dir / "model.safetensors.index.json")["weight_map"]
    tensors = {}
    for shard in sorted(set(index.values())):
        need(Path(shard).name == shard, "Shard name")
        with safe_open(model_dir / shard, framework="pt", device="cpu") as f:
            need(set(f.keys()) == {k for k, v in index.items() if v == shard}, "Shard index drift")
            for key in sorted(f.keys()):
                if key.startswith("model.language_model."):
                    dst = key.replace("model.language_model.", "model.", 1)
                    tensors[dst] = f.get_tensor(key)
    need(len(tensors) == 426 and "lm_head.weight" not in index, "Unexpected tensor count")
    tensors["lm_head.weight"] = tensors["model.embed_tokens.weight"]
    model.load_state_dict(tensors, strict=True, assign=True)
    model.lm_head.weight = model.model.embed_tokens.weight
    # Preserve the checkpoint's FP32 decay terms and linear-attention norms.
    full = {k for k, t in tensors.items() if t.dtype == torch.float32}
    need(
        len(full) == 48 and all(k.endswith((".linear_attn.A_log", ".linear_attn.norm.weight")) for k in full),
        "Precision inventory",
    )
    need(all(t.dtype == torch.bfloat16 for k, t in tensors.items() if k not in full), "Base dtype")
    model.to(device=device)
    need(model.model.rotary_emb.inv_freq.dtype == torch.float32, "RoPE precision")
    need(model.lm_head.weight.data_ptr() == model.model.embed_tokens.weight.data_ptr(), "Tied input")
    modules, totals = attach(model, expected=ADAPTER)
    return model, modules, totals


def microbatch(items, device):
    """Right padding follows the final supervised token. Loss positions predict tokens 1 through n."""
    n = max(len(t) - 1 for t, _ in items)
    n = ((n + 63) // 64) * 64
    full = [ids[:-1] + [0] * (n - len(ids) + 1) for ids, _ in items]
    positions = [i * n + j - 1 for i, (ids, start) in enumerate(items) for j in range(start, len(ids))]
    labels = [t for ids, start in items for t in ids[start:]]
    need(len(positions) == len(labels) > 0, "Invalid supervised mask")
    return tuple(torch.tensor(a, dtype=torch.long, device=device) for a in (full, positions, labels))


def loss(model, items, device):
    ids, ix, gold = microbatch(items, device)
    # All operations are causal. Padding to the right cannot feed an earlier supervised state.
    states = model.model(input_ids=ids, use_cache=False, return_dict=True).last_hidden_state
    selected = states.flatten(0, 1).index_select(0, ix)
    logits = model.lm_head(selected)
    return F.cross_entropy(logits.float(), gold, reduction="sum"), len(gold)


@torch.no_grad()
def export(model_dir, target, modules):
    """Materialize a temporary BF16 checkpoint for one greedy evaluation."""
    from safetensors import safe_open
    from safetensors.torch import save_file

    index = read(model_dir / "model.safetensors.index.json")["weight_map"]
    need(set(modules) - {"lm_head.weight"} <= set(index), "Unbound adapted layer")
    target.mkdir(mode=0o700)
    for p in model_dir.iterdir():
        if p.name not in ("config.json", "model.safetensors.index.json") and p.name not in index.values():
            need(p.is_file() and not p.is_symlink(), "Unexpected asset")
            shutil.copyfile(p, target / p.name)
    config = read(model_dir / "config.json")
    config["tie_word_embeddings"] = config["text_config"]["tie_word_embeddings"] = False
    write(target / "config.json", config)
    total = 0
    for shard in sorted(set(index.values())):
        values = {}
        with safe_open(model_dir / shard, framework="pt", device="cpu") as f:
            for key in sorted(f.keys()):
                values[key] = modules[key].merged() if key in modules else f.get_tensor(key)
            total += sum(v.numel() * v.element_size() for v in values.values())
            save_file(values, target / shard, metadata={"format": "pt"})
        del values
    head = modules["lm_head.weight"].merged()
    index["lm_head.weight"] = "local-output-head.safetensors"
    save_file({"lm_head.weight": head}, target / index["lm_head.weight"], metadata={"format": "pt"})
    write(
        target / "model.safetensors.index.json",
        {"metadata": {"total_size": total + head.numel() * head.element_size()}, "weight_map": index},
    )
