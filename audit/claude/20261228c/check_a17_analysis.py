"""Second calculation of the Addendum 17 analysis from the published answers and training logs.  Imports nothing from the packet.

    python -B check_a17_analysis.py CHECKOUT        (needs numpy)
"""
import json, sys
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path
import numpy as np

R = Path(sys.argv[1])/"reports/p012_20261111"; T4, T8, NEW = (R/f"amendment11_addendum{k}_results_v1" for k in (11, 15, 17))
A = json.loads((NEW/"analysis/ANALYSIS.json").read_text()); bad, seen = [], 0
CONF = {"D-a": 95, "D-b": 94, "D-c": 94, "D-d": 65, "D-e": 88}
runs = {("math", "R", 17): T8/"a11_16_t8_4b_math_r_lr4905em9_s17", ("math", "L", 17): T4/"a11_11_t4_4b_math_l_lr1635em7_s17", ("gsm8k", "R", 17): T8/"a11_16_t8_4b_gsm8k_r_lr4905em9_s17",
        ("gsm8k", "L", 17): T4/"a11_11_t4_4b_gsm8k_l_lr1635em7_s17", **{(t, k, 29): T8/f"a11_15_t8_4b_{t}_{k.lower()}_selected_s29" for t in ("math", "gsm8k") for k in "RL"},
        **{(t, k, "new"): NEW/f"a11_17_t8_4b_{t}_{k.lower()}_d20261203_s17" for t in ("math", "gsm8k") for k in "RL"}}


def same(what, theirs, mine):
    global seen
    seen += 1; ok = abs(theirs-mine) < 1e-9 if isinstance(mine, float) else theirs == mine
    if not ok: bad.append((what, theirs, mine))


def right(key):
    rows = [json.loads(x) for x in (runs[key]/"greedy.jsonl").read_text().splitlines()]; assert [x["position"] for x in rows] == list(range(1, len(rows)+1))
    rows = rows[::2] if key[0] == "math" and key[2] != "new" else rows; return np.array([int(x["correct"]) for x in rows]), [x["prompt_tokens"] for x in rows]


def interval(d, k):
    g = np.random.Generator(np.random.PCG64(20261217)); n = len(d); b = [100*int(d[g.integers(0, n, n)].sum())/(k*n) for _ in range(10000)]; return [float(x) for x in np.quantile(b, [.025, .975])]


def passes(key):
    rows = [json.loads(x, parse_float=str) for x in (runs[key]/"TRAIN.jsonl").read_text().splitlines()]; assert len(rows) == 1024
    m = lambda part: sum(F(str(x["loss"]))*int(F(str(x["target_tokens"]))) for x in part)/sum(int(F(str(x["target_tokens"]))) for x in part); return m(rows[64:128]), m(rows[960:])


flags, verdicts, total, prompts = {}, {}, D(0), []
for t in ("math", "gsm8k"):
    z = A["tasks"][t]; x = {(k, s): right((t, k, s)) for k in "LR" for s in (17, 29, "new")}; n = {"math": 2500, "gsm8k": 1319}[t]
    assert len({len(v[0]) for v in x.values()}) == 1 and len(x["L", 17][0]) == n; prompts.append(len({tuple(v[1]) for v in x.values()}) == 1)                  # same questions, same order
    d = {s: x["L", s][0]-x["R", s][0] for s in (17, 29, "new")}; part = dict(first=(d[17]+d[29], 2), second=(d["new"], 1), combined=(d[17]+d[29]+2*d["new"], 4))
    for name, (v, k) in part.items():
        lo, hi = interval(v, k); est = 100*int(v.sum())/(k*n); q = z[name]
        for what, theirs, mine in (("delta", q["delta_pp"], est), ("low", q["lower95_pp"], lo), ("high", q["upper95_pp"], hi), ("n", q["questions"], n), ("net", q["weighted_net_numerator"], int(v.sum()))): same((t, name, what), theirs, mine)
        if name != "first":
            signs = int(d[17].sum()+d[29].sum())*int(d["new"].sum()) > 0; big = 100*abs(int(v.sum())) >= 3*k*n
            verdicts[t, name] = "equivalent" if -3 < lo and hi < 3 else "clear" if big and (lo > 0 or hi < 0) and signs else "indeterminate"; same((t, name, "class"), q["classification"], verdicts[t, name])
    for k in "LR":
        a, b, c = (int(x[k, s][0].sum()) for s in (17, 29, "new")); same((t, k, "counts"), [z["counts"][y][k] for y in ("first_17", "first_29", "second_17")], [a, b, c])
        for y, v in (("first", (a+b)/(2*n)), ("second", c/n), ("combined", (a+b+2*c)/(4*n))): same((t, k, y), z["percentages"][k][y], 100*v)
    two, last = passes((t, "R", "new")); same((t, "loss 2"), z["loss"]["second"], float(two)); same((t, "loss 16"), z["loss"]["last"], float(last)); same((t, "ratio"), z["loss"]["ratio"], float(last/two)); flags[t] = 2*last < two; same((t, "memorizing"), z["loss"]["still_memorizing"], flags[t])
    net = int(d["new"].sum()); flags[t, "small"] = 100*abs(net) < 3*n
    same((t, "reading"), z["interpretation"], "below three points in absolute value" if flags[t, "small"] else "exception to the 4B claim, the learning rate may not transfer" if net > 0 else "a gain from repetition on this task")
mine = {"D-a": not flags["math"] and not flags["gsm8k"], "D-b": flags["gsm8k", "small"], "D-c": flags["math", "small"], "D-d": all(verdicts[t, "second"] == "equivalent" for t in ("math", "gsm8k")), "D-e": all(verdicts[t, "combined"] == "equivalent" for t in ("math", "gsm8k"))}
for k, v in mine.items(): same(k, A["decisions"][k], v)
for key, f in runs.items():
    if key[2] == "new":
        r = json.loads((f/"RESULT.json").read_text()); total += D(r["accounting"]["upper_usd"])+sum((D(h["ledger"]["discarded_usd"]) for h in json.loads((f/"RECOVERY.json").read_text())["attempts"] if h["ledger"]["discard"]), D(0))
same("paid", D(A["uncached_upper_usd"]), total); same("transfer", A["transfer_within_3pp"], mine["D-b"] and mine["D-c"])
for t in ("math", "gsm8k"):
    for s in ("first", "second", "combined"): q = A["tasks"][t][s]; print(f"{t:6} {s:9} L-R {q['delta_pp']:+.2f} [{q['lower95_pp']:+.2f}, {q['upper95_pp']:+.2f}] {q.get('classification', '')}")
print("same prompt lengths in all six panels:", dict(zip(("math", "gsm8k"), prompts)))
print({k: (CONF[k], v) for k, v in mine.items()}, "| new spending", total, "| total", D("281.313119047")+total); print(seen, "values,", len(bad), "differ", bad[:5])
