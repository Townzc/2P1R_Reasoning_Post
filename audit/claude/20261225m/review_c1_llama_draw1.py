"""C1, Llama-3.2-1B-Instruct on GSM8K, first draw: validation choice and the rule on one more learning rate.

    python -B review_c1_llama_draw1.py CHECKOUT OUTPUT.json
Validation counts are taken again from the per-question labels in the evidence archives. Test contrasts are for this
draw alone and are descriptive; the frozen judgement needs all three draws.
"""
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

C1 = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1"
DRAW, FINAL = 20261203, dict(L=2, P=2, K8=2, R=16)
rows, counted, problems = {}, {}, []
for f in sorted((C1/"rows").glob(f"a11_c1_det_llama_instruct_gsm8k_{DRAW}_*/*/row.json")):
    r = json.loads(f.read_bytes())
    key = r["arm"], r["lr"], r["epoch"]
    rows[key] = r
    run = next(p.name for p in f.parents if p.name.startswith("a11_c1_det"))
    name = run if r["epoch"] == FINAL[r["arm"]] or run.endswith(f"_step{64*r['epoch']}") else f"{run}_step{64*r['epoch']}"
    with zipfile.ZipFile(C1/"evidence"/(name+".zip")) as z:
        labels = [json.loads(x) for x in z.read("validation/scores/labels.jsonl").splitlines()]
        counted[key] = sum(bool(x["correct"]) for x in labels)
        if len(labels) != 500 or counted[key] != r["val_correct"]:
            problems.append([name, len(labels), counted[key], r["val_correct"]])
val = {k: r["val_correct"] for k, r in rows.items()}
choice, same = {}, True
for a, e in FINAL.items():
    v = {k[1]: n for k, n in val.items() if k[0] == a and k[2] == e}
    best = min(v, key=lambda lr: (-v[lr], lr))
    extra = {min(v): 3e-7, max(v): 3e-5}.get(best)
    pub = json.loads((C1/f"decisions/gsm8k_llama_instruct_{a}.json").read_bytes())
    same &= {float(k): n for k, n in pub["validation_correct"].items()} == v and pub["extra_lr"] == extra
    choice[a] = dict(correct_of_500={str(k): n for k, n in sorted(v.items())}, chosen=best, one_more_rate=extra)
ids = sorted(next(iter(rows.values()))["greedy"])
pick = {a: (a, c["chosen"], FINAL[a]) for a, c in choice.items()}
pick["R*"] = min((k for k in val if k[0] == "R"), key=lambda k: (-val[k], k[2], k[1]))
g = {a: np.array([rows[k]["greedy"][i] for i in ids], float) for a, k in pick.items()}


def boot(x, seed=20261217, reps=10000):
    rng = np.random.Generator(np.random.PCG64(seed))
    out = np.concatenate([x[rng.integers(0, len(x), size=(min(128, reps-i), len(x)))].mean(1) for i in range(0, reps, 128)])*100
    return [round(float(v), 2) for v in (x.mean()*100, *np.quantile(out, [.025, .975]))]


out = dict(checkpoints=len(rows), validation_recounted=len(counted), problems=problems, same_as_published_decisions=bool(same), choice=choice,
           test_accuracy_this_draw={a: [str(pick[a][1]), pick[a][2], round(100*float(x.mean()), 2)] for a, x in g.items()},
           contrasts_this_draw_only={f"{a}-{b}": boot(g[a]-g[b]) for a, b in (("P", "R"), ("P", "L"), ("L", "R"), ("K8", "R"), ("P", "K8"), ("P", "R*"))},
           passed=bool(len(rows) == 21 and len(counted) == 21 and not problems and same))
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out)[:3000])
