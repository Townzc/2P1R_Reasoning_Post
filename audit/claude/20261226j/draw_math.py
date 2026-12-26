"""One training draw of C1 on MATH, finished or not.   python -B draw_math.py CHECKOUT OUTPUT.json MODEL DRAW

The recount is that of 20261226f/first_draw_math.py.  Lists every published checkpoint, the same-rate differences that can
already be formed and, once all three registered rates are in, the frozen predictions of Addendum 14 for this draw.
"""
import importlib.util, json, sys, zipfile
from multiprocessing import Pool
from pathlib import Path
import numpy as np

spec = importlib.util.spec_from_file_location("first", Path(__file__).resolve().parents[1]/"20261226f/first_draw_math.py")
first = sys.modules["first"] = importlib.util.module_from_spec(spec); spec.loader.exec_module(first)
MODEL, DRAW, C1 = sys.argv[3], int(sys.argv[4]), first.C1


def measure(name):
    """Summed learning rate and per-token training loss of one checkpoint, from the published trainer state and Note 1 row."""
    out = {}
    for f in (C1/"note1/rows").glob(f"a11_c1_det_{MODEL}_math_{DRAW}_*.json"):
        for r in first.load(f)["rows"]:
            m = r["m1"]["train"]; out[r["arm"], r["lr"], r["epoch"]] = m["loss_sum"]/m["target_tokens"]
    return out


if __name__ == "__main__":
    files = sorted((C1/"rows").glob(f"a11_c1_det_{MODEL}_math_{DRAW}_*/*/row.json"))
    with Pool(2) as p: got = p.map(first.describe, files, chunksize=1)
    table, right = {k: v for k, v, _ in got}, {k: r for k, _, r in got}
    ids = sorted(next(iter(right.values()))); v = lambda k: np.array([right[k][i] for i in ids], float)
    loss, G = measure(None), {}
    for f in files:
        run = f.parent.parent.name; r = first.load(f)
        with zipfile.ZipFile(C1/"evidence"/(run+".zip")) as z:
            log = [(h["step"], h["learning_rate"]) for h in json.loads(z.read("training/checkpoint/trainer_state.json"))["log_history"] if "learning_rate" in h]
        G[r["arm"], r["lr"], r["epoch"]] = sum(lr for s, lr in log if s <= r["epoch"]*(64 if r["arm"] in "LR" else 512))
    for k in table: table[k].update(G=G[k], train_loss=None if k not in loss else round(loss[k], 4))
    E, rates = first.FINAL, sorted({k[1] for k in table})
    pairs = {f"{a}-{c} at {lr:g}": first.boot(v((a, lr, E[a]))-v((c, lr, E[c]))) for lr in rates for a, c in (("P", "R"), ("L", "R"), ("P", "L"), ("K8", "R"))
             if (a, lr, E[a]) in table and (c, lr, E[c]) in table}
    out = dict(model=MODEL, draw=DRAW, checkpoints=len(table), same_rate=pairs, table={f"{a} {lr:g} e{e}": table[a, lr, e] for a, lr, e in sorted(table)})
    if all((a, lr, E[a]) in table for a in E for lr in first.GRID):
        pick = {a: max(((a, lr, E[a]) for lr in rates if (a, lr, E[a]) in table), key=lambda k: (table[k]["val"], -k[1])) for a in E}
        R = [(np.log(table[k]["G"]), table[k]["test"]) for k in table if k[0] == "R" and k[1] in first.GRID]
        x, y = map(np.array, zip(*R)); u = np.unique(np.round(x, 6)); w = np.array([y[np.abs(x-g) < 1e-5].mean() for g in u])
        at = np.mean([table["R", lr, 2]["test"] for lr in first.GRID]); near = {}
        for lr in (1e-6, 3e-6):
            t = table["L", lr, 2]; near[f"{lr:g}"] = dict(test=t["test"], by_G=round(float(np.interp(np.log(t["G"]), u, w)), 2), by_steps=round(float(at), 2))
        same = {k: table[k] for k in table if k[0] in "LR"}; top = max(same, key=lambda k: same[k]["test"])
        out.update(chosen={a: list(k[1:]) for a, k in pick.items()}, chosen_contrasts={f"{a}-{c}": first.boot(v(pick[a])-v(pick[c])) for a, c in (("P", "R"), ("L", "R"), ("P", "L"), ("K8", "R"))},
                   N_a=round(table["R", 3e-7, 16]["test"]-table["L", 3e-6, 2]["test"], 2), N_b=near, N_c=pairs["P-R at 1e-06"], N_f=[-pairs["L-R at 3e-07"][0]],
                   N_g=dict(best=list(top), train_loss=same[top]["train_loss"]), N_h=[pairs["P-R at 3e-07"], pairs["K8-R at 3e-07"]])
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps({k: q for k, q in out.items() if k != "table"}, indent=1))
    for k, t in out["table"].items(): print(f"{k:14s}", t)
