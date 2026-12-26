"""Random and boundary tables for the T3 and T6 decisions.  cd CHECKOUT && python -B check_a12_decisions.py OUTPUT.json

The expected values below are written from the text of addenda 11 and 12, not from the packet's code.
"""
from fractions import Fraction as F
import json
from pathlib import Path
import random
import sys

sys.path[:0] = ["."]
from operations.p012 import a11_addendum12_analysis as analysis
from operations.p012 import a11_addendum12_plan as plan

rng = random.Random(12)
N = 1000


def count(target=None):
    return rng.randint(0, N) if target is None else max(0, min(N, target))


def table():
    """Counts per cell. Half of the tables sit on or next to a threshold."""
    c = {}
    for s in (17, 29):
        for k in ("concise", "long", "thinking"):
            c["t3", k, "l", s] = rng.randint(250, 750)
            c["t3", k, "r", s] = count(c["t3", k, "l", s]+rng.randint(-200, 200))
        c["t3", "concise", "p", s] = count(c["t3", "concise", "r", s]+rng.choice((30, 29, 31, rng.randint(-100, 200))))
        c["t6", "concise", "l", s] = rng.randint(250, 750)
        c["t6", "concise", "r", s] = count(c["t6", "concise", "l", s]+rng.choice((-30, -29, -31, 0, rng.randint(-200, 200))))
    if rng.random() < .5:
        c["t3", "concise", "r", 17] = count(c["t3", "concise", "l", 17]-30)
        c["t3", "thinking", "r", 17] = count(c["t3", "thinking", "l", 17]-30+rng.choice((50, 49, 51, -50, -49, 80)))
    c["t6", "thinking", "l", 17] = rng.randint(250, 750)
    c["t6", "thinking", "r", 17] = count(c["t6", "thinking", "l", 17]+c["t6", "concise", "r", 17]-c["t6", "concise", "l", 17]+rng.choice((50, 49, 51, rng.randint(-100, 200))))
    return c


wrong, seen = [], {}
for t in range(20000):
    c = table()
    g = lambda b, k, s: F(c[b, k, "r", s]-c[b, k, "l", s], 10)                       # R minus L in points
    two = lambda b, k: (g(b, k, 17)+g(b, k, 29))/2
    run = abs(g("t3", "thinking", 17)-g("t3", "concise", 17)) >= 5
    outcomes, words = {}, {}
    for (b, k, a, s), x in c.items():
        name = f"{b}_{k}_{a}_s{s}"
        if b == "t6" and k == "thinking" and not run:
            continue
        done = rng.choice((0, 700, 699, 701, rng.randint(x, N))) if (k, a) == ("thinking", "l") else rng.randint(1, N)
        hits = rng.randint(0, min(done, x))
        stop = min(N, done+rng.choice((0, 0, rng.randint(0, 100))))
        more = rng.randint(hits, min(x, hits+stop-done))
        outcomes[name] = dict(questions=N, correct=x, body_correct=x, finished=done, finished_correct=hits)
        words[name] = dict(questions=N, correct=x, registered=dict(stopped=done, correct=hits), natural=dict(stopped=stop, correct=more))
    outcomes["t3_untuned"] = dict(questions=N, correct=350, body_correct=0, finished=0, finished_correct=0)
    words["t3_untuned"] = dict(questions=N, correct=350, registered=dict(stopped=0, correct=0), natural=dict(stopped=312, correct=187))

    def stops(tag):
        L = [words[f"t3_thinking_l_s{s}"][tag] for s in (17, 29)]
        R = [words[f"t3_thinking_r_s{s}"][tag] for s in (17, 29)]
        rate = F(sum(x["stopped"] for x in L), 20)
        if any(x["stopped"] == 0 for x in L+R):
            return rate < 70, None
        return rate < 70, 100*sum(F(r["correct"], r["stopped"])-F(l["correct"], l["stopped"]) for l, r in zip(L, R))/2 <= 3
    ends = sorted((two("t3", "thinking"), two("t3", "concise")))
    want = {"T3-a": two("t3", "thinking") >= 3, "T3-b": stops("registered")[0], "T3-c": two("t3", "concise") <= -3,
            "T3-d": two("t3", "thinking")-two("t3", "concise") >= 8, "T3-e": ends[0] <= two("t3", "long") <= ends[1], "T3-f": stops("registered")[1],
            "T3-g": F(sum(c["t3", "concise", "p", s]-c["t3", "concise", "r", s] for s in (17, 29)), 20) >= 3, "T3-h": None}
    sign = lambda x: (x > 0)-(x < 0)
    want6 = {"T6-a": two("t6", "concise") < 0, "T6-b": two("t6", "concise")-two("t3", "concise") >= 3, "T6-c": two("t6", "concise") <= -3,
             "T6-d": sign(g("t6", "thinking", 17)) == sign(g("t3", "thinking", 17)) if run else None,
             "T6-e": g("t6", "thinking", 17)-g("t6", "concise", 17) >= 5 if run else None}
    got = analysis.t3({k: v for k, v in outcomes.items() if k.startswith("t3_")}, {k: v for k, v in words.items() if k.startswith("t3_")})
    got6 = plan.decisions(outcomes)
    natural = dict(zip(("T3-b", "T3-f"), stops("natural")))
    if got["primary_decisions"] != want or got6["decisions"] != want6 or got6["condition"]["triggered"] != run or got["stopping"]["natural"]["decisions"] != natural:
        wrong.append(t)
    for k, v in {**want, **want6, "run T6 thinking": run}.items():
        seen.setdefault(k, {}).setdefault(str(v), 0)
        seen[k][str(v)] += 1

# What the final analysis does when the budget has excluded a cell.
full = {f"t3_{k}_{a}_s{s}": dict(questions=N, correct=500, body_correct=500, finished=900, finished_correct=450)
        for k, arms in (("concise", "lrp"), ("long", "lr"), ("thinking", "lr")) for a in arms for s in (17, 29)}
full["t3_untuned"] = dict(questions=N, correct=350, body_correct=0, finished=0, finished_correct=0)
text = {k: dict(questions=N, correct=v["correct"], registered=dict(stopped=v["finished"], correct=v["finished_correct"]),
                natural=dict(stopped=v["finished"], correct=v["finished_correct"])) for k, v in full.items()}
missing = {}
for name in ("t3_long_r_s29", "t3_concise_p_s29"):
    try:
        analysis.t3({k: v for k, v in full.items() if k != name}, {k: v for k, v in text.items() if k != name})
        missing[name] = "analysis completes"
    except Exception as e:
        missing[name] = f"{type(e).__name__}: {e}"
out = dict(tables=20000, wrong=len(wrong), seen=seen, one_cell_excluded=missing)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
