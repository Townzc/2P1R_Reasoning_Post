"""Can positions 16 and 17 run under the older cap of USD 280?  python -B project_after_l_runs.py CHECKOUT OUTPUT.json

Costs settled so far are exact. The evaluations still to come are varied: thinking-chain R (USD per run) and the
short-rewrite R runs at either rate. 'fits' means settled + full hold <= 280 at that moment, one cell after another.
"""
import json
from pathlib import Path
import sys

P = Path(sys.argv[1])/"reports/p012_20261111"
read = lambda f: json.loads(f.read_bytes())
order = {x["id"]: x for x in read(P/"amendment11_addendum12_review_v2/ORDER.json")["admission_order"]}
done = {f.parent.name: read(f) for d in ("amendment11_addendum11_t3_results_v1", "amendment11_addendum12_results_v1") for f in (P/d).glob("t*_s*/RESULT.json")}
new = ("t3_thinking_l_s29", "t3_concise_l_s29", "t6_concise_l_s17", "t6_concise_l_s29")
settled = float(done[new[0]]["admission"]["prior_paid_usd"])+sum(float(done[n]["uncached_upper_usd"]) for n in new)
waiting = ("t3_thinking_r_s17", "t3_thinking_r_s29", "t3_concise_r_s29", "t6_concise_r_s17", "t6_concise_r_s29")
assert not set(waiting) & set(done)
train = lambda n: float(order[n]["training_usd"])
rows = []
for e in (3, 4, 4.9, 6, 7, 8.2):
    for s in (.5, 1, 2):
        paid = settled+sum(train(n)+(e if "thinking" in n else s) for n in waiting)
        a = paid+float(order["t6_thinking_r_s17"]["reserved_usd"])
        later = paid+train("t6_thinking_r_s17")+e
        b = later+float(order["t6_thinking_l_s17"]["reserved_usd"])
        after = later+train("t6_thinking_l_s17")+4.89
        rows.append(dict(thinking_r=e, short_r=s, settled_before_16=round(paid, 1), position_16_needs=round(a, 1), position_17_needs=round(b, 1), settled_after_17=round(after, 1), both_fit_under_280=a <= 280 and b <= 280))
out = dict(settled=round(settled, 2), rows=rows)
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(out["settled"]); [print(*r.values()) for r in rows]
