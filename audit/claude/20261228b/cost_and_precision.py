"""Addendum 17: what four more 4B runs cost, and how precise one new pair of runs would be.

    python -B cost_and_precision.py CHECKOUT OUTPUT.json        (needs numpy; reads the published T8 and T4 files only)

Cost: the finished seed 29 runs, split into training, prompts and generated tokens, with MATH generation halved.
Precision: L minus R for the two finished pairs of runs, on all test questions and on the odd positions of MATH.
"""
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; T8, T4 = ROOT/"amendment11_addendum15_results_v1", ROOT/"amendment11_addendum11_results_v1"
PAID, CAP, BALANCE = 281.313119047, 288, 7.56
split = {}
for t in ("gsm8k", "math"):
    for a in "RL":
        z = json.loads((T8/f"a11_15_t8_4b_{t}_{a.lower()}_selected_s29/RESULT.json").read_text()); e, p = z["evaluations"]["greedy"], z["accounting"]["prices_per_million"]
        s = e["sample"]*float(p["sample"])/1e6; f = e["prefill"]*float(p["prefill"])/1e6; split[t, a] = (float(z["accounting"]["upper_usd"])-s-f, s+f)
half = lambda t: .5 if t == "math" else 1
paid, order = PAID, []
for t, a in (("math", "R"), ("gsm8k", "R"), ("math", "L"), ("gsm8k", "L")):
    c = split[t, a][0]+half(t)*split[t, a][1]; order.append(dict(task=t, run=a, forecast_usd=round(c, 2), reserve_fits_under_cap=paid+1.5*c <= CAP)); paid += c


def right(f): return np.array([int(json.loads(x)["correct"]) for x in (f/"greedy.jsonl").read_text().splitlines()], float)


def pair(d):
    g = np.random.Generator(np.random.PCG64(20261217)); n = len(d); lo, hi = np.quantile([d[g.integers(0, n, n)].mean()*100 for _ in range(10000)], [.025, .975])
    return dict(questions=n, L_minus_R=round(100*d.mean(), 2), half_width=round((hi-lo)/2, 2))


runs = {("gsm8k", 17): (T4/"a11_11_t4_4b_gsm8k_l_lr1635em7_s17", T8/"a11_16_t8_4b_gsm8k_r_lr4905em9_s17"), ("math", 17): (T4/"a11_11_t4_4b_math_l_lr1635em7_s17", T8/"a11_16_t8_4b_math_r_lr4905em9_s17"),
        **{(t, 29): (T8/f"a11_15_t8_4b_{t}_l_selected_s29", T8/f"a11_15_t8_4b_{t}_r_selected_s29") for t in ("gsm8k", "math")}}
precision = {}
for (t, s), (l, r) in runs.items():
    d = right(l)-right(r); precision[f"{t} seed {s}"] = dict(all=pair(d), **(dict(odd_positions=pair(d[::2])) if t == "math" else {}))
full = sum(sum(v) for v in split.values()); out = dict(order=order, total_usd=round(paid-PAID, 2), balance_left_usd=round(BALANCE-(paid-PAID), 2), total_with_all_5000_math_questions_usd=round(full, 2), one_pair_of_runs=precision)
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
