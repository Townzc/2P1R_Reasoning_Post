"""Fixed independent A800 contrast. Nothing here can spend Tinker credits."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path

MODEL = "Qwen/Qwen3.5-4B"
REVISION = "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"
ORIGINAL = "9959e9d458fd80200f4720c5299344c9e6b72d50"
BOUND = "62a2a6ec20b8228d31c0039120c701887bc68b00831010bee0dd15e7f419e34e"
FAMILY = "p012_gsm4b_local_20261204"
TRAIN = "baf09b74d05cd0db68c2eca5691ae47e9ac4d19b16ca460f5bd91907bfe57e9e"
TEST = "5a9a4e2cae969a72cf7a71f6ce66059039c0f9e694ef689ab7d5fc86080f3176"
RATES = {"R": 4.905e-6, "L": 1.635e-4}
STEPS = {"R": 1024, "L": 128}
ORDER = ("R", "L")
SEED = 17
EOS = 248046
N = 1319
MAX_OUT = 4096
ADAPTER = {"mlp": 1130496 * 32, "attn": 897024 * 32, "unembed": 250880 * 32}
CAP_SECONDS = 62 * 3600
PLAN_SECONDS = 3600
LAST_START = "2027-01-04T00:00:00-08:00"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def enc(x):
    return (json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(path):
    path = Path(path)
    need(path.is_file() and not path.is_symlink(), "Invalid artifact")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(p):
    p = Path(p)
    need(p.is_file() and not p.is_symlink(), "Unbound input")
    return json.loads(p.read_bytes())


def write(path, value):
    raw = enc(value)
    path = Path(path)
    need(not path.is_symlink(), "Refusing linked output")
    if path.exists():
        need(path.read_bytes() == raw, "Existing record differs")
        return
    part = path.with_name(path.name + ".part")
    with part.open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.link(part, path)
    part.unlink()


def verify_input(x, expected):
    need(sha(enc(x)) == expected, "Input fingerprint changed")
    need(set(x) == {"training", "prompts", "batches", "rates"}, "Unexpected private fields")
    need(expected == BOUND, "Unregistered input")
    train, prompts = x["training"], x["prompts"]
    need(len(train) == 512 and len(prompts) == N, "Incomplete problem set")
    for ids, mask in train:
        need(type(mask) is int and 0 < mask < len(ids) <= 4096 and ids[-1] == EOS, "Loss mask or terminator")
        need(all(type(t) is int and 0 <= t < 248320 for t in ids), "Token range")
    need(sum(len(a) - 1 for a, _ in train) == 128004, "Training token mismatch")
    need(sum(len(a) - b for a, b in train) == 80401, "Loss width")
    need(max(map(len, prompts)) == 223 and sum(map(len, prompts)) == 126917, "Prompt drift")
    need(len(x["batches"]) == 1024, "Order length")
    for e in range(16):
        batches = x["batches"][e * 64 : (e + 1) * 64]
        need(sorted(i for row in batches for i in row) == list(range(512)), "Invalid permutation")
        need(all(len(row) == 8 for row in batches), "Batch width")
    for arm, total in STEPS.items():
        rates = x["rates"][arm]
        need(len(rates) == total, "Rate schedule length")
        for k, value in enumerate(rates):
            target = RATES[arm] * (1 + math.cos(math.pi * k / total)) / 2
            need(value > 0 and abs(value - target) < 1e-18, "Not the frozen schedule")


def check_output(row, i, prompt):
    need(set(row) == {"index", "seed", "prompt_sha256", "tokens", "finish", "stop"}, "Output fields")
    need(row["index"] == i and row["seed"] == SEED + i, "Wrong index or seed")
    need(row["prompt_sha256"] == sha(enc(prompt)), "Prompt identity")
    tokens = row["tokens"]
    need(isinstance(tokens, list) and 0 < len(tokens) <= MAX_OUT, "Sequence length")
    need(all(type(t) is int and 0 <= t < 248320 for t in tokens), "Invalid response token")
    need(EOS not in tokens[:-1], "Tokens after end of answer")
    if row["finish"] == "length":
        need(len(tokens) == MAX_OUT and row["stop"] is None and tokens[-1] != EOS, "Incorrect length stop")
    else:
        need(row["finish"] == "stop" and row["stop"] == EOS and tokens[-1] == EOS, "Unregistered terminator")


def check_training(rows, x, arm):
    need(len(rows) == STEPS[arm], "Incomplete training")
    for i, row in enumerate(rows):
        need(
            set(row) == {"step", "lr", "order_sha256", "targets", "loss", "grad_norm"}
            and all(type(row[k]) is int for k in ("step", "targets"))
            and all(type(row[k]) is float for k in ("loss", "grad_norm", "lr")),
            "Unexpected training fields",
        )
        batch = x["batches"][i]
        targets = sum(len(x["training"][j][0]) - x["training"][j][1] for j in batch)
        need(row["step"] == i + 1 and row["lr"] == x["rates"][arm][i], "Step mismatch")
        need(row["order_sha256"] == sha(enc(batch)) and row["targets"] == targets, "Batch mismatch")
        need(
            math.isfinite(row["loss"])
            and row["loss"] >= 0
            and math.isfinite(row["grad_norm"])
            and row["grad_norm"] >= 0,
            "Invalid optimizer trace",
        )
