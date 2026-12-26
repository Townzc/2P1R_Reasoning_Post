"""T3 and T6 predictions from the published per-question rows.  The packet's analysis code is not imported.

    python -B decide_t3_t6.py CHECKOUT OUTPUT.json
Gain = R minus L in points over all 1,000 questions. Two seeds: average within each question, then 10,000 paired
question resamples (PCG64, seed 20261217). Three scorings: last box in the full output (primary), body only, and
the primary one with 'finished' read as any stop by the service instead of the registered one.
"""
import json
from pathlib import Path
import sys

import numpy as np

R = Path(sys.argv[1])/"reports/p012_20261111"
D3, D6 = R/"amendment11_addendum11_t3_results_v1", R/"amendment11_addendum12_results_v1"
obs = {}
for f in [*D3.glob("t3_*/OBSERVATIONS.jsonl"), *D6.glob("t6_*/OBSERVATIONS.jsonl")]:
    obs[f.parent.name] = [json.loads(x) for x in f.read_bytes().splitlines()]
uid = [x["uid"] for x in obs["t3_untuned"]]
assert all([x["uid"] for x in v] == uid for v in obs.values())
col = {n: {k: np.array([bool(x[k]) for x in v]) for k in ("correct", "body_correct", "finished", "sdk_stop")} | {"tokens": np.array([x["completion_tokens"] for x in v])} for n, v in obs.items()}


def boot(x):
    rng = np.random.Generator(np.random.PCG64(20261217))
    m = np.concatenate([x[rng.integers(0, len(x), size=(min(128, 10000-i), len(x)))].mean(1) for i in range(0, 10000, 128)])*100
    return [round(float(v), 2) for v in (x.mean()*100, *np.quantile(m, [.025, .975]))]


def gain(block, kind, seeds, key="correct"):
    names = [(f"{block}_{kind}_r_s{s}", f"{block}_{kind}_l_s{s}") for s in seeds]
    if any(n not in col for p in names for n in p):
        return None
    return sum(col[r][key].astype(float)-col[l][key] for r, l in names)/len(names)


g = {}
for key in ("correct", "body_correct"):
    for block, kind, seeds in [(b, k, s) for b in ("t3", "t6") for k in ("concise", "long", "thinking") for s in ((17,), (29,), (17, 29))]:
        x = gain(block, kind, seeds, key)
        if x is not None:
            g[f"{key} {block} {kind} {'+'.join(map(str, seeds))}"] = boot(x)
both = (17, 29)
diff = {f"{key} thinking minus concise, default rate, {'+'.join(map(str, s))}": boot(gain("t3", "thinking", s, key)-gain("t3", "concise", s, key)) for key in ("correct", "body_correct") for s in ((17,), (29,), both)}
diff["correct low minus default rate, concise, 17+29"] = boot(gain("t6", "concise", both)-gain("t3", "concise", both))
diff["correct thinking (default) minus concise (low rate), 17+29"] = boot(gain("t3", "thinking", both)-gain("t6", "concise", both))
stop = {}
for name, k in (("registered", "finished"), ("any stop", "sdk_stop")):
    cond = {(a, s): 100*col[f"t3_thinking_{a}_s{s}"]["correct"][col[f"t3_thinking_{a}_s{s}"][k]].mean() for a in "lr" for s in both}
    rate = {(a, s): 100*col[f"t3_thinking_{a}_s{s}"][k].mean() for a in "lr" for s in both}
    stop[name] = dict(finish_rate={f"{a} s{s}": round(float(v), 1) for (a, s), v in rate.items()}, accuracy_if_finished={f"{a} s{s}": round(float(v), 2) for (a, s), v in cond.items()},
                      finish_rate_change=boot(sum(col[f"t3_thinking_r_s{s}"][k].astype(float)-col[f"t3_thinking_l_s{s}"][k] for s in both)/2),
                      conditional_change=round(float(np.mean([cond["r", s]-cond["l", s] for s in both])), 2), mean_l_rate=round(float(np.mean([rate["l", s] for s in both])), 2))
m = lambda k: g[k][0]
th, sh, low = m("correct t3 thinking 17+29"), m("correct t3 concise 17+29"), m("correct t6 concise 17+29")
trigger = abs(m("correct t3 thinking 17")-m("correct t3 concise 17"))
decisions = {"T3-a (thinking gain >= 3)": th >= 3, "T3-b (thinking L finished < 70%)": {k: v["mean_l_rate"] < 70 for k, v in stop.items()}, "T3-c (short gain <= -3)": sh <= -3, "T3-d (thinking - short >= 8)": th-sh >= 8,
             "T3-f (accuracy if finished: R - L <= 3)": {k: v["conditional_change"] <= 3 for k, v in stop.items()}, "T3-e, T3-g": "waiting for positions 18 to 21",
             "T6 thinking pair triggered (gap >= 5 at seed 17)": [round(trigger, 1), trigger >= 5], "T6-a (low-rate short gain < 0)": low < 0, "T6-b (low - default >= 3)": low-sh >= 3, "T6-c (low-rate short gain <= -3)": low <= -3, "T6-d, T6-e": "not triggered"}
print_ready = dict(gains=g, differences=diff, thinking_stops=stop, decisions=decisions, mean_tokens={n: int(c["tokens"].mean()) for n, c in sorted(col.items())})
Path(sys.argv[2]).write_text(json.dumps(print_ready, indent=1, default=bool)+"\n")
print(json.dumps(print_ready, indent=1, default=bool))
