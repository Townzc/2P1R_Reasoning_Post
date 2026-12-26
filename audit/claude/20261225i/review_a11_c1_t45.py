"""Independent recount of the C1 block (GSM8K, Qwen-1.5B-Instruct) and of the T4/T5 report.

    python -B review_a11_c1_t45.py CHECKOUT OUTPUT.json
Uses the published per-question rows only. The published analysis code is not imported.
"""
import json
from pathlib import Path
import re
import sys
import numpy as np

R = Path(sys.argv[1])/"reports/p012_20261111"
C1 = R/"amendment11_addendum9_results_v1"
load = lambda p: json.loads(Path(p).read_bytes())
DRAWS, FINAL = (20261203, 20261204, 20261205), dict(L=2, P=2, K8=2, R=16)
rows = {}
for f in (C1/"rows").glob("a11_c1_det_qwen_instruct_gsm8k_*/*/row.json"):
    r = load(f)
    rows[r["draw"], r["arm"], r["lr"], r["epoch"]] = r
val = {k: r["val_correct"] for k, r in rows.items()}
ids = sorted(next(iter(rows.values()))["greedy"])
assert len(ids) == 1319 and all(sorted(r["greedy"]) == ids for r in rows.values() if "greedy" in r)
rates = {a: sorted({k[2] for k in val if k[1] == a}) for a in FINAL}
complete = all((d, a, lr, e) in val for d in DRAWS for a in FINAL for lr in rates[a] for e in ((2, 4, 8, 16) if a == "R" else (2,)))
pick = {}
for d in DRAWS:
    for a, e in FINAL.items():
        pick[d, a] = min(((d, a, lr, e) for lr in rates[a]), key=lambda k: (-val[k], k[2]))
    pick[d, "R*"] = min(((d, "R", lr, e) for lr in rates["R"] for e in (2, 4, 8, 16)), key=lambda k: (-val[k], k[3], k[2]))
    pick[d, "R@2"] = (*pick[d, "R"][:3], 2)
get = lambda k, m: np.array([rows[k][m][i] for i in ids], float)/(8 if m == "sampled" else 1)


def boot(x, seed=20261217, reps=10000):
    rng = np.random.Generator(np.random.PCG64(seed))
    out = np.concatenate([x[rng.integers(0, len(x), size=(min(128, reps-i), len(x)))].mean(1) for i in range(0, reps, 128)])*100
    return float(x.mean()*100), *map(float, np.quantile(out, [.025, .975]))


pub = load(C1/"analysis/gsm8k_qwen_instruct/ANALYSIS.json")["blocks"]["gsm8k"]["qwen_instruct"]["primary"]
table, worst, labels_ok = {}, 0., True
for metric in ("greedy", "sampled"):
    table[metric] = {}
    for pair, got in pub[metric]["contrasts"].items():
        hi, lo = pair.split("_minus_")
        if "pooled" not in got or not all(metric in rows[pick[d, x]] for d in DRAWS for x in (hi, lo)):
            continue
        each = [get(pick[d, hi], metric)-get(pick[d, lo], metric) for d in DRAWS]
        m, a, b = boot(sum(each)/3)
        signs = {np.sign(x.mean()) for x in each}
        kind = "clear" if signs in ({1.}, {-1.}) and abs(m) >= 3 and (a > 0 or b < 0) else "equivalent" if -3 < a and b < 3 else "indeterminate"
        p = got["pooled"]
        worst = max(worst, abs(m-p["delta_pp"]), abs(a-p["lower95_pp"]), abs(b-p["upper95_pp"]))
        labels_ok &= kind == p["classification"]
        table[metric][pair] = [round(m, 2), round(a, 2), round(b, 2), kind, [round(float(x.mean()*100), 2) for x in each]]
same_pick = all(pub["selection"][a][str(d)]["lr"] == pick[d, a][2] and pub["selection"][a][str(d)]["epoch"] == pick[d, a][3] for d, a in pick)
acc = {a: [round(float(get(pick[d, a], "greedy").mean()*100), 2) for d in DRAWS] for a in ("L", "P", "K8", "R", "R*")}
acc_s = {a: [round(float(get(pick[d, a], "sampled").mean()*100), 2) for d in DRAWS] for a in ("L", "P", "K8", "R")}

# T4 and T5: the published report against the numbers of my earlier, separate recounts (20261225g, 20261225h).
t45 = load(R/"amendment11_addendum11_results_v1/analysis/T4_T5/ANALYSIS.json")
AUDIT = Path(__file__).resolve().parent.parent
mine4, mine5 = load(AUDIT/"20261225h/REVIEW_T4.json"), load(AUDIT/"20261225g/REVIEW_T1_T5.json")["contrasts"]
compared, off = 0, []


def same(name, theirs, ours):
    global compared
    compared += 1
    a = (theirs["delta_pp"], theirs["lower95_pp"], theirs["upper95_pp"])
    if any(abs(x-y) > .00501 for x, y in zip(a, (ours["points"], *ours["ci95"]))):
        off.append(name)


for task in ("gsm8k", "math"):
    block = t45["t4"][task]
    for lr, key in (("0.0001635", "lr1635em7"), ("4.905e-05", "lr4905em8")):
        for pair in ("L_minus_R", "P_minus_R", "P_minus_L"):
            same(f"T4 {task} {lr} {pair}", block["rates"][lr][pair], mine4[task][key][pair])
    chosen = {a: {"lr1635em7": 0.0001635, "lr4905em8": 4.905e-05}[mine4[task]["rate_chosen_on_validation"]["rates"][a.lower()]] for a in "LPR"}
    if chosen != block["chosen_lr"]:
        off.append(f"T4 {task} chosen rate")
    for pair in ("L_minus_R", "P_minus_R", "P_minus_L"):
        same(f"T4 {task} chosen {pair}", block["selected"][pair], mine4[task]["rate_chosen_on_validation"][pair])
for size in ("4B", "9B"):
    for pair in ("L_minus_R", "P_minus_R", "P_minus_L"):
        same(f"T5 {size} {pair}", t45["t5"]["Qwen/Qwen3.5-"+size]["29"][pair], mine5[f"T5 {size.lower()} {pair.replace('_minus_', '-')}"])
out = dict(target="2e8b8a069", c1=dict(complete=complete, checkpoints=len(rows), same_selection=same_pick, same_classes=labels_ok,
           largest_difference_pp=worst, accuracy_greedy=acc, accuracy_sampled=acc_s, contrasts=table,
           passed=bool(complete and same_pick and labels_ok and worst < 1e-9)),
           t4_t5=dict(compared=compared, different=off, predictions=t45["predictions"], passed=not off and compared == 24))
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
