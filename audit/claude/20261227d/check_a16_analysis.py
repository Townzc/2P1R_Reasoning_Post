"""Second implementation of the added-rate rule, the rate choice, contrasts and decisions of T8 with Addendum 16.

    python -B check_a16_analysis.py CHECKOUT [ANALYSIS.json]

Reads only per-question rows and training traces (T4 and T8 folders); the packet's code is not imported.  Works on the rehearsal and later on
the real results.  A planted verdict is not needed: every number is recomputed.
"""
import json, sys
from fractions import Fraction as F
from pathlib import Path
import numpy as np

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; NEW, OLD = ROOT/"amendment11_addendum15_results_v1", ROOT/"amendment11_addendum11_results_v1"
pub = json.loads(Path(sys.argv[2] if len(sys.argv) > 2 else NEW/"analysis/ANALYSIS.json").read_text())
LOW, MID, FLOOR, TASKS = 1.635e-5, 4.905e-6, 1.635e-6, ("gsm8k", "math"); TAG = {1.635e-4: "lr1635em7", 4.905e-5: "lr4905em8", 4.905e-4: "prior"}
rows = lambda p: [json.loads(x) for x in p.read_text().splitlines()]
bits = lambda folder, split="greedy": [int(r["correct"]) for r in rows(folder/(split+".jsonl"))] if (folder/"RESULT.json").is_file() or (folder/(split+".jsonl")).is_file() else None
wrong, out = [], {}


def place(task, arm, lr, seed=17):
    if seed == 29: return NEW/f"a11_15_t8_4b_{task}_{arm.lower()}_selected_s29"
    if lr == LOW: return NEW/f"a11_15_t8_4b_{task}_{arm.lower()}_low_s17"
    if lr in (MID, FLOOR): return NEW/f"a11_16_t8_4b_{task}_r_lr{'4905em9' if lr == MID else '1635em9'}_s17"
    return OLD/f"a11_11_t4_4b_{task}_{arm.lower()}_{TAG[lr]}_s17"


def expect(name, mine, theirs, tol=1e-9):
    number = isinstance(mine, (int, float)) and not isinstance(mine, bool) and isinstance(theirs, (int, float)) and not isinstance(theirs, bool)
    same = abs(mine-theirs) <= tol if number else mine == theirs
    if not same: wrong.append(name)
    out[name] = mine if same else [mine, theirs]


def contrast(name, x, y, theirs):
    if x is None or y is None or any(v is None for v in (*x, *y)): expect(name, None, theirs); return None
    d = sum(np.array(a, float)-np.array(b, float) for a, b in zip(x, y, strict=True))/len(x); n = len(d); g = np.random.Generator(np.random.PCG64(20261217))
    lo, hi = np.quantile([d[g.integers(0, n, n)].mean()*100 for _ in range(10000)], [.025, .975]); per = [sum(a)-sum(b) for a, b in zip(x, y)]
    if theirs is None: wrong.append(name+" missing"); return sum(per), n*len(per)
    for k, v in (("delta_pp", 100*d.mean()), ("lower95_pp", lo), ("upper95_pp", hi), ("net_correct", sum(per))): expect(f"{name} {k}", round(float(v), 8), round(float(theirs[k]), 8), 1e-7)
    clear = abs(sum(per))*100 >= 3*n*len(per) and (lo > 0 or hi < 0) and (all(p > 0 for p in per) or all(p < 0 for p in per)); equal = lo > -3 and hi < 3
    expect(name+" label", None if len(per) == 1 else "clear" if clear else "equivalent" if equal else "indeterminate", theirs["classification"]); return sum(per), n*len(per)


def passes(t):
    """Exact token-weighted loss of passes 2 and 16, from the printed decimals."""
    w = lambda a: sum(F(str(r["loss"]))*int(r["target_tokens"]) for r in a)/sum(int(r["target_tokens"]) for r in a)
    assert len(t) == 1024 and [r["step"] for r in t] == list(range(1, 1025)); return w(t[64:128]), w(t[960:])


S = {}
for task in TASKS:
    a, o = pub["adaptive_short"][task], pub["original_short"][task]; trace, lr = [], LOW
    while lr is not None:
        two, last = passes(rows(place(task, "R", lr)/"TRAIN.jsonl")); still = 2*last < two
        go = MID if lr == LOW and (task == "gsm8k" or still) else FLOOR if lr == MID and still else None
        trace.append(dict(rate=lr, second=two, last=last, still=still, go=go)); lr = go
    for lr in (MID, FLOOR): expect(f"{task} {lr:g} ran only if opened", lr in [x["rate"] for x in trace], place(task, "R", lr).is_dir())
    expect(task+" trace", [[x["rate"], x["still"], x["go"]] for x in trace], [[x["rate"], x["still_memorizing"], x["next_rate"]] for x in a["trace"]])
    for x, y in zip(trace, a["trace"]): expect(f"{task} {x['rate']:g} losses", [str(x["second"]), str(x["last"])], [y["pass_2_exact"], y["pass_16_exact"]]); out[f"{task} {x['rate']:g} share of pass 2"] = round(float(x["last"]/x["second"]), 4)
    added = [x["rate"] for x in trace[1:]]; pick, test, late, old_pick = {}, {}, {}, None
    for arm in "RPL":
        grid = [4.905e-4, 1.635e-4, 4.905e-5]+([] if arm == "L" else [LOW])+(added if arm == "R" else []); c = {lr: sum(bits(place(task, arm, lr), "holdout500")) for lr in grid}
        best = lambda c: min(lr for lr in c if c[lr] == max(c.values())); pick[arm] = best(c); out[f"{task} {arm} validation"] = {f"{k:g}": v for k, v in sorted(c.items())}
        if arm == "R": old_pick = best({k: v for k, v in c.items() if k not in added})
        g = pub["selected"][task][arm]; near = lambda x: min(grid, key=lambda v: abs(v-x)); expect(f"{task} {arm} rate", pick[arm], near(g["selected"]), 0); assert pick[arm] != 4.905e-4, "read the archive for this rate"
        test[arm], late[arm] = bits(place(task, arm, pick[arm])), bits(place(task, arm, None, 29)); expect(f"{task} {arm} seed 17", sum(test[arm]), g["seed17"]["correct"], 0)
        if late[arm] is None: expect(f"{task} {arm} left out", None, g["seed29"]); continue
        expect(f"{task} {arm} rate of seed 29", pick[arm], near(rows(place(task, arm, None, 29)/"TRAIN.jsonl")[0]["learning_rate"]), 0); expect(f"{task} {arm} seed 29", sum(late[arm]), g["seed29"]["correct"], 0); expect(f"{task} {arm} both", sum(test[arm])+sum(late[arm]), g["pooled"]["correct"], 0)
    r = {lr: bits(place(task, "R", lr)) for lr in (4.905e-5, LOW, *added)}; end = trace[-1]["rate"]; ref = LOW if task == "gsm8k" else 4.905e-5; v = {}
    v["own"] = {k: contrast(f"{task} {k[0]}-{k[1]} own rates", [test[k[0]], late[k[0]]], [test[k[1]], late[k[1]]], a[f"{k[0]}_minus_{k[1]}"]) for k in ("PR", "LR", "PL")}
    v["gain"] = contrast(task+" gain of the lowest R", [r[end]], [r[ref]], a["gain"]) if added else None
    if not added: expect(task+" gain of the lowest R", None, a["gain"])
    v["near"] = contrast(task+" lowest R - L", [r[end]], [test["L"]], a["lowest_R_minus_L"]); first = trace[min(1, len(trace)-1)]; v["still"] = first["still"]; v["new"] = pick["R"] in added if added else pick["R"] == LOW
    low_p = bits(place(task, "P", LOW)); v["gain15"] = contrast(task+" R 1.635e-5 - 4.905e-5", [r[LOW]], [r[4.905e-5]], o["gain"]); v["near15"] = contrast(task+" P-R at 1.635e-5", [low_p], [r[LOW]], o["low_P_minus_R"]); v["loss15"] = trace[0]["last"]
    before = bits(place(task, "R", old_pick)); expect(task+" original R rate", old_pick, min((4.905e-4, 1.635e-4, 4.905e-5, LOW), key=lambda q: abs(q-o["original_selection"]["selected"])), 0)
    contrast(task+" seed 17 P - original R", [test["P"]], [before], o["seed17_P_minus_R"]); contrast(task+" seed 17 L - original R", [test["L"]], [before], o["seed17_L_minus_R"]); v["moved"] = pick["R"] in added
    expect(task+" original rate replaced", v["moved"], o["original_rate_replaced"]); expect(task+" original two-seed contrast", None if v["moved"] else a["P_minus_R"], o["P_minus_R"]); S[task] = v

both = lambda f: None if any(f(S[t]) is None for t in TASKS) else all(f(S[t]) for t in TASKS)
up = lambda c, x: None if c is None else 100*c[0] >= x*c[1]; small = lambda c: None if c is None else abs(100*c[0]) < 2*c[1]; under = lambda c: None if c is None else 100*c[0] < 3*c[1]
mine = {"X-a": both(lambda s: not s["still"]), "X-b": up(S["gsm8k"]["gain"], 4), "X-c": up(S["math"]["gain"], 4), "X-d": both(lambda s: small(s["near"])), "X-e": both(lambda s: s["new"]),
        "X-f": both(lambda s: under(s["own"]["PR"])), "X-g": both(lambda s: small(s["own"]["LR"])),
        "T8-a": both(lambda s: s["loss15"] >= F(1, 10)), "T8-b": up(S["math"]["gain15"], 4), "T8-c": up(S["gsm8k"]["gain15"], 3), "T8-d": both(lambda s: small(s["near15"])),
        "T8-e": both(lambda s: None if s["moved"] else under(s["own"]["PR"])), "T8-f": both(lambda s: None if s["moved"] else small(s["own"]["LR"])), "T8-g": None, "T8-h": None}
for k, v in mine.items(): expect(k, v, pub["decisions"][k])
expect("4B in the main claim", mine["X-f"], pub["scope"]["include_4b_in_main_short_claim"]); expect("exceptions", [t for t in TASKS if under(S[t]["own"]["PR"]) is False], pub["scope"]["exception_tasks"])
print(json.dumps(out, indent=1)); print(len(out), "values,", len(wrong), "differ:", wrong)
