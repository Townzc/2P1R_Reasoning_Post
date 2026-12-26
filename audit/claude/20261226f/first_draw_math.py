"""First training draw of C1 on MATH, before the added rates.  Descriptive: no frozen prediction is decided here.

    python -B first_draw_math.py CHECKOUT OUTPUT.json MODEL
Recounts the validation labels, applies the registered choice of rates and the rule for added rates again, and
describes the greedy test answers of every checkpoint.  The published analysis code is not imported.
"""
import json, sys, zipfile
from multiprocessing import Pool
from pathlib import Path
import numpy as np

C1, OUT, MODEL = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1", Path(sys.argv[2]), sys.argv[3]
DRAW, FINAL, GRID = 20261203, dict(L=2, P=2, K8=2, R=16), (3e-7, 1e-6, 3e-6)
load = lambda p: json.loads(Path(p).read_bytes())


def describe(f):
    r = load(f); run = f.parent.parent.name
    name = run if r["epoch"] == FINAL[r["arm"]] else f"{run}_step{64*r['epoch']}"
    with zipfile.ZipFile(C1/"evidence"/(name+".zip")) as z:
        val = [json.loads(x)["correct"] for x in z.read("validation/scores/labels.jsonl").splitlines()]
        lab = [json.loads(x) for x in z.read("greedy/scores/labels.jsonl").splitlines()]
        raw = [(json.loads(x)) for x in z.read("greedy/generation/raw.jsonl").splitlines()]
    assert len(val) == 500 and sum(val) == r["val_correct"] and len(lab) == len(raw) == 5000
    assert all(a["id"] == b["id"] and int(a["correct"]) == r["greedy"][a["id"]] for a, b in zip(lab, raw))
    ok = np.array([a["correct"] for a in lab]); box = np.array(["\\boxed" in b["text"] for b in raw])
    fmt = np.array([bool(a["format_compliant"]) for a in lab]); stop = np.array([bool(b["stopped_on_terminator"]) for b in raw])
    n = np.array([len(b["token_ids"]) for b in raw])
    return (r["arm"], r["lr"], r["epoch"]), dict(val=sum(val), test=round(100*ok.mean(), 2), stopped=round(100*stop.mean(), 2), boxed=round(100*box.mean(), 2),
        compliant=round(100*fmt.mean(), 2), right_if_compliant=round(100*ok[fmt].mean(), 2), median_tokens=float(np.median(n))), {a["id"]: int(a["correct"]) for a in lab}


def boot(x, seed=20261217, reps=10000):
    rng = np.random.Generator(np.random.PCG64(seed))
    q = np.concatenate([x[rng.integers(0, len(x), size=(min(128, reps-i), len(x)))].mean(1) for i in range(0, reps, 128)])*100
    return [round(float(v), 2) for v in (100*x.mean(), *np.quantile(q, [.025, .975]))]


if __name__ == "__main__":
    files = sorted((C1/"rows").glob(f"a11_c1_det_{MODEL}_math_{DRAW}_*/*/row.json"))
    with Pool(2) as p: got = p.map(describe, files, chunksize=1)
    table, right = {k: v for k, v, _ in got}, {k: r for k, _, r in got}
    ids = sorted(next(iter(right.values())))
    with zipfile.ZipFile(C1/f"evidence/base_{MODEL}_math.zip") as z:
        base_val = sum(json.loads(x)["correct"] for x in z.read("validation/scores/labels.jsonl").splitlines())
    note = load(C1/f"note1/rows/base_{MODEL}_math.json")["m2_rows"][0]
    with zipfile.ZipFile(C1/f"note1/evidence/base_{MODEL}_math.zip") as z:
        base = {x["id"]: int(x["correct"]) for x in map(json.loads, z.read("m2/test/answers.jsonl").splitlines())}
    assert sorted(base) == ids and sum(base.values()) == note["test_correct"]
    finals = {(a, lr): table[a, lr, e]["val"] for a, e in FINAL.items() for lr in GRID}
    applies = base_val >= max(finals.values()); decisions = {}
    for a in FINAL:
        best = min(GRID, key=lambda lr: (-finals[a, lr], lr)); extra = {3e-7: 1e-7, 3e-6: 1e-5}.get(best)
        extra = None if applies and extra == 1e-7 else extra
        pub = load(C1/f"decisions/math_{MODEL}_{a}.json")
        same = pub["extra_lr"] == extra and {float(k): v for k, v in pub["validation_correct"].items()} == {lr: finals[a, lr] for lr in GRID} \
            and pub["rule_e"]["untuned_val_correct"] == base_val and pub["rule_e"]["applies"] == applies
        decisions[a] = dict(best_so_far=best, added=extra, equals_published=same)
    pick = {a: (a, decisions[a]["best_so_far"], e) for a, e in FINAL.items()}
    star = min(((k) for k in table if k[0] == "R"), key=lambda k: (-table[k]["val"], k[2], k[1])); pick["R*"] = star
    v = lambda k: np.array([right[k][i] for i in ids], float); b = np.array([base[i] for i in ids], float)
    pairs = [("P", "R"), ("L", "R"), ("P", "L"), ("K8", "R"), ("P", "K8"), ("L", "R*"), ("P", "R*")]
    fixed = {f"{a}-{c} at {lr:g}": boot(v((a, lr, FINAL[a]))-v((c, lr, FINAL[c]))) for lr in GRID for a, c in (("P", "R"), ("L", "R"), ("P", "L"))}
    out = dict(model=MODEL, checkpoints=len(table), untuned=dict(val_original_prompt=base_val, val_by_prompt=note["validation"], chosen_prompt=note["selected"], test=round(100*b.mean(), 2)),
               rule_e_applies=applies, decisions=decisions, table={f"{a} {lr:g} e{e}": table[a, lr, e] for a, lr, e in sorted(table)}, chosen_so_far={a: list(k[1:]) for a, k in pick.items()},
               contrasts_so_far={f"{x}-{y}": boot(v(pick[x])-v(pick[y])) for x, y in pairs}, over_untuned={a: boot(v(k)-b) for a, k in pick.items()}, same_rate=fixed)
    OUT.write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps({k: v for k, v in out.items() if k != "table"}, indent=1))
    for k, t in out["table"].items(): print(f"{k:14s}", t)
