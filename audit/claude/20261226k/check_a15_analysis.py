"""Second implementation of the T8 rate choice, contrasts and decisions.   python -B check_a15_analysis.py CHECKOUT [ANALYSIS.json]

Reads only per-question rows and training traces (T4, T1 and T8 folders).  Works on the rehearsal and later on the real results.
"""
import json, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; NEW, OLD = ROOT/"amendment11_addendum15_results_v1", ROOT/"amendment11_addendum11_results_v1"
published = json.loads(Path(sys.argv[2] if len(sys.argv) > 2 else NEW/"analysis/ANALYSIS.json").read_text())
LOW, TASKS, N = 1.635e-5, ("gsm8k", "math"), dict(gsm8k=1319, math=5000)
rows = lambda p: [json.loads(x) for x in p.read_text().splitlines()]
bits = lambda folder, split="greedy": [int(r["correct"]) for r in rows(folder/(split+".jsonl"))]
t8 = lambda task, arm, tag: NEW/f"a11_15_t8_4b_{task}_{arm.lower()}_{tag}"
TAG = {1.635e-4: "lr1635em7", 4.905e-5: "lr4905em8"}
wrong, out = [], {}


def expect(name, mine, theirs, tol=1e-9):
    same = mine == theirs if mine is None or theirs is None or not isinstance(mine, (int, float)) or isinstance(mine, bool) else abs(mine-theirs) <= tol
    if not same: wrong.append(name)
    out[name] = [mine, theirs] if not same else mine


def contrast(name, x, y, theirs):
    """x, y: lists of per-seed answer vectors in question order."""
    if x is None or y is None: return expect(name, None, theirs)
    d = sum(np.array(a, float)-np.array(b, float) for a, b in zip(x, y, strict=True))/len(x); n = len(d); rng = np.random.Generator(np.random.PCG64(20261217))
    boot = np.array([d[rng.integers(0, n, n)].mean() for _ in range(10000)])*100; lo, hi = np.quantile(boot, [.025, .975]); per = [sum(a)-sum(b) for a, b in zip(x, y)]
    for k, v in (("delta_pp", 100*d.mean()), ("lower95_pp", lo), ("upper95_pp", hi), ("net_correct", sum(per))): expect(f"{name} {k}", round(float(v), 9), round(theirs[k], 9))
    clear = abs(sum(per))*100 >= 3*n*len(per) and (lo > 0 or hi < 0) and (all(p > 0 for p in per) or all(p < 0 for p in per)); same = lo > -3 and hi < 3
    expect(name+" label", None if len(per) == 1 else "clear" if clear else "equivalent" if same else "indeterminate", theirs["classification"])
    return 100*sum(per)/(n*len(per)), sum(per), n*len(per)


low, gain, near, own, loss = {}, {}, {}, {}, {}
for task in TASKS:
    p = published["short"][task]; low[task] = {}
    for arm in "RP":
        f = t8(task, arm, "low_s17"); low[task][arm] = bits(f) if (f/"RESULT.json").is_file() else None
    last = rows(t8(task, "R", "low_s17")/"TRAIN.jsonl")[-64:]; k = sum(int(r["target_tokens"]) for r in last)
    loss[task] = math.fsum(r["loss"]*r["target_tokens"] for r in last)/k; expect(task+" last-pass loss", loss[task], float(p["last_pass_loss"]), 1e-12)
    before = bits(OLD/f"a11_11_t4_4b_{task}_r_lr4905em8_s17")
    gain[task] = contrast(task+" R gain", [low[task]["R"]], [before], p["gain"]); near[task] = contrast(task+" P-R at the low rate", [low[task]["P"]], [low[task]["R"]], p["low_P_minus_R"])
    chosen = {}
    for arm in "RPL":
        counts = {lr: sum(bits(OLD/f"a11_11_t4_4b_{task}_{arm.lower()}_{t}_s17", "holdout500")) for lr, t in TAG.items()}
        counts[4.905e-4] = sum(bits(OLD/f"a11_11_t4_4b_{task}_{arm.lower()}_prior_s17", "holdout500"))
        if arm != "L": counts[LOW] = sum(bits(t8(task, arm, "low_s17"), "holdout500"))
        best = min(lr for lr in counts if counts[lr] == max(counts.values())); g = published["selected"][task][arm]; f = t8(task, arm, "selected_s29")
        out[f"{task} {arm} validation"] = {f"{lr:g}": n for lr, n in sorted(counts.items())}
        if not (f/"RESULT.json").is_file(): expect(f"{task} {arm} missing", None, g); chosen[arm] = None; continue
        expect(f"{task} {arm} rate", best, g["selected"], 0); first = rows(f/"TRAIN.jsonl")[0]["learning_rate"]; expect(f"{task} {arm} rate used by seed 29", best, first, 0)
        assert best != 4.905e-4, "read the archive for the first rate"
        chosen[arm] = [low[task][arm] if best == LOW else bits(OLD/f"a11_11_t4_4b_{task}_{arm.lower()}_{TAG[best]}_s17"), bits(f)]
        for key, v in (("seed17", chosen[arm][0]), ("seed29", chosen[arm][1]), ("pooled", chosen[arm][0]+chosen[arm][1])): expect(f"{task} {arm} {key}", sum(v), g[key]["correct"], 0)
    own[task] = {x+y: contrast(f"{task} {x}-{y} own rates", chosen[x], chosen[y], p[f"{x}_minus_{y}"]) for x, y in ("PR", "LR", "PL")}
L, R = (bits(OLD/f"a11_9_t1_long_{x}_s17") for x in "lr"); f = t8("math", "R", "long_low_s17"); new = bits(f); q = published["long"]
up = contrast("long R gain", [new], [R], q["gain"]); gap = contrast("long R - old L", [new], [L], q["R_minus_original_L"])
both = lambda f: None if any(f(t) is None for t in TASKS) else all(f(t) for t in TASKS)
at_least = lambda c, x: 100*c[1] >= x*c[2]; within = lambda c, x: abs(100*c[1]) < x*c[2]
mine = {"T8-a": min(loss.values()) >= .1, "T8-b": at_least(gain["math"], 4), "T8-c": at_least(gain["gsm8k"], 3), "T8-d": both(lambda t: within(near[t], 2)),
        "T8-e": both(lambda t: None if own[t]["PR"] is None else 100*own[t]["PR"][1] < 3*own[t]["PR"][2]), "T8-f": both(lambda t: None if own[t]["LR"] is None else within(own[t]["LR"], 2)),
        "T8-g": at_least(up, 4), "T8-h": within(gap, 2)}
for k, v in mine.items(): expect(k, v, published["decisions"][k])
s = published["scope"]; bce = [mine["T8-"+k] for k in "bce"]
expect("4B in the short claim", None if None in bce else all(bce), s["include_4b_lora_in_short_scope"]); expect("alignment by summed rate only for full fine-tuning", False in bce[:2], s["summed_rate_alignment_full_finetuning_only"])
expect("exceptions", [t for t in TASKS if own[t]["PR"] and 100*own[t]["PR"][1] >= 3*own[t]["PR"][2]], s["exception_tasks"]); expect("short solutions only", mine["T8-g"] is False, s["restrict_to_short"])
print(json.dumps(out, indent=1)); print(len(out), "values,", len(wrong), "differ:", wrong)
