"""Same random result tables through the accepted analysis (d17cb6e6f) and through the Note 2 analysis.

    cd CHECKOUT && python -B probe_note2_analysis.py OUTPUT.json
Results, exclusions and descriptive records are made up; the two programs must give the same document and summary.
Also: what differs between the two packets, and which revisions produced the cells published so far.
"""
from contextlib import ExitStack
from decimal import Decimal as D
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path[:0] = ["."]
from operations.p012 import a11_addendum12_analysis as old
from operations.p012 import a11_addendum12_note2 as app
from operations.p012 import a11_addendum12_note2_plan as plan

R = Path("reports/p012_20261111")
two, three = ({f: json.loads((R/f"amendment11_addendum12_review_v{v}"/f).read_bytes()) for f in ("REQUESTS.json", "PREDICTIONS.json", "ORDER.json")} for v in (2, 3))
changed = {n: {k: [two["REQUESTS.json"][n].get(k), r.get(k)] for k in set(r) | set(two["REQUESTS.json"][n]) if r.get(k) != two["REQUESTS.json"][n].get(k)} for n, r in three["REQUESTS.json"].items()}
changed = {n: c for n, c in changed.items() if c}
assert list(changed) == list(plan.ORDER[17:]) and all(set(c) == {"reservation_usd"} for c in changed.values()), changed
assert all(D(c["reservation_usd"][1]) == D(three["REQUESTS.json"][n]["training"]["train_upper_usd"])+3 for n, c in changed.items())
assert two["PREDICTIONS.json"] == three["PREDICTIONS.json"] and [x["id"] for x in two["ORDER.json"]["admission_order"]] == [x["id"] for x in three["ORDER.json"]["admission_order"]]


def stats(rng):
    done = rng.randint(300, 1000); ok = rng.randint(0, done); extra = rng.randint(0, 1000-done)
    correct = ok+rng.randint(0, extra); body_ok = rng.randint(0, ok); body = rng.randint(body_ok, 1000)
    x = dict(questions=1000, correct=correct, accuracy=correct/1000, finished=done, finish_rate=done/1000, finished_correct=ok, accuracy_given_finished=ok/done,
             body_correct=body_ok, body_accuracy=body_ok/1000, body_finished_correct=body_ok, body_accuracy_given_finished=body_ok/done, boxed=1000, boxed_rate=1.,
             body_boxed=body, body_boxed_rate=body/1000, mean_output_tokens=1234.5, output_tokens=1234500)
    more = rng.randint(done, 1000); right = rng.randint(ok, min(more, correct)) if min(more, correct) >= ok else ok
    d = dict(questions=1000, correct=correct, first_boxed=900, first_correct=rng.randint(0, 900), first_accuracy=.5,
             registered=dict(stopped=done, correct=ok, rate=done/1000, accuracy=ok/done), natural=dict(stopped=more, correct=right, rate=more/1000, accuracy=right/more))
    return x, d


rng, same, seen = random.Random(3), 0, dict(with_exclusions=0, pair_not_triggered=0, pair_run=0)
for _ in range(400):
    table = {n: stats(rng) for n in plan.ORDER}
    declined = {n: dict(id=n, settled_usd="270", outstanding_usd="0", reserve_usd="12", reason="insufficient remaining budget") for n in plan.ORDER[6:] if rng.random() < rng.choice((0, .1, .4))}
    if "t3_thinking_r_s17" in declined or plan.T6_IF[0] in declined:
        declined.pop(plan.T6_IF[1], None)
    have = {n: v[0] for n, v in table.items() if n not in declined}
    c = plan.old.available_condition(have)
    if c["triggered"] is not True:
        for n in plan.T6_IF:
            declined.pop(n, None)
    gone = set(declined) | (set(plan.T6_IF) if c["triggered"] is not True else {plan.T6_IF[1]} if plan.T6_IF[0] in declined else set())
    seen["with_exclusions"] += bool(declined); seen["pair_not_triggered"] += c["triggered"] is False; seen["pair_run"] += not set(plan.T6_IF) & gone
    with TemporaryDirectory() as tmp, ExitStack() as s:
        root = Path(tmp)
        for n in plan.ORDER:
            (root/n).mkdir()
            if n not in gone:
                (root/n/"RESULT.json").write_text(json.dumps(dict(uncached_upper_usd="1.25")))
        cell = lambda name, *a, **k: (table[name][0], "f"*40)
        text = lambda name, *a, **k: dict(summary=table[name][1])
        for module, key, value in ((old.rt, "destination", lambda n: root/n), (app.rt, "destination", lambda n: root/n), (old.rt, "cell", cell), (app.rt, "cell", cell),
                                   (old.description, "verify", text), (app.description, "verify", text), (old, "exclusions", lambda r: declined), (app, "exclusions", lambda r, c: declined),
                                   (app.plan, "policy", lambda *a, **k: dict(limit_usd="288")), (app.original, "at_release", lambda *a: None), (app.v2, "GIT", lambda *a: b"f"*40)):
            s.enter_context(patch.object(module, key, value))
        for t6 in (True, False):
            a, b = old.analyze(({}, {}, []), "x", include_t6=t6), app.analyze(({}, {}, []), "x", include_t6=t6)
            assert b.pop("policy") == dict(limit_usd="288") and a == b and old.summary(a) == app.v2.analysis.summary(b)
            same += 1
versions = {p.parent.name: json.loads(p.read_bytes())["execution_commit"][:9] for p in sorted((R/"amendment11_addendum11_t3_results_v1").glob("t3_*_s17/RESULT.json"))}
out = dict(only_changed_field={n: c["reservation_usd"] for n, c in changed.items()}, same_predictions=True, same_order=True, identical_analyses=same, cases=seen, revisions_of_published_cells=versions)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
