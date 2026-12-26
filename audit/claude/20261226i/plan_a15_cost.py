"""Cost of the two T6 cells and of T8.  python -B plan_a15_cost.py CHECKOUT OUTPUT.json

Training tokens are exact (same rows and passes as finished runs). Evaluation uses what the same arm cost at its lowest finished rate.
Holds follow the runner: 1.5 times the forecast, whose evaluation part comes from the finished run at the original rate. T6: training + 3.
"""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

R = Path(sys.argv[1])/"reports/p012_20261111"
T4 = R/"amendment11_addendum11_results_v1"
load = lambda p: json.loads(Path(p).read_bytes())
last = load(R/"amendment11_addendum11_t3_results_v1/t3_long_r_s29/RESULT.json")
start = float(last["admission"]["prior_paid_usd"])+sum(float(load(R/f"amendment11_addendum11_t3_results_v1/{n}/RESULT.json")["uncached_upper_usd"])
        for n in ("t3_concise_p_s17", "t3_concise_p_s29", "t3_long_l_s29", "t3_long_r_s29"))
TRAIN, PREFILL, SAMPLE = .737e-6, .10e-6, .50e-6


def qwen(task, arm, validation):
    z = ZipFile(R/f"tinker_lora_qwen3_5_4b_{task}_{arm}_s17_v1/evidence.zip")
    train = json.loads(z.read("training/USAGE.json"))["training_input_tokens"]
    s = json.loads(z.read("evaluation/USAGE.json"))["sampling"]
    more = 1+validation*500/(5000 if task == "math" else 1319)
    forecast = train*TRAIN+more*(s["prefill_tokens_uncached_upper"]*PREFILL+s["completion_tokens"]*SAMPLE)
    ev = load(T4/f"a11_11_t4_4b_{task}_{arm}_lr4905em8_s17/RESULT.json")["evaluations"]
    cost = train*TRAIN+sum(ev[k]["prefill"]*PREFILL+ev[k]["sample"]*SAMPLE for k in ("greedy", *(["holdout500"] if validation else [])))
    return cost, 1.5*forecast


cells = []
for s in (17, 29):
    done = load(R/f"amendment11_addendum11_t3_results_v1/t3_concise_p_s{s}/RESULT.json")
    cells.append(("T6", f"t6_concise_p_s{s}", float(done["uncached_upper_usd"]), float(done["train_uncached_upper_usd"])+3))
for arm in "rp":
    for task in ("gsm8k", "math"):
        cells.append(("T8 step 1", f"{task} {arm.upper()} 1.635e-5 s17", *qwen(task, arm, True)))
a = load(T4/"a11_9_t1_long_r_s17/RESULT.json")["accounting"]
cells.append(("T8 step 2", "math long R 1.635e-5 s17", float(a["upper_usd"]), float(a["reserved_usd"])))
for task in ("math", "gsm8k"):
    for arm in "rpl":
        cells.append(("T8 step 3", f"{task} {arm.upper()} chosen rate s29", *qwen(task, arm, False)))
paid, rows, by = start, [], {}
for step, name, cost, hold in cells:
    needs = paid+hold+(cells[1][3] if name == cells[0][1] else 0)      # the two T6 cells may run together
    paid += cost
    by[step] = by.get(step, 0)+cost
    rows.append(dict(step=step, cell=name, cost=round(cost, 2), hold=round(hold, 2), needs=round(needs, 1), settled_after=round(paid, 1)))
out = dict(settled=round(start, 2), cost_by_step={k: round(v, 1) for k, v in by.items()}, T8=round(sum(v for k, v in by.items() if k != "T6"), 1),
           total=round(paid, 1), highest_need=max(r["needs"] for r in rows), cells=rows)
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps({k: v for k, v in out.items() if k != "cells"}, indent=1))
for r in rows:
    print(*r.values(), sep=" | ")
