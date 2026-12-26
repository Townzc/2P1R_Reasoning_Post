"""Cost of Addendum 13 on top of the four remaining cells.  cd CHECKOUT && python -B plan_a13_cost.py OUTPUT.json

Training cost is exact, from the published row sizes. Evaluations use what the same kind of run has cost so far (USD per
1,000 questions): thinking 4.9, short rewrite 0.5, long solution 1.5. Holds: thinking at the full ceiling, the rest training + 3.
"""
import json
from pathlib import Path
import sys

sys.path[:0] = ["."]
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012.a11_addendum11_pilot_data import cost

jobs, roster, _ = public.manifests()
read = lambda f: json.loads(Path(f).read_bytes())
R = Path("reports/p012_20261111")
done = {f.parent.name: float(read(f)["uncached_upper_usd"]) for d in ("amendment11_addendum11_t3_results_v1", "amendment11_addendum12_results_v1") for f in (R/d).glob("t*_s*/RESULT.json")}
late = ("t3_thinking_l_s29", "t3_concise_l_s29", "t6_concise_l_s17", "t6_concise_l_s29", "t3_thinking_r_s17", "t3_thinking_r_s29", "t3_concise_r_s29", "t6_concise_r_s17", "t6_concise_r_s29")
settled = float(read(R/"amendment11_addendum11_t3_results_v1/t3_thinking_r_s17/RESULT.json")["admission"]["prior_paid_usd"])+sum(done[n] for n in late)
EV, FULL = dict(thinking=4.9, concise=.5, long=1.5), float(jobs["t3_untuned"]["sampling_upper_usd"])
train = lambda key, a, b, epochs: float(cost("student", train=epochs*sum(x["tokens"] for x in roster[key][a:b])))
cells = []
for n in ("t3_concise_p_s17", "t3_concise_p_s29", "t3_long_l_s29", "t3_long_r_s29"):
    t = float(jobs[n]["training"]["train_upper_usd"])
    cells.append(dict(step="0 remaining", id=n, training=t, evaluation=EV["concise" if "concise" in n else "long"], hold=t+FULL))
for step, kind in (("1 thinking", "thinking"), ("2 short", "concise"), ("4 long", "long")):
    for (a, b), seed in (((0, 64), 17), ((64, 128), 29)):
        for arm, epochs in (("r", 16), ("l", 2)):
            t = train(kind+"_512", a, b, epochs)
            cells.append(dict(step=step, id=f"t7_{kind}_{arm}64_s{seed}", training=t, evaluation=EV[kind], hold=t+(FULL if kind == "thinking" else 3)))
for s in (17, 29):
    t = float(jobs[f"t3_concise_p_s{s}"]["training"]["train_upper_usd"])
    cells.append(dict(step="3 low-rate P", id=f"t6_concise_p_s{s}", training=t, evaluation=EV["concise"], hold=t+3))
cells.sort(key=lambda c: c["step"])
paid, by = settled, {}
for c in cells:
    c["needs"] = round(paid+c["hold"], 1)
    paid += c["training"]+c["evaluation"]
    c["settled_after"] = round(paid, 1)
    by[c["step"]] = round(by.get(c["step"], 0)+c["training"]+c["evaluation"], 1)
    for k in ("training", "hold"):
        c[k] = round(c[k], 2)
four = sum(c["hold"] for c in cells if c["step"] == "0 remaining")
out = dict(settled=round(settled, 2), four_remaining_holds=round(four, 2), four_at_once=round(settled+four, 2), cost_by_step=by, total=round(paid, 1), highest_need_one_at_a_time=max(c["needs"] for c in cells), cells=cells)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps({k: v for k, v in out.items() if k != "cells"}, indent=1))
for c in cells:
    print(*c.values())
