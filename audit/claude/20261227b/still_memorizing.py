"""Which training signal tells that 16 passes were too many for a rate?   python -B still_memorizing.py CHECKOUT OUTPUT.json

C1, every published R checkpoint at 4, 8 and 16 passes (R = 512 problems repeated; one draw at a time).  Losses are the published
teacher-forced losses on the 512 training solutions and on 500 held-out solutions.  "Harmed" = at least 2 points below L of the same
draw, L at the rate that validation chose.  Used only to set the stopping rule of Addendum 16; the test sets are the ones of the paper.
"""
import json, sys
from pathlib import Path
import numpy as np

C1 = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1"; loss, pts = {}, []
for f in (C1/"note1/rows").glob("a11_c1_det_*.json"):
    for r in json.loads(f.read_bytes())["rows"]: loss[r["task"], r["model"], r["draw"], r["arm"], r["lr"], r["epoch"]] = [r["m1"][s]["loss_sum"]/r["m1"][s]["target_tokens"] for s in ("train", "held")]
for f in sorted((C1/"rows").glob("a11_c1_det_*/*/row.json")):
    r = json.loads(f.read_bytes()); k = (r["task"], r["model"], r["draw"], r["arm"], r["lr"], r["epoch"])
    if r["arm"] in "LR" and k in loss: pts.append((*k, *loss[k], 100*float(np.mean(list(r["greedy"].values()))), r["val_correct"]))
out = []
for b in sorted({x[:3] for x in pts}):
    q = [x for x in pts if x[:3] == b]; low = min(x[7] for x in q); L = max((x for x in q if x[3] == "L"), key=lambda x: (x[9], -x[4]))
    for x in q:
        if x[3] == "R" and x[5] >= 4:
            two = next(y for y in q if y[3] == "R" and y[4] == x[4] and y[5] == 2)
            out.append(dict(block="/".join(map(str, b)), rate=x[4], passes=x[5], train_loss=x[6], share_of_pass_2=x[6]/two[6], held_out_rise=x[7]-low, minus_L=x[8]-L[8]))
harmed = np.array([r["minus_L"] <= -2 for r in out]); rank = lambda a: np.argsort(np.argsort(a)); d = rank([r["minus_L"] for r in out]); res = dict(checkpoints=len(out), harmed=int(harmed.sum()), signals={})
for k, sign in (("train_loss", 1), ("share_of_pass_2", 1), ("held_out_rise", -1)):
    v = np.array([r[k] for r in out]); cut = max(((np.mean((sign*v < sign*c) == harmed), c) for c in np.unique(v)))
    res["signals"][k] = dict(rank_correlation_with_R_minus_L=round(float(np.corrcoef(rank(v), d)[0, 1]), 2), best_cut=round(float(cut[1]), 3), right_at_best_cut=round(float(cut[0]), 2))
s, t = (np.array([r[k] for r in out]) for k in ("share_of_pass_2", "train_loss"))
res["rule: under half of pass 2"] = dict(right=round(float(np.mean((s < .5) == harmed)), 2)); res["old rule: under 0.1"] = dict(right=round(float(np.mean((t < .1) == harmed)), 2))
res["harmed above 0.1, after 16 passes"] = [r for r in out if r["passes"] == 16 and r["train_loss"] >= .1 and r["minus_L"] <= -2]
res["after 16 passes"] = [{k: (round(v, 3) if isinstance(v, float) and k != "rate" else v) for k, v in r.items()} for r in out if r["passes"] == 16]
Path(sys.argv[2]).write_text(json.dumps(res, indent=1)+"\n"); print(json.dumps({k: v for k, v in res.items() if k != "after 16 passes"}, indent=1))
