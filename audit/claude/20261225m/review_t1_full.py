"""Recount of all twelve T1 cells and of the published T1 report.

    python -B review_t1_full.py CHECKOUT OUTPUT.json
Reuses the cell checks of audit/claude/20261225g/review_a11_t1_t5.py (hashes, steps, rates, shuffles, counts, cost).
"""
import importlib.util
import io
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

ROOT, HERE = Path(sys.argv[1]), Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("earlier", HERE.parent/"20261225g/review_a11_t1_t5.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
P012 = ROOT/"reports/p012_20261111"
old.R = P012/"amendment11_addendum11_results_v1"
SEEDS, KINDS = (17, 29), ("long", "concise")
name = lambda k, a, s: f"a11_9_t1_{k}_{a}_s{s}"
C = {(k, a, s): old.cell(name(k, a, s)) for k in KINDS for a in "lpr" for s in SEEDS}
frozen = json.loads((P012/"amendment11_addendum9_t0_v1/REPORT.json").read_bytes())["files_sha256"]
data_ok = all(C[k, "p", s]["request"]["dataset_sha256"] == frozen[k] for k in KINDS for s in SEEDS)
same_order = all(C["long", a, s]["order"] == C["concise", a, s]["order"] for a in "lpr" for s in SEEDS)
bits = {k: c["greedy"]["correct"] for k, c in C.items()}


def boot(each):
    m = np.mean(each, 0)
    rng = np.random.default_rng(20261217)
    draws = np.concatenate([m[rng.integers(0, len(m), (100, len(m)))].mean(1) for _ in range(100)])*100
    lo, hi = np.quantile(draws, [.025, .975])
    est, parts = 100*m.mean(), [100*x.mean() for x in each]
    same = all(x > 0 for x in parts) or all(x < 0 for x in parts)
    kind = "clear" if same and abs(est) >= 3 and lo*hi > 0 else "equivalent" if -3 < lo and hi < 3 else "indeterminate"
    return dict(points=float(est), ci95=[float(lo), float(hi)], by_seed=[float(x) for x in parts], result=kind)


table = {k: {f"{a.upper()}_minus_{b.upper()}": boot([bits[k, a, s]-bits[k, b, s] for s in SEEDS]) for a, b in ("lr", "pl", "pr")} for k in KINDS}
gap = boot([(bits["concise", "l", s]-bits["concise", "r", s])-(bits["long", "l", s]-bits["long", "r", s]) for s in SEEDS])
kinds = {a.upper(): boot([bits["long", a, s]-bits["concise", a, s] for s in SEEDS]) for a in "lpr"}
with zipfile.ZipFile(P012/"tinker_lora_pre_math_v1/4b_evidence.zip") as z:
    base = {int(r["id"].split("/")[-1]): int(r["correct"]) for r in map(json.loads, io.BytesIO(z.read("baseline0/scores/labels.jsonl")))}
where = np.array(sorted(base))
untuned = np.array([base[i] for i in where], float)
versus = {k: {a.upper(): boot([bits[k, a, s][where]-untuned for s in SEEDS]) for a in "lpr"} for k in KINDS}
mine = {"T1-a": table["long"]["L_minus_R"]["result"] == "clear", "T1-b": gap["points"] >= 5, "T1-c": table["long"]["P_minus_L"]["result"] == "equivalent",
        "T1-d": all(versus["long"][a]["points"] > 0 for a in "LP"), "T1-e": table["concise"]["L_minus_R"]["result"] == "clear"}

pub = json.loads((old.R/"analysis/T1/ANALYSIS.json").read_bytes())
largest, labels = 0., True
def compare(x, y):
    global largest, labels
    largest = max(largest, abs(x["points"]-y["delta_pp"]), abs(x["ci95"][0]-y["lower95_pp"]), abs(x["ci95"][1]-y["upper95_pp"]))
    labels &= x["result"] == y["classification"]
for k in KINDS:
    for c, x in table[k].items():
        compare(x, pub["contrasts"][k][c])
    for a, x in versus[k].items():
        compare(x, pub["math500_minus_untuned"][k][a])
compare(gap, pub["contrasts"]["concise_minus_long_repeat_cost"])
cost = sum(c["cost"] for c in C.values())
acc = {f"{k} {a.upper()} s{s}": dict(accuracy=round(100*C[k, a, s]["greedy"]["correct"].mean(), 2), finished=round(100*C[k, a, s]["greedy"]["normal"].mean(), 2)) for k, a, s in C}
out = dict(cells=len(C), data_ok=data_ok, same_question_order_for_long_and_short=same_order, largest_difference_from_report=largest, same_labels=labels,
           same_predictions=mine == pub["predictions"], cost_usd=str(cost), p_cells_usd=str(sum(C[k, "p", s]["cost"] for k in KINDS for s in SEEDS)),
           passed=bool(data_ok and same_order and labels and largest < 1e-9 and mine == pub["predictions"] and str(cost.normalize()) == str(__import__("decimal").Decimal(pub["total_upper_usd"]).normalize())),
           predictions=mine, accuracy=acc, contrasts=table, long_minus_short=kinds, short_minus_long_repeat_cost=gap, math500_minus_untuned=versus, untuned_correct_of_500=int(untuned.sum()))
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
r = lambda x: f"{x['points']:+.2f} [{x['ci95'][0]:+.2f}, {x['ci95'][1]:+.2f}] {x['result']}"
print({k: v for k, v in out.items() if k not in ("accuracy", "contrasts", "long_minus_short", "math500_minus_untuned", "short_minus_long_repeat_cost")})
for k in KINDS:
    print(k, {c: r(x) for c, x in table[k].items()}); print("  vs untuned", {a: r(x) for a, x in versus[k].items()})
print("long minus short", {a: r(x) for a, x in kinds.items()}); print("gap", r(gap))
