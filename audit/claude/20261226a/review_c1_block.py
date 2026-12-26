"""Independent recount of one C1 block from the published per-question rows.  The published analysis code is not imported.

    python -B review_c1_block.py CHECKOUT OUTPUT.json TASK MODEL
Checks the grid (with the registered extension), counts the validation labels again from the evidence archives,
picks rates and epochs on validation, and compares every pooled contrast with the published report.
"""
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

ROOT, OUT, TASK, MODEL = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
C1 = ROOT/"reports/p012_20261111/amendment11_addendum9_results_v1"
load = lambda p: json.loads(Path(p).read_bytes())
DRAWS, FINAL = (20261203, 20261204, 20261205), dict(L=2, P=2, K8=2, R=16)
GRID = dict(gsm8k=(1e-6, 3e-6, 1e-5), math=(3e-7, 1e-6, 3e-6))[TASK]
EXTRA = dict(gsm8k=(3e-7, 3e-5), math=(1e-7, 1e-5))[TASK]
rows, recounted, wrong = {}, 0, []
for f in sorted((C1/"rows").glob(f"a11_c1_det_{MODEL}_{TASK}_*/*/row.json")):
    r = load(f)
    rows[r["draw"], r["arm"], r["lr"], r["epoch"]] = r
    run = f.parent.parent.name
    name = run if r["epoch"] == FINAL[r["arm"]] else f"{run}_step{64*r['epoch']}"
    with zipfile.ZipFile(C1/"evidence"/(name+".zip")) as z:
        labels = [bool(json.loads(x)["correct"]) for x in z.read("validation/scores/labels.jsonl").splitlines()]
    recounted += 1
    if len(labels) != 500 or sum(labels) != r["val_correct"]:
        wrong.append(name)
val = {k: r["val_correct"] for k, r in rows.items()}
ids = sorted(next(iter(rows.values()))["greedy"])
assert all(sorted(r["greedy"]) == ids for r in rows.values())
extra = {}
for a, e in FINAL.items():                                                     # the first draw decides on one more rate
    v = {lr: val[DRAWS[0], a, lr, e] for lr in GRID}
    best = min(v, key=lambda lr: (-v[lr], lr))
    extra[a] = {min(GRID): EXTRA[0], max(GRID): EXTRA[1]}.get(best)
rates = {a: [*GRID, *([extra[a]] if extra[a] else [])] for a in FINAL}
want = {(d, a, lr, e) for d in DRAWS for a in FINAL for lr in rates[a] for e in ((2, 4, 8, 16) if a == "R" else (2,))}
grid_ok = want == set(rows)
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


block = load(C1/f"analysis/{TASK}_{MODEL}/ANALYSIS.json")["blocks"][TASK][MODEL]
pub = block["primary"]
common = {}
for a, e in FINAL.items():                                                     # sensitivity: one rate per allocation for all three draws
    mean = {lr: sum(val[d, a, lr, e] for d in DRAWS) for lr in rates[a]}
    lr = min(mean, key=lambda x: (-mean[x], x))
    common.update({(d, a): (d, a, lr, e) for d in DRAWS})


def compare(published, choice):
    table, worst, labels_ok, n = {}, 0., True, 0
    for metric in ("greedy", "sampled"):
        table[metric] = {}
        for pair, got in published[metric]["contrasts"].items():
            hi, lo = pair.split("_minus_")
            if "pooled" not in got or not all(metric in rows[choice[d, x]] for d in DRAWS for x in (hi, lo)):
                continue
            each = [get(choice[d, hi], metric)-get(choice[d, lo], metric) for d in DRAWS]
            m, a, b = boot(sum(each)/3)
            signs = {np.sign(x.mean()) for x in each}
            kind = "clear" if signs in ({1.}, {-1.}) and abs(m) >= 3 and (a > 0 or b < 0) else "equivalent" if -3 < a and b < 3 else "indeterminate"
            p = got["pooled"]
            worst = max(worst, abs(m-p["delta_pp"]), abs(a-p["lower95_pp"]), abs(b-p["upper95_pp"]))
            labels_ok &= kind == p["classification"]
            n += 1
            table[metric][pair] = [round(m, 2), round(a, 2), round(b, 2), kind, [round(float(x.mean()*100), 2) for x in each]]
    return table, worst, labels_ok, n


table, worst, labels_ok, compared = compare(pub, pick)
shared, worst2, ok2, n2 = compare(block["shared_rate"], common)
worst, labels_ok, compared = max(worst, worst2), labels_ok and ok2, compared+n2
same_pick = all(pub["selection"][a][str(d)]["lr"] == pick[d, a][2] and pub["selection"][a][str(d)]["epoch"] == pick[d, a][3] for d, a in pick)
acc = {m: {a: [round(float(get(pick[d, a], m).mean()*100), 2) for d in DRAWS] for a in ("L", "P", "K8", "R", "R*") if all(m in rows[pick[d, a]] for d in DRAWS)} for m in ("greedy", "sampled")}
out = dict(task=TASK, model=MODEL, checkpoints=len(rows), grid_ok=grid_ok, extra_rate=extra, validation_recounted=recounted, validation_wrong=wrong, same_selection=same_pick,
           chosen={f"{a} {d}": [pick[d, a][2], pick[d, a][3], val[pick[d, a]]] for d, a in pick}, contrasts_compared=compared, same_classes=bool(labels_ok), largest_difference_pp=worst,
           shared_rate={a: common[DRAWS[0], a][2] for a in FINAL}, shared_rate_contrasts=shared,
           accuracy=acc, mean_accuracy={m: {a: round(sum(v)/3, 2) for a, v in t.items()} for m, t in acc.items()}, contrasts=table,
           passed=bool(grid_ok and same_pick and labels_ok and worst < 1e-9 and not wrong))
OUT.write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps({k: v for k, v in out.items() if k not in ("contrasts", "shared_rate_contrasts")}))
for m in table:
    for k, v in table[m].items():
        print(m, k, v)
