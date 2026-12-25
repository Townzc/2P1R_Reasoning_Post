"""Independent checks of review packet B v3 (Note 1), from public files only.

Usage: python review_a11_note1.py ROOT OUTPUT.json
ROOT is a checkout at c3e5de696 holding experiments/, operations/ and reports/. No model is used.
"""
import hashlib
import importlib
import json
import os
from pathlib import Path
import random
import sys
import zipfile

import numpy as np

ROOT, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
R = ROOT / "reports/p012_20261111"
V, E = R / "amendment11_addendum9_review_b_v3", R / "amendment11_addendum9_results_v1"
sha = lambda b: hashlib.sha256(b).hexdigest()
load = lambda p: json.loads(Path(p).read_bytes())
checks, info = {}, {}
bind = load(V / "BINDINGS.json")
checks["every bound source, input and test file matches its hash"] = all(
    sha((ROOT / f).read_bytes()) == h for k in ("source_sha256", "input_sha256", "test_sha256") for f, h in bind[k].items())

# 1. The seven criteria, compared with the text in the note.
want = {"N1-a": (.80, "85%"), "N1-b": (.80, "97%"), "N1-c": (.75, "< L"), "N2-a": (.75, "25%"),
        "N2-b": (.40, "3 percentage"), "N3-a": (.75, "3 percentage"), "N3-b": (.85, "[-3, 3]")}
pred = load(V / "PREDICTIONS.json")["predictions"]
checks["seven frozen predictions keep their thresholds and confidences"] = set(pred) == set(want) and all(
    pred[k]["confidence"] == c and t in pred[k]["criterion"] for k, (c, t) in want.items())

# 2. Replay targets against the published evidence and receipts.
before = load(V / "BEFORE_NOTE.json")["pre_note_endpoints"]
rebuild = importlib.import_module("operations.p012.a11_note1_rebuild")
ok, pins = len(before) == 14, True
for name, ref in before.items():
    with zipfile.ZipFile(E / "evidence" / (name + ".zip")) as z:
        inv = json.loads(z.read("training/CHECKPOINT_FILES.json"))
        gen = json.loads(z.read("greedy/generation/MANIFEST.json"))
        if name in rebuild.PINS:
            man, state = rebuild.PINS[name]
            text = json.dumps(gen) + z.read("training/MANIFEST.json").decode()
            pins &= sha(z.read("training/checkpoint/trainer_state.json")) == state
            info.setdefault("native manifest hash found in public evidence", {})[name] = man in text
    ok &= {x["path"]: x["sha256"] for x in inv if x["path"].endswith(".safetensors")} == ref["original_shards"]
    receipt = E / "retirements" / (name + ".json")
    ok &= sha(receipt.read_bytes()) == ref["receipt_sha256"]
    ok &= {x["path"]: x["sha256"] for x in load(receipt)["shards"]} == ref["original_shards"]
checks["14 replay targets equal the published shard hashes and deletion receipts"] = ok
checks["eight pinned training traces equal the published ones"] = pins and len(rebuild.PINS) == 8

# 3. Masks and sampling seeds.
data_text = (R / "amendment11_addendum9_review_a_v1/DATA.json").read_text()
masks = {f: load(V / f"MASK_{f}_SUMMARY.json")["groups"] for f in ("qwen", "llama3")}
names = {f"{t}_{d}" for t in ("gsm8k", "math") for d in (20261203, 20261204, 20261205)} | {"gsm8k_held", "math_held"}
checks["token-accuracy inputs are the accepted 512-row files for all six draws"] = all(
    set(g) == names and all(v["input_sha256"] in data_text for k, v in g.items() if not k.endswith("held")) for g in masks.values())
checks["both students score the same rows"] = all(masks["qwen"][k]["input_sha256"] == masks["llama3"][k]["input_sha256"] for k in names)
info["encodings compared"] = sum(v["rows"] for g in masks.values() for v in g.values())
seeds = load(V / "M3_SEEDS.json")["seed_by_question_id"]
checks["one published sampling seed per MATH question"] = list(seeds) == [f"math/test/{i:04d}" for i in range(5000)] and \
    list(seeds.values()) == [20261203 + i for i in range(5000)]

# 4. The seven decisions, recomputed by a second implementation on synthetic records near every threshold.
an = importlib.import_module("operations.p012.a11_note1_analysis")
DR, MODELS, TASKS = an.DRAWS, tuple(an.c1.MODELS), ("gsm8k", "math")
LL = next(m for m in MODELS if "llama" in m)
an.c1.REPLICATES = 512  # Shorter resampling for this comparison only.
ids = {t: [f"{t}/{i}" for i in range(an.c1.N[t])] for t in TASKS}


def boot(diff):
    rng = np.random.Generator(np.random.PCG64(an.c1.SEED))
    x = np.asarray(diff, float)
    values, counts = np.unique(x, return_counts=True)
    means = [float(x[rng.integers(0, len(x), len(x))].mean()) for _ in range(400)]
    return np.quantile(means, [.025, .975]) * 100


def one(seed):
    g = np.random.default_rng(seed)
    rows, core, m2, truth = [], [], [], {}
    pool = {}
    for t in TASKS:
        for m in MODELS:
            for d in DR:
                for arm, e, mid, held in (("L", 2, 85.2, 80), ("R", 8, 97.2, 80), ("R", 16, 99, 79.7), ("P", 2, 80, 82), ("K8", 2, 80, 82)):
                    n = {"train": int(g.integers(60000, 90000)), "held": 70000}
                    acc = {"train": mid + g.normal(0, .8), "held": held + g.normal(0, .4)}
                    split = {s: dict(target_tokens=n[s], correct=int(round(n[s] * min(acc[s], 100) / 100)), loss_sum=1.) for s in n}
                    row = dict(task=t, model=m, draw=d, arm=arm, lr=3e-6, epoch=e, identity="original", m1=split)
                    if t == "math" and e == (16 if arm == "R" else 2):
                        p = {"L": .27, "R": .235, "P": .285, "K8": .27}[arm] + g.normal(0, .004)
                        row["m3"] = dict(zip(ids[t], (g.random(5000) < p).astype(int).tolist()))
                    rows.append(row)
                    for s in n:
                        a = pool.setdefault((t, m, arm, e, s), [0, 0])
                        a[0] += split[s]["correct"]; a[1] += n[s]
                for lr in an.c1.GRIDS[t]:
                    core.append(dict(task=t, model=m, draw=d, arm="L", lr=lr, epoch=2, val_correct=int(g.integers(100, 140)) if t == "math" else 300,
                                     greedy=dict(zip(ids[t], (g.random(len(ids[t])) < .285).astype(int).tolist())), training_seed=17))
            val = {p: int(g.integers(120, 124)) for p in an.PROMPTS}
            m2.append(dict(task=t, model=m, validation=val, selected=next(p for p in an.PROMPTS if val[p] == max(val.values())),
                           test_correct=int(g.integers(int(.245 * len(ids[t])), int(.262 * len(ids[t]))))))
    rate = lambda *k: pool[k][0] / pool[k][1]
    pairs = [(t, m) for t in TASKS for m in MODELS]
    truth["N1-a"] = all(rate(t, m, "L", 2, "train") >= .85 for t, m in pairs)
    truth["N1-b"] = all(rate(t, m, "R", 8, "train") >= .97 for t, m in pairs)
    truth["N1-c"] = all(rate(t, m, "R", 16, "held") < rate(t, m, "L", 2, "held") for t, m in pairs)
    base = next(x["test_correct"] for x in m2 if (x["task"], x["model"]) == ("math", LL)) / 5000
    truth["N2-a"] = base >= .25
    s = {(r["draw"], r["arm"]): np.array(list(r["m3"].values())) for r in rows if "m3" in r and r["model"] == LL}
    lr_, pl = (np.mean([s[d, a].astype(int) - s[d, b] for d in DR], axis=0) for a, b in (("L", "R"), ("P", "L")))
    truth["N3-b"] = abs(pl.mean() * 100) <= 3 + 1e-12
    truth["_LR"] = lr_
    got = an.analyze(rows, core, m2)
    sel = got["m2"]["settings"]
    primary = next(x for x in sel if (x["task"], x["model"]) == ("math", LL))["primary_L"]
    if primary:
        byd = {}
        for d in DR:
            c = {r["lr"]: r for r in core if (r["task"], r["model"], r["draw"]) == ("math", LL, d)}
            top = max(x["val_correct"] for x in c.values())
            byd[d] = [lr for lr, x in c.items() if x["val_correct"] == top]
        hit = sum(sum(next(r for r in core if (r["task"], r["model"], r["draw"], r["lr"]) == ("math", LL, d, primary["selected_rates"][d]))["greedy"].values()) for d in DR)
        info["selected rate always a validation maximum"] = info.get("selected rate always a validation maximum", True) and all(primary["selected_rates"][d] in byd[d] for d in DR)
        truth["N2-b"] = hit / 15000 - base >= .03 - 1e-12
    else:
        truth["N2-b"] = None
    lo, hi = boot(lr_)
    truth["N3-a"] = lr_.mean() * 100 >= 3 - 1e-12 and (lo > 0 or hi < 0)
    truth.pop("_LR")
    return truth, got["predictions"]


differences, seen = 0, {}
for k in range(24):
    a, b = one(k)
    for name in want:
        seen.setdefault(name, []).append(b[name])
        differences += (a[name] is None) != (b[name] is None) or (a[name] is not None and bool(a[name]) != bool(b[name]))
checks["second implementation gives the same seven decisions on 24 synthetic sets"] = differences == 0
info["share decided true on the synthetic sets"] = {k: f"{sum(x is True for x in v)}/{len(v)}" for k, v in seen.items()}
checks = {k: bool(v) for k, v in checks.items()}
OUT.write_text(json.dumps({"passed": sum(checks.values()), "total": len(checks), "checks": checks, "info": info}, indent=1, ensure_ascii=False) + "\n")
print(sum(checks.values()), "of", len(checks), "passed")
