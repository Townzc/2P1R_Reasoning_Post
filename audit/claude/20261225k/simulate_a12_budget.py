"""Which T3/T6 cells the USD 280 rule would exclude.  python -B simulate_a12_budget.py CHECKOUT OUTPUT.json

Training cost is exact. Evaluation cost depends on answer length, so it is an input. Cells run one after another,
in admission order, with no interruption. Settled so far: everything up to t3_concise_l_s17.
"""
import json
from pathlib import Path
import sys

R = Path(sys.argv[1])/"reports/p012_20261111"
order = json.loads((R/"amendment11_addendum12_review_v1/ORDER.json").read_bytes())["admission_order"]
last = json.loads((R/"amendment11_addendum11_t3_results_v1/t3_concise_l_s17/RESULT.json").read_bytes())
settled = float(last["admission"]["prior_paid_usd"])+float(last["uncached_upper_usd"])
t1p = float(last["admission"]["prior_reserved_usd"])/1.5            # four T1 P fits, still open
train = {x["id"]: float(x["training_usd"]) for x in order}
ceiling = {x["id"]: float(x["forecast_usd"]) for x in order}
packet = [x["id"] for x in order][2:]
FIRST = packet[:4]
by_value = FIRST+["t3_thinking_r_s17", "t3_thinking_l_s29", "t3_thinking_r_s29",
                  "t3_concise_l_s29", "t3_concise_r_s29", "t6_concise_l_s17", "t6_concise_r_s17", "t6_concise_l_s29", "t6_concise_r_s29",
                  "t6_thinking_r_s17", "t6_thinking_l_s17",
                  "t3_concise_p_s17", "t3_concise_p_s29", "t3_long_l_s29", "t3_long_r_s29"]
assert sorted(packet) == sorted(by_value)


def run(sequence, multiplier, thinking, short=.55, long=.8):
    paid, out = settled+t1p, []
    for name in sequence:
        m = 1.5 if name in FIRST else multiplier                      # the first six keep the released rule
        if paid+m*ceiling[name] > 280:
            out.append(name)
            continue
        paid += train[name]+(thinking if "thinking" in name else long if "long" in name else short)
    return dict(total=round(paid, 1), excluded=out)


table = {}
for title, seq, m in (("packet order, 1.5 x ceiling", packet, 1.5), ("proposed order, 1.5 x ceiling", by_value, 1.5),
                      ("packet order, 1.0 x ceiling", packet, 1.), ("proposed order, 1.0 x ceiling", by_value, 1.)):
    table[title] = {f"thinking evaluation {e:.1f}": run(seq, m, e) for e in (2, 3, 4, 5, 6, 7, 8.2)}
everything = {f"thinking evaluation {e:.1f}": round(settled+t1p+sum(train[n]+(e if "thinking" in n else .8 if "long" in n else .55) for n in packet), 1) for e in (2, 3, 4, 5, 6)}
out = dict(settled=round(settled, 2), t1_p_upper=round(t1p, 2), all_training_left=round(sum(train[n] for n in packet), 2),
           highest_possible_total=round(settled+t1p+sum(ceiling[n] for n in packet), 1), total_if_every_cell_runs=everything, proposed_order=by_value, results=table)
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print({k: v for k, v in out.items() if k not in ("results", "proposed_order")})
for t, v in table.items():
    print("==", t)
    for k, x in v.items():
        print("  ", k, x["total"], x["excluded"])
