"""Scores the MATH predictions of both students from my two block reviews and compares them with the published files.

    python -B score_math.py CHECKOUT QWEN_BLOCK.json OUTPUT.json          (the Llama block is ../20261226l/REVIEW_C1_LLAMA_MATH.json)
C1-a to C1-o (the GSM8K ones were counted in ../20261226a), N-a to N-h, and E-f, E-g of ../20261228d: how far the summed rate carries.
"""
import json, sys, zipfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent.parent; ROOT = Path(sys.argv[1])/"reports/p012_20261111"; Q, L = json.loads(Path(sys.argv[2]).read_bytes()), json.loads((HERE/"20261226l/REVIEW_C1_LLAMA_MATH.json").read_bytes())
sys.path.insert(0, str(HERE/"20261228d")); import clock_exponent as clock
B = ROOT/"amendment11_addendum9_results_v1/evidence"; groups = [("Llama", d, L["addendum_14_by_draw"][str(d)]) for d in (20261204, 20261205)]+[("Qwen", d, Q["addendum_14_by_draw"][str(d)]) for d in (20261203, 20261204, 20261205)]
err = [(abs(t-g), abs(t-s)) for *_, x in groups for t, g, s in x["b"]]; own = lambda x, k: x["own_rate"][k]; at = lambda x, k: x["same_rate"][k]; by = lambda f: {f"{s} {d}": round(f(x), 2) for s, d, x in groups}
N = {"N-a": sum(abs(x["a"]) < 2 for *_, x in groups) >= 4, "N-b": float(np.mean([a for a, _ in err])) < 1.5 and np.mean([a for a, _ in err]) < np.mean([b for _, b in err]), "N-c": all(x["c"] >= 5 for *_, x in groups),
     "N-d": all(own(x, "P_minus_R")["pooled"][0] < 3 for x in (L, Q)), "N-e": all(own(x, "L_minus_R")["kind"] == "equivalent" for x in (L, Q)), "N-f": all(x["f"] >= 5 for s, _, x in groups if s == "Llama"),
     "N-g": all(x["g"]["train_loss"] >= .1 for *_, x in groups), "N-h": all(at(x, f"{a}-R at 3e-07")["kind"] == "equivalent" for x in (L, Q) for a in ("P", "K8"))}


def read(d, lr, step=""):
    with zipfile.ZipFile(B/f"a11_c1_det_qwen_instruct_math_{d}_r_lr{lr}_s17_v1{step}.zip") as z: return json.loads(z.read("row.json")), [x for x in json.loads(z.read("training/checkpoint/trainer_state.json"))["log_history"] if "loss" in x]


def project(d, a=.9):                                                                                       # the recipe of ../20261228d/project_low_rate.py
    h = read(d, "1em06")[1]; lr, loss = (np.array([x[k] for x in h]) for k in ("learning_rate", "loss")); x, u = clock.curve((lr, loss), a, 32); c, own = np.cumsum((lr*.3)**a), np.cumsum(lr**a)
    e = np.exp(np.interp([(c[i*32]+c[i*32+31])/2 for i in range(32)], x, np.log(np.maximum(u, 1e-5)))).reshape(16, 2).mean(1); acc = [100*np.mean(list(read(d, "1em06", s)[0]["greedy"].values())) for s in ("_step128", "_step256", "_step512", "")]
    return round(float(e[15]/e[1]), 3), round(float(np.interp(np.log(c[-1]), np.log([own[64*p-1] for p in (2, 4, 8, 16)]), acc)), 2)


E = {}
for d in (20261203, 20261204, 20261205):
    r, h = read(d, "3em07"); run = {lr: tuple(np.array([x[k] for x in read(d, lr)[1]]) for k in ("learning_rate", "loss")) for lr in ("3em07", "1em06", "3em06")}; t = run["3em07"][1].reshape(16, 64).mean(1); s, p = project(d)
    E[d] = dict(loss_left=round(float(t[15]/t[1]), 3), loss_left_projected=s, test=round(100*float(np.mean(list(r["greedy"].values()))), 2), test_projected=p, exponent_3e7_1e6=clock.fit(run["1em06"], run["3em07"])[0], exponent_1e6_3e6=clock.fit(run["3em06"], run["1em06"])[0])
new = [E[d] for d in (20261204, 20261205)]; E_pred = {"E-f": all(.85 <= x["exponent_3e7_1e6"] <= .95 for x in new), "E-g": all(abs(x["test"]-x["test_projected"]) < 1.5 for x in new)}
spread = {f"{s} {a}": round(v, 2) for s, x in (("Llama", L), ("Qwen", Q)) for a, v in x["spread"].items()}; C = {"C1-f": False, "C1-g": True, "C1-h": True, **{k: Q["predictions"][k] for k in ("C1-i", "C1-j", "C1-k", "C1-l")}, "C1-n": max(spread.values()) < 2}
for k in ("C1-f", "C1-g", "C1-h"): assert L["predictions"][k] == C[k]
gsm = {"C1-a": True, "C1-b": True, "C1-c": True, "C1-d": False, "C1-e": False, "C1-m": True, "C1-o": True}; pub = json.loads((ROOT/"amendment11_addendum9_results_v1/analysis/combined/ANALYSIS.json").read_bytes()); got = json.loads((ROOT/"amendment11_addendum14_results_v1/analysis/MATH_N.json").read_bytes())
out = dict(N={k: bool(v) for k, v in N.items()}, N_details=dict(a=by(lambda x: x["a"]), b=dict(mean_error_by_summed_rate=round(float(np.mean([a for a, _ in err])), 2), mean_error_by_steps=round(float(np.mean([b for _, b in err])), 2), points=len(err)), c=by(lambda x: x["c"]), f=by(lambda x: x["f"]), g=by(lambda x: x["g"]["train_loss"])),
           E=E_pred, E_details=E, C1=dict(sorted((C | gsm).items())), spread=spread, same_as_published=dict(N=got["decisions"] == {k: bool(v) for k, v in N.items()}, C1=pub["predictions"] == C | gsm))
Path(sys.argv[3]).write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
