"""Which T3 and T6 predictions are left undecided when cells are missing.  Target d17cb6e6f.

    cd CHECKOUT && python -B check_a12_missing.py OUTPUT.json
Needs and formulas are written from addenda 11 and 12, not from the packet's code. The first six cells never go missing.
"""
from fractions import Fraction as F
import json
from pathlib import Path
import random
import sys

sys.path[:0] = ["."]
from operations.p012 import a11_addendum12_analysis as analysis
from operations.p012 import a11_addendum12_plan as plan

rng, N, S = random.Random(21), 1000, (17, 29)
name = lambda b, k, a, s: f"{b}_{k}_{a}_s{s}"
pair = lambda b, k, seeds=S: {name(b, k, a, s) for a in "lr" for s in seeds}
NEED = {"T3-a": pair("t3", "thinking"), "T3-b": {name("t3", "thinking", "l", s) for s in S}, "T3-c": pair("t3", "concise"),
        "T3-d": pair("t3", "thinking")|pair("t3", "concise"), "T3-e": pair("t3", "thinking")|pair("t3", "concise")|pair("t3", "long"),
        "T3-f": pair("t3", "thinking"), "T3-g": {name("t3", "concise", a, s) for a in "pr" for s in S},
        "T6-a": pair("t6", "concise"), "T6-b": pair("t6", "concise")|pair("t3", "concise"), "T6-c": pair("t6", "concise"),
        "T6-d": pair("t6", "thinking", (17,))|pair("t3", "thinking", (17,)), "T6-e": pair("t6", "thinking", (17,))|pair("t6", "concise", (17,))}
later = [c for c in plan.ORDER[6:]]
wrong, undecided = [], {k: 0 for k in NEED}
for t in range(20000):
    c = {x: rng.randint(200, 800) for x in plan.ORDER}
    for x in c:
        if "_r_" in x and rng.random() < .5:
            c[x] = max(0, min(N, c[x.replace("_r_", "_l_")]+rng.choice((-30, 30, -29, 50, 0))))
    gone = set(rng.sample(later, rng.choice((0, 1, 1, 2, 3, 5))))
    g = lambda b, k, s: F(c[name(b, k, "r", s)]-c[name(b, k, "l", s)], 10)
    two = lambda b, k: (g(b, k, 17)+g(b, k, 29))/2
    run = None if name("t3", "thinking", "r", 17) in gone else abs(g("t3", "thinking", 17)-g("t3", "concise", 17)) >= 5
    if run is not True:
        gone |= set(plan.T6_IF)
    here = {x: v for x, v in c.items() if x not in gone}
    done = {x: rng.randint(max(1, v//2), N) for x, v in here.items()}
    hits = {x: rng.randint(0, min(done[x], v)) for x, v in here.items()}
    rows = {x: dict(questions=N, correct=v, body_correct=v, finished=done[x], finished_correct=hits[x]) for x, v in here.items()}
    words = {x: dict(questions=N, correct=v, registered=dict(stopped=done[x], correct=hits[x]), natural=dict(stopped=done[x], correct=hits[x]))
             for x, v in here.items() if x.startswith("t3_")}
    acc = lambda a, s: F(100*hits[name("t3", "thinking", a, s)], done[name("t3", "thinking", a, s)])
    sign = lambda x: (x > 0)-(x < 0)
    rule = {"T3-a": lambda: two("t3", "thinking") >= 3, "T3-b": lambda: F(sum(done[name("t3", "thinking", "l", s)] for s in S), 20) < 70,
            "T3-c": lambda: two("t3", "concise") <= -3, "T3-d": lambda: two("t3", "thinking")-two("t3", "concise") >= 8,
            "T3-e": lambda: min(two("t3", "thinking"), two("t3", "concise")) <= two("t3", "long") <= max(two("t3", "thinking"), two("t3", "concise")),
            "T3-f": lambda: sum(acc("r", s)-acc("l", s) for s in S)/2 <= 3,
            "T3-g": lambda: F(sum(c[name("t3", "concise", "p", s)]-c[name("t3", "concise", "r", s)] for s in S), 20) >= 3,
            "T6-a": lambda: two("t6", "concise") < 0, "T6-b": lambda: two("t6", "concise")-two("t3", "concise") >= 3, "T6-c": lambda: two("t6", "concise") <= -3,
            "T6-d": lambda: sign(g("t6", "thinking", 17)) == sign(g("t3", "thinking", 17)), "T6-e": lambda: g("t6", "thinking", 17)-g("t6", "concise", 17) >= 5}
    want = {k: rule[k]() if NEED[k] <= here.keys() else None for k in NEED}
    a, b = analysis.t3({x: v for x, v in rows.items() if x.startswith("t3_")}, words), plan.decisions(rows)
    got = {**{k: v for k, v in a["primary_decisions"].items() if k != "T3-h"}, **b["decisions"]}
    listed = set(a["not_executed"])|set(b["not_executed"])
    expected = {k for k in NEED if want[k] is None and not (k in ("T6-d", "T6-e") and run is False)}
    if got != want or listed != expected or a["primary_decisions"]["T3-h"] is not None:
        wrong.append((t, sorted(gone)))
    for k in NEED:
        undecided[k] += want[k] is None
out = dict(tables=20000, wrong=len(wrong), examples=wrong[:3], undecided=undecided)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
