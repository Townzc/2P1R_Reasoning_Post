"""Runs on the same 512 problems, ordered by the sum of their learning rates.  Descriptive.

    python -B same_problem_clock.py CHECKOUT OUTPUT.json
G is the sum of the learning rates logged in trainer_state up to the checkpoint.  Losses are the published per-token
teacher-forced losses on the 512 training solutions and on 500 held-out solutions.  L = 2 passes, R = 16 passes.
"""
import json, sys, zipfile
from pathlib import Path
import numpy as np

C1 = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1"
load = lambda p: json.loads(Path(p).read_bytes())
loss, sched, pts = {}, {}, []
for f in (C1/"note1/rows").glob("a11_c1_det_*.json"):
    for r in load(f)["rows"]:
        loss[r["task"], r["model"], r["draw"], r["arm"], r["lr"], r["epoch"]] = [r["m1"][s]["loss_sum"]/r["m1"][s]["target_tokens"] for s in ("train", "held")]
for f in sorted((C1/"rows").glob("a11_c1_det_*/*/row.json")):
    r, run = load(f), f.parent.parent.name
    if run not in sched:
        with zipfile.ZipFile(C1/"evidence"/(run+".zip")) as z:
            sched[run] = [(h["step"], h["learning_rate"]) for h in json.loads(z.read("training/checkpoint/trainer_state.json"))["log_history"] if "learning_rate" in h]
    step, k = r["epoch"]*(64 if r["arm"] in "LR" else 512), (r["task"], r["model"], r["draw"], r["arm"], r["lr"], r["epoch"])
    if k not in loss: continue
    pts.append(dict(task=k[0], model=k[1], draw=k[2], arm=k[3], lr=k[4], passes=k[5], steps=step, G=sum(lr for s, lr in sched[run] if s <= step),
                    train_loss=loss[k][0], held_loss=loss[k][1], val=r["val_correct"], test=100*float(np.mean(list(r["greedy"].values())))))
blocks, errors, best = sorted({(p["task"], p["model"], p["draw"]) for p in pts}), [], {}
grid = dict(gsm8k=(1e-6, 3e-6, 1e-5), math=(3e-7, 1e-6, 3e-6))
for b in blocks:
    q = [p for p in pts if (p["task"], p["model"], p["draw"]) == b]
    R = [p for p in q if p["arm"] == "R" and p["lr"] in grid[b[0]]]
    if len(R) != 12: continue
    x = np.log([p["G"] for p in R]); y = np.array([p["test"] for p in R]); u = np.unique(np.round(x, 6)); v = np.array([y[np.abs(x-g) < 1e-5].mean() for g in u])
    for p in q:
        if p["arm"] == "L" and p["lr"] in grid[b[0]] and np.log(p["G"]) >= u[0]:
            errors.append(dict(block=b, lr=p["lr"], test=p["test"], by_G=float(np.interp(np.log(p["G"]), u, v)), by_steps=float(np.mean([r["test"] for r in R if r["steps"] == 128])),
                               by_rate=next(r["test"] for r in R if r["lr"] == p["lr"] and r["passes"] == 16)))
    same = [p for p in q if p["arm"] in "LR"]; top = max(same, key=lambda p: p["test"])
    best["/".join(map(str, b))] = dict(arm=top["arm"], lr=top["lr"], passes=top["passes"], G=top["G"], train_loss=round(top["train_loss"], 3), test=round(top["test"], 2),
                                       best_with_loss_under_0_1=round(max(p["test"] for p in same if p["train_loss"] < .1), 2))
summary = {}
for name, keep in (("rates up to 3e-6", lambda e: e["lr"] <= 3.1e-6), ("rates up to 1e-5", lambda e: True)):
    s = [e for e in errors if keep(e)]
    summary[name] = dict(points=len(s), **{c: round(float(np.mean([abs(e["test"]-e[c]) for e in s])), 2) for c in ("by_G", "by_steps", "by_rate")})
Path(sys.argv[2]).write_text(json.dumps(dict(prediction_error=summary, best_checkpoint_same_problems=best, errors=errors, checkpoints=pts), indent=1)+"\n")
print(json.dumps(summary, indent=1)); [print(k, v) for k, v in best.items()]
