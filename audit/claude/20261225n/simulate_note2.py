"""Which cells the budget excludes, for the cap and the hold on the last four cells.  python -B simulate_note2.py CHECKOUT OUTPUT.json

Order and full-ceiling holds: Addendum 12, Note 1. Settled cost, training cost and the holds come from the published records.
Not known yet, so varied: the evaluation of a thinking-chain R run and of the T6 short-rewrite cells (USD per cell).
Measured: short rewrite 0.55, long solution 1.41, thinking chain L 4.89.
"""
import itertools
import json
from pathlib import Path
import sys

P = Path(sys.argv[1])/"reports/p012_20261111"
read = lambda f: json.loads(f.read_bytes())
order = read(P/"amendment11_addendum12_review_v2/ORDER.json")["admission_order"]
last = read(P/"amendment11_addendum11_t3_results_v1/t3_thinking_l_s17/RESULT.json")
settled = float(last["admission"]["prior_paid_usd"])+float(last["uncached_upper_usd"])
settled += sum(float(read(P/f"amendment11_addendum11_results_v1/a11_9_t1_{k}_p_s{s}/RESULT.json")["accounting"]["upper_usd"]) for k in ("long", "concise") for s in (17, 29))
left, TAIL = order[4:], ("t3_concise_p_s17", "t3_concise_p_s29", "t3_long_l_s29", "t3_long_r_s29")
assert tuple(x["id"] for x in order[-4:]) == TAIL


def cost(x, r, t6):
    n = x["id"]
    return float(x["training_usd"])+((r if "_r_" in n else 4.89) if "thinking" in n else 1.41 if "long" in n else t6 if n.startswith("t6") else .55)


def run(cap, tail_eval, r, t6):
    paid, out = settled, []
    for x in left:
        n = x["id"]
        hold = float(x["training_usd"])+tail_eval if tail_eval and n in TAIL else float(x["reserved_usd"])
        if (n == "t6_thinking_l_s17" and "t6_thinking_r_s17" in out) or paid+hold > cap:
            out.append(n)
        else:
            paid += cost(x, r, t6)
    return dict(total=round(paid, 1), excluded=out)


grid = list(itertools.product((2, 3, 4, 4.9, 6, 7), (.55, 1, 2)))
rules = {"280, full holds": (280, None), "288, full holds": (288, None), "288, last four hold 3 for evaluation": (288, 3), "285, last four hold 3 for evaluation": (285, 3)}
table = {k: [dict(thinking_r=r, t6_short=t, **run(*d, r, t)) for r, t in grid] for k, d in rules.items()}
summary = {k: dict(all_cells_run=sum(not w["excluded"] for w in v), of=len(v), most_excluded=max(len(w["excluded"]) for w in v), largest_total=max(w["total"] for w in v)) for k, v in table.items()}
holds = {x["id"]: [round(float(x["reserved_usd"]), 2), round(float(x["training_usd"])+3, 2)] for x in order[-4:]}
Path(sys.argv[2]).write_text(json.dumps(dict(settled=round(settled, 2), cells_left=len(left), holds_before_and_after=holds, summary=summary, table=table), indent=1)+"\n")
print(json.dumps(summary, indent=1), holds)
short = lambda c: ",".join(x.replace("t3_", "").replace("t6_", "T6 ") for x in c) or "-"
for i, (r, t) in enumerate(grid):
    print(r, t, *[f"| {table[k][i]['total']} {short(table[k][i]['excluded'])}" for k in table])
