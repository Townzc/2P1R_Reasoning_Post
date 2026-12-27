"""T6-f and the paired intervals of packet 13 against a second implementation.   cd CHECKOUT && python -B check_a13_analysis.py

The published default-rate P runs stand in for the low-rate P runs, which do not exist yet.  Then thresholds and altered requests.
"""
import json, sys
from copy import deepcopy
from pathlib import Path
import numpy as np

sys.path[:0] = ["."]
from operations.p012 import a11_addendum13 as a, a11_addendum13_analysis as an

_, _, cards = a.rt.public.manifests()
R = Path("reports/p012_20261111")
load = lambda block, name: [json.loads(x) for x in (R/f"amendment11_addendum{block}_results_v1/{name}/OBSERVATIONS.jsonl").read_bytes().splitlines()]
raw = {f"t3_concise_{x}_s{s}": load("11_t3" if True else "", f"t3_concise_{x}_s{s}") for x in "lrp" for s in (17, 29)}
raw |= {f"t6_concise_{x}_s{s}": load("12", f"t6_concise_{x}_s{s}") for x in "lr" for s in (17, 29)}
raw |= {f"t6_concise_p_s{s}": raw[f"t3_concise_p_s{s}"] for s in (17, 29)}
rows = {k: an.project(v, cards) for k, v in raw.items()}


def interval(x):
    rng = np.random.Generator(np.random.PCG64(20261217)); n = len(x)
    draws = np.array([x[rng.integers(0, n, n)].mean() for _ in range(10000)])*100
    return [100*x.mean(), *np.quantile(draws, [.025, .975])]


worst = 0.
for block in ("t3", "t6"):
    got = an.compare(rows, block)["contrasts"]
    for (x, y), pair in ((("p", "r"), "P_minus_R"), (("p", "l"), "P_minus_L"), (("r", "l"), "R_minus_L")):
        for m in an.METRICS:
            v = lambda arm, s: np.array([r[m] for r in raw[f"{block}_concise_{arm}_s{s}"]], float)
            mine = interval(sum(v(x, s)-v(y, s) for s in (17, 29))/2); g = got[pair][m]
            worst = max(worst, *(abs(p-q) for p, q in zip(mine, (g["delta_pp"], g["lower95_pp"], g["upper95_pp"]))))
            if m == "correct": print(block, pair, [round(float(q), 2) for q in mine], g["classification"])
print("largest difference from my intervals:", worst)
z = an.compare(rows, "t6")["contrasts"]["P_minus_R"]["correct"]
print("decision at 59, 60, 61 of 2,000:", [an.decision({**z, "net_correct": n}) for n in (59, 60, 61)], "| one seed only:", an.decision({**z, "seeds": [17]}))
q = json.loads((a.PACKET/"REQUESTS.json").read_bytes()); old = json.loads((R/"amendment11_addendum12_review_v2/REQUESTS.json").read_bytes())
for s in (17, 29):
    new, was = deepcopy(q[f"t6_concise_p_s{s}"]), deepcopy(old[f"t3_concise_p_s{s}"])
    flat = lambda d, p="": {k2: v2 for k, v in d.items() for k2, v2 in (flat(v, p+k+".") if isinstance(v, dict) else {p+k: v}).items()}
    n, w = flat(new), flat(was); print(s, "fields that differ from the default-rate request:", sorted(k for k in n.keys() | w.keys() if n.get(k) != w.get(k)))
print("both reservations on top of 239.662:", 239.662012521+sum(float(r["reservation_usd"]) for r in q.values()))
