"""How firm is the learning rate that validation chose for R (512 questions, 16 passes) on Qwen3.5-4B?

    python -B rate_choice_4b.py CHECKOUT OUTPUT.json        (needs numpy; reads the published rows only)

After the fact and not part of any registered rule.  The 500 validation questions choose the rate.  This asks whether the 1,319 or
5,000 test questions, which played no part in the choice, agree: once with all of them, and once choosing on random halves.
4.905e-4, the default rate, is left out: R answered only 377 and 227 validation questions there.
"""
import collections, json, sys
from pathlib import Path
import numpy as np

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; T8, T4 = ROOT/"amendment11_addendum15_results_v1", ROOT/"amendment11_addendum11_results_v1"
RUNS = {"1.635e-4": (T4, "a11_11_t4_4b_{}_r_lr1635em7_s17"), "4.905e-5": (T4, "a11_11_t4_4b_{}_r_lr4905em8_s17"),
        "1.635e-5": (T8, "a11_15_t8_4b_{}_r_low_s17"), "4.905e-6": (T8, "a11_16_t8_4b_{}_r_lr4905em9_s17")}


def right(folder, panel): return np.array([int(json.loads(x)["correct"]) for x in (folder/(panel+".jsonl")).read_text().splitlines()], float)


def interval(d):
    g = np.random.Generator(np.random.PCG64(20261217)); n = len(d)
    lo, hi = np.quantile([d[g.integers(0, n, n)].mean()*100 for _ in range(10000)], [.025, .975]); return [round(100*d.mean(), 2), round(lo, 2), round(hi, 2)]


out = {}
for task in ("gsm8k", "math"):
    v = {k: right(r/n.format(task), "holdout500") for k, (r, n) in RUNS.items()}; t = {k: right(r/n.format(task), "greedy") for k, (r, n) in RUNS.items()}
    second = max((k for k in v if k != "4.905e-6"), key=lambda k: v[k].sum()); n = len(t["4.905e-6"]); g = np.random.Generator(np.random.PCG64(5)); c = collections.Counter()
    for _ in range(1000):
        half = g.permutation(n)[:n//2]; c[max(t, key=lambda k: t[k][half].mean())] += 1
    out[task] = dict(validation_of_500={k: int(x.sum()) for k, x in v.items()}, test_pct={k: round(100*x.mean(), 2) for k, x in t.items()},
                     added_rate_minus_second=dict(second=second, test=interval(t["4.905e-6"]-t[second]), validation=interval(v["4.905e-6"]-v[second])), chosen_on_1000_random_test_halves=dict(c))
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
