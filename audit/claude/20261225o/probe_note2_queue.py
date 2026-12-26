"""The whole queue against the packet's own admission, wave and settlement code, with a real SQLite ledger.

    cd CHECKOUT && python -B probe_note2_queue.py OUTPUT.json
Positions 5 to K run under revision d17cb6e6f and its cap of 280, the rest under Note 2 with a cap of 280 to 288.
Evaluation costs are random. Checked after every event: settled + held <= the cap in force; a cell is excluded only when
settled + its hold > cap; every cell ends as run, excluded or skipped. A cell that is admitted must also be able to finish.
"""
from collections import Counter
from contextlib import ExitStack
from datetime import datetime
from decimal import Decimal as D
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path[:0] = [".", "tests"]
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12 as v2
from operations.p012 import a11_addendum12_ledger as old_account
from operations.p012 import a11_addendum12_note2 as app
from operations.p012 import a11_addendum12_note2_ledger as account
from operations.p012 import a11_addendum12_note2_plan as plan
from operations.p012 import a11_addendum12_plan as old_plan
from operations.p012 import a11_addendum12_runtime as old_rt

base = old_rt.public.read(old_rt.patch.original.data.BASE/"REQUESTS.json")
new, before = plan.inventory(base), old_plan.inventory(base)
START = D("134.67")                                                            # settled after t3_thinking_l_s17 and T1
DONE = ("t3_untuned", "t3_concise_l_s17", "t3_long_l_s17", "t3_thinking_l_s17")
cents = lambda x: D(str(round(x, 4)))
assert io.WAVE == 64
WAVES = [(i, min(i+io.WAVE, 1000)) for i in range(0, 1000, io.WAVE)]


def one(rng, cap, switch, thinking_r, short_low, long_=1.41, short=.55, parallel=1, noise=0.):
    L, now = io.ledger, datetime(2026, 12, 26, 9, tzinfo=io.ledger.PST)
    rates = {io.STUDENT: io.PRICES["student"], io.TEACHER: io.PRICES["teacher"]}
    quote = dict(day="20261226", sha256="0"*64, rates={k: {m: str(c) for m, c in v.items()} for k, v in rates.items()})
    def evaluation(name):
        e = (thinking_r if "_r_" in name else 4.89) if "thinking" in name else long_ if "long" in name else short_low if name.startswith("t6") else short
        return min(cents(e*(1+rng.uniform(-noise, noise))), D(new[name]["sampling_upper_usd"]))
    with TemporaryDirectory() as tmp, ExitStack() as s:
        root = Path(tmp)
        policy, note = dict(limit_usd=str(cap)), dict(review="stand-in")
        for module, key, value in ((io, "WORK", root/"jobs"), (io, "BASE", root), (L, "ROOT", root), (v2, "PRIVATE", root/"a12"),
                                   (old_plan, "EXCLUSIONS", root/"exclusions"), (plan, "EXCLUSIONS", root/"exclusions"),
                                   (plan, "policy", lambda *a, **k: policy), (plan, "review", lambda *a, **k: note)):
            s.enter_context(patch.object(module, key, value))
        for module, key, value in ((L, "now", now), (io.pilot, "now", now), (L, "t0", (START, D(0))), (L, "price_record", quote)):
            s.enter_context(patch.object(module, key, return_value=value))
        (root/"jobs").mkdir()
        for name in DONE:                                                      # already inside START
            old_account.reserve(before[name]); old_account.charge(before[name], D("0.0001"), True)
        todo, running, finished, excluded, stuck, skipped = list(plan.ORDER[4:]), {}, list(DONE), [], [], []
        peak = D(0)
        def sound(limit):
            nonlocal peak
            x = account.snapshot(D(cap))
            total = D(x["uncached_completed_and_t0_usd"])+D(x["reserved_usd"])
            peak = max(peak, total)
            assert total <= limit, (total, limit)
            return D(x["uncached_completed_and_t0_usd"])
        while todo or running:
            old_open = any(v[1] for v in running.values())
            progressed = False
            if todo and len(running) < parallel:
                name = todo[0]
                i = plan.ORDER.index(name)
                condition = dict(triggered=True) if "t3_thinking_r_s17" in finished else dict(triggered=None) if "t3_thinking_r_s17" in excluded else None
                if name == plan.T6_IF[1] and plan.T6_IF[0] in excluded:
                    todo.pop(0); skipped.append(name); continue
                if not (i >= 15 and condition is None) and not (i >= 6 and not set(plan.ORDER[:6]) <= set(finished)):
                    paid = sound(D(cap))
                    if i < switch:
                        try:
                            old_account.reserve(before[name]); (root/"jobs"/(name+".sqlite")).touch()
                            running[name] = (evaluation(name), True); todo.pop(0); progressed = True
                        except Exception:
                            assert running, f"{name}: does not fit under 280 before the switch"
                    else:
                        gate = dict(id=name, release="0"*40, policy=policy, note2_review=note, conditional=condition)
                        try:
                            app.admit(name, (new, {}, []), gate, False)
                            (root/"jobs"/(name+".sqlite")).touch()
                            running[name] = (evaluation(name), False); todo.pop(0); progressed = True
                        except app.rt.d.Stop as e:
                            if "Budget exclusion" in str(e):
                                assert paid+plan.bounds(new[name])[2] > cap
                                excluded.append(name); todo.pop(0); progressed = True
                            else:
                                assert running, f"{name}: {e}"
            if progressed and rng.random() < .6:
                continue
            if running:
                name = rng.choice(sorted(running))
                e, legacy = running[name]
                train = D(new[name]["training"]["train_upper_usd"])
                if legacy:
                    old_account.charge(before[name], train+e, True)
                else:
                    prefill = D(new[name]["prefill_upper"])
                    full = D(new[name]["sampling_upper_usd"])
                    try:
                        for a, b in WAVES:                                     # the runner sends 64 questions at a time
                            account.additional_cover(new[name], D(cap), train+e*a/1000, full*(b-a)/1000, "0"*64)
                    except app.rt.d.Stop as x:
                        others = len(running) > 1
                        if others:
                            continue
                        stuck.append([name, str(x)[:60], float(account.snapshot(D(cap))["uncached_completed_and_t0_usd"])])
                        break
                    account.settle(new[name], train+e, True, D(cap))
                running.pop(name); finished.append(name)
            else:
                assert progressed or not todo, f"nothing can move: {todo[:1]}"
            sound(D(cap))
        if not stuck:
            assert sorted(finished+excluded+skipped) == sorted(plan.ORDER)
        return dict(excluded=excluded, stuck=stuck, total=float(sound(D(cap))), peak=float(peak))


grid = {f"cap {c}, thinking R evaluation {r}, T6 short {t}": one(random.Random(1), c, 15, r, t) for c in (288, 285) for r in (3, 4, 4.9, 6, 7) for t in (.55, 1, 2)}
rng = random.Random(8)
runs, failures = [], []
for k in range(200):
    args = dict(cap=rng.choice((282, 284, 285, 286, 287, 288)), switch=rng.choice((6, 9, 12, 15)), thinking_r=rng.uniform(1.5, 8), short_low=rng.uniform(.4, 3),
                long_=rng.uniform(.8, 2.9), short=rng.uniform(.4, 1.5), parallel=rng.choice((1, 2, 3)), noise=.1)
    try:
        runs.append(one(rng, **args))
    except AssertionError as e:
        failures.append([args, str(e)[:160]])
out = dict(random_queues=len(runs), assertion_failures=failures[:5], failures=len(failures), highest_settled_plus_held=max(r["peak"] for r in runs), queues_stuck_after_admission=sum(bool(r["stuck"]) for r in runs),
           where_stuck=dict(Counter(r["stuck"][0][0] for r in runs if r["stuck"])), how_often_excluded=dict(Counter(x for r in runs for x in r["excluded"]).most_common()),
           grid_stuck=sum(bool(v["stuck"]) for v in grid.values()), grid=grid)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps({k: v for k, v in out.items() if k != "grid"}, indent=1))
for k, v in grid.items():
    print(k, "|", v["total"], v["excluded"], "| STUCK "+str(v["stuck"]) if v["stuck"] else "")
