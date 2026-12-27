"""Second implementation of the B rate choices, contrasts and decisions of packet 14.

  python -B check_a14_analysis.py ROWS.json      (from a checkout; ROWS holds the 30 new rows, from the rehearsal or from the real run)
"""
import json, os, sys
from pathlib import Path
import numpy as np

sys.path[:0] = [os.getcwd()]
from operations.p012 import a11_addendum14_analysis as an

C1 = Path("reports/p012_20261111/amendment11_addendum9_results_v1/rows"); DRAWS = (20261203, 20261204, 20261205); LI, QI = "llama_instruct", "qwen_instruct"
new = json.loads(Path(sys.argv[1]).read_text()); got = an.gsm(new); wrong, n = [], 0; mine = {}


def same(name, a, b, tol=1e-9):
    global n; n += 1
    if (abs(a-b) > tol if isinstance(a, float) or isinstance(b, float) else a != b): wrong.append((name, a, b))


def boot(x):
    rng = np.random.Generator(np.random.PCG64(20261217)); out = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(10000)]
    return (100*float(x.mean()), *(100*float(q) for q in np.quantile(out, [.025, .975])))


def verdict(each):
    m, lo, hi = boot(sum(each)/3); s = {np.sign(x.sum()) for x in each}
    return m, lo, hi, "clear" if s in ({1.}, {-1.}) and abs(m) >= 3 and (lo > 0 or hi < 0) else "equivalent" if lo > -3 and hi < 3 else "indeterminate"


for model in (QI, LI):
    rows = {(r["draw"], r["arm"], r["lr"], r["epoch"]): r for f in C1.glob(f"a11_c1_det_{model}_gsm8k_*/*/row.json") for r in [json.loads(f.read_text())]}
    rows |= {(r["draw"], r["arm"], r["lr"], r["epoch"]): r for r in new if r["model"] == model}; ids = sorted(next(iter(rows.values()))["greedy"]); pick = {}
    for d in DRAWS:
        for arm, e in (("L", 2), ("P", 2), ("K8", 2), ("R", 16)): pick[d, arm] = min((k for k in rows if k[0] == d and k[1] == arm and k[3] == e), key=lambda k: (-rows[k]["val_correct"], k[2]))
        pick[d, "R*"] = min((k for k in rows if k[:2] == (d, "R")), key=lambda k: (-rows[k]["val_correct"], k[3], k[2])); pick[d, "R@2"] = (*pick[d, "R"][:3], 2)
    block = got["blocks"][model]
    for (d, arm), k in pick.items(): same(f"{model} {d} {arm}", (k[2], k[3]), (block["selection"][arm][d]["lr"], block["selection"][arm][d]["epoch"]))
    v = lambda k, m="greedy": np.array([rows[k][m][i] for i in ids], float)/(8 if m == "sampled" else 1); mine[model] = {}
    for metric in ("greedy", "sampled"):
        for pair, c in block[metric]["contrasts"].items():
            hi, lo = pair.split("_minus_")
            if not isinstance(c, dict) or c.get("pooled") is None: continue
            r = verdict([v(pick[d, hi], metric)-v(pick[d, lo], metric) for d in DRAWS]); mine[model][metric, pair] = r; p = c["pooled"]
            for a, b in zip(r, (p["delta_pp"], p["lower95_pp"], p["upper95_pp"], p["classification"])): same(f"{model} {metric} {pair}", a, b)
    k8 = verdict([v((d, "K8", 3e-7, 2))-v((d, "R", 3e-7, 16)) for d in DRAWS]); p = block["fixed_3e_minus7"]["K8_minus_R"]["pooled"]; mine[model]["k8"] = k8
    for a, b in zip(k8, (p["delta_pp"], p["lower95_pp"], p["upper95_pp"], p["classification"])): same(f"{model} K8-R at 3e-7", a, b)
    mine[model]["R picks"] = [pick[d, "R"][2] for d in DRAWS]; mine[model]["gaps"] = [100*float((v((d, "R", 3e-7, 16))-v((d, "L", 3e-6, 2))).mean()) for d in DRAWS]
g = [mine[QI], mine[LI]]; P, L = ("greedy", "P_minus_R"), ("greedy", "L_minus_R")
flags = {"B-a": sum(x == 3e-7 for m in g for x in m["R picks"]) >= 4, "B-b": sum(abs(x) < 2.5 for m in g for x in m["gaps"]) >= 5, "B-c": all(m[P][3] == "clear" and m[P][0] > 0 for m in g),
         "B-d": all(m[L][3] != "clear" for m in g), "B-e": abs(mine[QI]["greedy", "L_minus_R*"][0]) <= 1.5, "B-f": all(m["k8"][3] == "equivalent" for m in g)}
for k, x in flags.items(): same(k, x, got["decisions"][k])
print(n, "values compared,", len(wrong), "differ", wrong[:5]); print(flags); print({m: {("/".join(k) if isinstance(k, tuple) else k): (np.round(x[:3], 2).tolist(), x[3]) if isinstance(x, tuple) else x for k, x in v.items()} for m, v in mine.items()})
