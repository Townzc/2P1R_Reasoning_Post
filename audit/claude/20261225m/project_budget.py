"""Budget after t3_thinking_l_s17 and the whole of T1.  python -B project_budget.py CHECKOUT OUTPUT.json

Training cost is exact. Measured evaluations: short rewrite USD 0.55, long solution 1.41, thinking chain (base run) 4.89.
The evaluation of a thinking-chain R run is not known yet, so it is an input, and so is that of the T6 short-rewrite
cells (lower learning rate, possibly longer answers). Order and reservations: Addendum 12, Note 1.
"""
import json
from pathlib import Path
import sys

P = Path(sys.argv[1])/"reports/p012_20261111"
order = json.loads((P/"amendment11_addendum12_review_v2/ORDER.json").read_bytes())["admission_order"]
read = lambda f: json.loads(f.read_bytes())
last = read(P/"amendment11_addendum11_t3_results_v1/t3_thinking_l_s17/RESULT.json")
t1p = sum(float(read(P/f"amendment11_addendum11_results_v1/a11_9_t1_{k}_p_s{s}/RESULT.json")["accounting"]["upper_usd"]) for k in ("long", "concise") for s in (17, 29))
settled = float(last["admission"]["prior_paid_usd"])+float(last["uncached_upper_usd"])+t1p
left = order[4:]
assert [x["id"] for x in order[:4]] == ["t3_untuned", "t3_concise_l_s17", "t3_long_l_s17", "t3_thinking_l_s17"]


def cost(x, r, t6):
    n = x["id"]
    return float(x["training_usd"])+((r if "_r_" in n else 4.89) if "thinking" in n else 1.41 if "long" in n else t6 if n.startswith("t6") else .55)


def run(cap, r, t6):
    paid, out = settled, []
    for x in left:
        if x["id"] == "t6_thinking_l_s17" and "t6_thinking_r_s17" in out:
            out.append(x["id"])
        elif paid+float(x["reserved_usd"]) > cap:
            out.append(x["id"])
        else:
            paid += cost(x, r, t6)
    return dict(total=round(paid, 1), excluded=out)


def smallest_cap(r, t6):
    paid, need = settled, 0
    for x in left:
        need = max(need, paid+float(x["reserved_usd"]))
        paid += cost(x, r, t6)
    return round(need, 1)


R = (2, 3, 4, 4.9, 6, 7)
out = dict(settled=round(settled, 2), t1_p=round(t1p, 2), cells_left=len(left), rows=[
    dict(thinking_r_eval=r, t6_short_eval=t, every_cell=round(settled+sum(cost(x, r, t) for x in left), 1), cap_needed_for_every_cell=smallest_cap(r, t),
         cap_280=run(280, r, t), cap_288=run(288, r, t)) for t in (.55, 2) for r in R])
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(out["settled"], out["t1_p"], out["cells_left"])
for w in out["rows"]:
    print(w["thinking_r_eval"], w["t6_short_eval"], "| all", w["every_cell"], "| cap needed", w["cap_needed_for_every_cell"], "| 280:", w["cap_280"]["total"], w["cap_280"]["excluded"], "| 288:", w["cap_288"]["total"], w["cap_288"]["excluded"])
