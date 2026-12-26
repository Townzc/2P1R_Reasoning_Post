"""The whole queue against the packet's own admission code and a real SQLite ledger.  Target d17cb6e6f.

    cd CHECKOUT && python -B probe_a12_queue.py OUTPUT.json
Cells finish in random order with random costs. After every event: settled + held <= 280, the order holds, a cell is
excluded only when its full cost no longer fits, and nothing is left waiting forever.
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

sys.path[:0] = ["."]
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12 as app
from operations.p012 import a11_addendum12_plan as plan
from operations.p012 import a11_addendum12_runtime as rt

jobs = plan.inventory(rt.public.read(rt.patch.original.data.BASE/"REQUESTS.json"))
cents = lambda x: D(str(round(x, 4)))
FINISHED = ("t3_untuned", "t3_concise_l_s17", "t3_long_l_s17")
SETTLED = D("92.6743")+D("6.1709")+D("0.8031")+D("0.2494")+D("1.9469")         # teacher and earlier blocks, three cells, restore check


def one(rng, parallel, thinking=None):
    L, now = io.ledger, datetime(2026, 12, 26, 9, tzinfo=io.ledger.PST)
    rates = {io.STUDENT: io.PRICES["student"], io.TEACHER: io.PRICES["teacher"]}
    quote = dict(day="20261226", sha256="0"*64, rates={k: {m: str(c) for m, c in v.items()} for k, v in rates.items()})
    trigger = rng.random() < .8
    # Measured so far: USD 0.55 for one short-rewrite evaluation, USD 1.41 for one long-solution evaluation.
    long_, short = (1.41, .55) if thinking else (rng.uniform(.4, 3), rng.uniform(.3, 2))
    think = thinking or rng.uniform(1.5, 8.2)
    def price(name):
        req = jobs[name]
        ev = think if "thinking" in name else long_ if "long" in name else short
        return D(req["training"]["train_upper_usd"])+min(cents(ev if thinking else ev*rng.uniform(.9, 1.1)), D(req["sampling_upper_usd"]))
    with TemporaryDirectory() as tmp, ExitStack() as s:
        root = Path(tmp)
        for module, key, value in ((io, "WORK", root/"jobs"), (io, "BASE", root), (L, "ROOT", root), (app, "PRIVATE", root/"a12"), (plan, "EXCLUSIONS", root/"exclusions")):
            s.enter_context(patch.object(module, key, value))
        for module, key, value in ((L, "now", now), (io.pilot, "now", now), (L, "t0", (SETTLED, D(0))), (L, "price_record", quote)):
            s.enter_context(patch.object(module, key, return_value=value))
        (root/"jobs").mkdir()
        L.reserve("a11_11_t1_p", "23.267875")                                   # four T1 P fits, still open
        for name in plan.old.FIRST:
            rt.account.reserve(jobs[name])
            amount = price(name) if name not in FINISHED else D("0.0001")
            rt.account.charge(jobs[name], amount, True)
        running, finished, waits, t1p, peak = {}, set(plan.old.FIRST), 0, True, D(0)
        todo = list(plan.ORDER[6:])
        def sound():
            nonlocal peak
            x = L.snapshot()
            total = D(x["uncached_completed_and_t0_usd"])+D(x["reserved_usd"])
            peak = max(peak, total)
            assert total <= 280, total
            return D(x["uncached_completed_and_t0_usd"])
        while todo or running:
            gate = dict(conditional=dict(triggered=trigger) if "t3_thinking_r_s17" in finished else dict(triggered=None) if (plan.EXCLUSIONS/"t3_thinking_r_s17.json").is_file() else None)
            started = False
            if todo and len(running) < parallel:
                name = todo[0]
                pair = name in plan.T6_IF
                if pair and gate["conditional"] and not gate["conditional"]["triggered"]:
                    todo.pop(0); continue
                if plan.ORDER.index(name) >= plan.ORDER.index(plan.T6_IF[0]) and gate["conditional"] is None:
                    pass                                                       # the entry point needs thinking R s17 first
                else:
                    before = sound()
                    try:
                        app.admit(name, (jobs, {}, []), gate, False)
                        (root/"jobs"/(name+".sqlite")).touch()
                        running[name] = price(name); todo.pop(0); started = True
                    except rt.d.Stop as e:
                        if "Budget exclusion" in str(e):
                            assert before+D(jobs[name]["reservation_usd"]) > 280
                            todo.pop(0); started = True
                        elif "Skip its L" in str(e):
                            assert name == plan.T6_IF[1] and (plan.EXCLUSIONS/(plan.T6_IF[0]+".json")).is_file()
                            todo.pop(0); started = True
                        else:
                            assert "outstanding" in str(e), str(e)
                            waits += 1
                    sound()
            if started and rng.random() < .7:
                continue
            if t1p and (not running or rng.random() < .1):
                L.settle("a11_11_t1_p", cents(rng.uniform(17, 23)) if not thinking else D("23.27")); t1p = False
            elif running:
                name = rng.choice(sorted(running))
                rt.account.charge(jobs[name], running.pop(name), True); finished.add(name)
            else:
                assert started or not todo, f"stuck at {todo[:1]}"
            sound()
        out = sorted((p.stem for p in plan.EXCLUSIONS.glob("*.json")), key=plan.ORDER.index)
        for name in plan.ORDER:
            skipped = name in plan.T6_IF and (not trigger or name == plan.T6_IF[1] and plan.T6_IF[0] in out)
            assert (name in finished)+(name in out)+skipped == 1, name
        return dict(excluded=out, total=float(sound()), peak=float(peak), waits=waits)


rng = random.Random(8)
runs = [one(rng, rng.choice((1, 2, 3, 5))) for _ in range(300)]
fixed = {f"thinking evaluation {e}": one(random.Random(1), 1, thinking=e) for e in (3., 3.5, 4., 4.5, 5., 6., 7.)}
train_left = sum(D(jobs[n]["training"]["train_upper_usd"]) for n in plan.ORDER if n not in FINISHED)
everything = {f"thinking evaluation {e}": round(float(SETTLED+D("23.27")+train_left)+sum(e if "thinking" in n else 1.41 if "long" in n else .55
              for n in plan.ORDER if n not in FINISHED), 1) for e in (3., 3.5, 4., 4.5, 5., 6.)}
out = dict(random_queues=len(runs), highest_settled_plus_held=max(r["peak"] for r in runs), highest_total=max(r["total"] for r in runs),
           queues_that_had_to_wait=sum(r["waits"] > 0 for r in runs), how_often_excluded=dict(Counter(x for r in runs for x in r["excluded"]).most_common()),
           total_if_every_cell_ran=everything, one_at_a_time=fixed)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
