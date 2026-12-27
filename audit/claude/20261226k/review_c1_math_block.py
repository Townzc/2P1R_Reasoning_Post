"""Independent review of one C1 block on MATH from the published archives.  The published analysis code is not imported.

    python -B review_c1_math_block.py CHECKOUT OUTPUT.json MODEL [DRAW ...]        (all three draws by default)
1. Settings of every run: recipe, data hash, learning rates step by step, question set, sampling settings, one code version.
2. Validation and test labels are counted again.  Rates, the added rate, rule E of Addendum 10 and R* are chosen again.
3. Every pooled contrast is compared with the published report when that report exists.
4. The frozen predictions of Addendum 9 (section 2.7) and Addendum 14 (section 2) that concern this block.
"""
import json, sys, zipfile
from math import cos, isclose, pi
from multiprocessing import Pool
from pathlib import Path
import numpy as np

ROOT, OUT, MODEL = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
C1 = ROOT/"reports/p012_20261111/amendment11_addendum9_results_v1"
load = lambda p: json.loads(Path(p).read_bytes())
ALL = (20261203, 20261204, 20261205)
DRAWS = tuple(int(d) for d in sys.argv[4:]) or ALL
FINAL, GRID, LOW, HIGH = dict(L=2, P=2, K8=2, R=16), (3e-7, 1e-6, 3e-6), 1e-7, 1e-5
SHAPE = dict(L=(512, 1), P=(4096, 1), K8=(512, 8), R=(512, 1))
FILES = load(C1.parent/"amendment11_addendum9_review_a_v1/DATA.json")["tasks"]["math"]
lines = lambda b: [json.loads(x) for x in b.splitlines()]


def one(f):
    r, run, bad = load(f), f.parent.parent.name, []
    want = lambda ok, what: ok or bad.append(f"{run} pass {r['epoch']}: {what}")
    key = (r["draw"], r["arm"], r["lr"], r["epoch"])
    name = run if r["epoch"] == FINAL[r["arm"]] else f"{run}_step{64*r['epoch']}"
    with zipfile.ZipFile(C1/"evidence"/(name+".zip")) as z:
        val, lab = (lines(z.read(s+"/scores/labels.jsonl")) for s in ("validation", "greedy"))
        want(len(val) == 500 and sum(bool(x["correct"]) for x in val) == r["val_correct"], "validation count")
        want(len(lab) == 5000 and {x["id"]: int(x["correct"]) for x in lab} == r["greedy"], "test labels")
        want(json.loads(z.read("row.json")) == r, "row in the archive")
        gen = {s: json.loads(z.read(s+"/generation/MANIFEST.json")) for s in ("validation", "greedy")}
        for s, n in (("validation", 500), ("greedy", 5000)):
            c = gen[s]["config"]
            want((gen[s]["input_rows"], c["protocol"], c["task"], c["n"], c["temperature"], c["max_tokens"], c["max_model_len"], c["seed"], c["dtype"]) ==
                 (n, "omi2", "math", 1, 0.0, 4096, 8192, 17, "bfloat16"), s+" settings")
        inputs = (gen["validation"]["input_sha256"], gen["greedy"]["input_sha256"], gen["greedy"]["code_commit"], gen["greedy"]["config"]["revision"])
        train = None
        if "training/MANIFEST.json" in z.namelist():
            train = json.loads(z.read("training/MANIFEST.json"))
        state = json.loads(z.read("training/checkpoint/trainer_state.json")) if "training/checkpoint/trainer_state.json" in z.namelist() else None
    data = recipe = None
    if train:
        c, (parents, paths) = train["config"], SHAPE[r["arm"]]
        steps, spec = parents*paths*FINAL[r["arm"]]//8, FILES["draws"][str(r["draw"])]["files"]
        data = train["dataset"]["sha256"]
        want((c["learning_rate"], c["num_train_epochs"]) == (r["lr"], FINAL[r["arm"]]), "rate or passes")
        want((train["dose"]["parents"], train["dose"]["paths_per_parent"], train["dose"]["expected_updates"]) == (parents, paths, steps), "amount of training")
        want(any(v.get("sha256") == data and v.get("rows", parents*paths) == parents*paths for v in spec.values() if isinstance(v, dict)), "data hash of this draw")
        want(train["deterministic_torch"] is True and train["deterministic_cudnn"] is True, "deterministic switches")
        want(train["length_report"]["over_cutoff_rows"] == 0, "no truncated rows")
        recipe = json.dumps({k: v for k, v in c.items() if k not in ("learning_rate", "num_train_epochs", "dataset")}, sort_keys=True)+train["model"]["revision"]+train["llamafactory_commit"]
        if r["epoch"] == FINAL[r["arm"]] and state:
            log = [h for h in state["log_history"] if "learning_rate" in h]
            want(len(log) == steps == state["global_step"], "number of updates")
            want(all(h["step"] == i+1 and isclose(h["learning_rate"], r["lr"]*(1+cos(pi*(i+1)/steps))/2, rel_tol=1e-9, abs_tol=1e-15) for i, h in enumerate(log)), "learning rates by step")
    G = None
    if state:
        G = sum(h["learning_rate"] for h in state["log_history"] if "learning_rate" in h and h["step"] <= r["epoch"]*(SHAPE[r["arm"]][0]*SHAPE[r["arm"]][1]//8))
    return key, r, bad, inputs, data, recipe, G


def boot(x, seed=20261217, reps=10000):
    rng = np.random.Generator(np.random.PCG64(seed))
    q = np.concatenate([x[rng.integers(0, len(x), size=(min(128, reps-i), len(x)))].mean(1) for i in range(0, reps, 128)])*100
    return float(x.mean()*100), *map(float, np.quantile(q, [.025, .975]))


def main():
    files = [f for d in DRAWS for f in sorted((C1/"rows").glob(f"a11_c1_det_{MODEL}_math_{d}_*/*/row.json"))]
    with Pool(2) as p: got = p.map(one, files, chunksize=1)
    rows = {k: r for k, r, *_ in got}; bad = [b for g in got for b in g[2]]
    if len({g[3] for g in got}) != 1: bad.append("question sets, code version or model revision differ between runs")
    if len({g[5] for g in got if g[5]}) != 1: bad.append("training recipe differs between runs")
    used = {}
    for (d, a, *_), g in zip([g[0] for g in got], got):
        if g[4]: used.setdefault((d, "L and R" if a in "LR" else a), set()).add(g[4])
    if any(len(v) != 1 for v in used.values()) or len({next(iter(v)) for v in used.values()}) != 3*len(DRAWS): bad.append("data files are not one per draw and allocation")
    val = {k: r["val_correct"] for k, r in rows.items()}; ids = sorted(next(iter(rows.values()))["greedy"])
    with zipfile.ZipFile(C1/f"evidence/base_{MODEL}_math.zip") as z: base_val = sum(bool(x["correct"]) for x in lines(z.read("validation/scores/labels.jsonl")))
    # added rates: the first draw decides; rule E drops the lower one when the untuned model is at least as good on validation
    finals = {(a, lr): val[ALL[0], a, lr, e] for a, e in FINAL.items() for lr in GRID}; rule_e = base_val >= max(finals.values()); extra = {}
    for a in FINAL:
        top = min(GRID, key=lambda lr: (-finals[a, lr], lr)); extra[a] = {GRID[0]: None if rule_e else LOW, GRID[-1]: HIGH}.get(top)
    rates = {a: [*GRID, *([extra[a]] if extra[a] else [])] for a in FINAL}
    grid_ok = {(d, a, lr, e) for d in DRAWS for a in FINAL for lr in rates[a] for e in ((2, 4, 8, 16) if a == "R" else (2,))} == set(rows)
    pick = {}
    for d in DRAWS:
        for a, e in FINAL.items(): pick[d, a] = min(((d, a, lr, e) for lr in rates[a]), key=lambda k: (-val[k], k[2]))
        pick[d, "R*"] = min(((d, "R", lr, e) for lr in rates["R"] for e in (2, 4, 8, 16)), key=lambda k: (-val[k], k[3], k[2]))
        pick[d, "R@2"] = (*pick[d, "R"][:3], 2)
    shared = {}
    for a, e in FINAL.items():
        lr = min(rates[a], key=lambda x: (-sum(val[d, a, x, e] for d in DRAWS), x)); shared.update({(d, a): (d, a, lr, e) for d in DRAWS})
    vec = {k: np.array([r["greedy"][i] for i in ids], float) for k, r in rows.items()}

    def contrast(hi, lo, table=pick):
        each = [vec[table.get((d, hi), hi if isinstance(hi, tuple) else None) if not isinstance(hi, tuple) else (d, *hi)]-vec[table[d, lo] if not isinstance(lo, tuple) else (d, *lo)] for d in DRAWS]
        m, a, b = boot(sum(each)/len(each)); signs = {np.sign(x.mean()) for x in each}
        kind = "clear" if signs in ({1.}, {-1.}) and abs(m) >= 3 and (a > 0 or b < 0) else "equivalent" if -3 < a and b < 3 else "indeterminate"
        return dict(pooled=[m, a, b], kind=kind, each=[float(100*x.mean()) for x in each])

    pairs = (("P", "R"), ("P", "L"), ("L", "R"), ("K8", "R"), ("P", "K8"), ("L", "R*"), ("P", "R*"), ("L", "R@2"))
    own = {f"{a}_minus_{b}": contrast(a, b) for a, b in pairs}
    one_rate = {f"{a}_minus_{b}": contrast(a, b, shared) for a, b in pairs[:5]}
    at = {f"{a}-{b} at {lr:g}": contrast((a, lr, FINAL[a]), (b, lr, FINAL[b])) for lr in GRID for a, b in (("P", "R"), ("L", "R"), ("P", "L"), ("K8", "R"))}
    acc = {a: [float(100*vec[pick[d, a]].mean()) for d in DRAWS] for a in (*FINAL, "R*")}
    published = C1/f"analysis/math_{MODEL}/ANALYSIS.json"; compared = None
    if DRAWS == ALL and published.is_file():
        block = load(published)["blocks"]["math"][MODEL]; worst, same, n = 0., True, 0
        for mine, theirs in ((own, block["primary"]["greedy"]["contrasts"]), (one_rate, block["shared_rate"]["greedy"]["contrasts"])):
            for k, c in mine.items():
                if "pooled" in theirs.get(k, {}):
                    p = theirs[k]["pooled"]; n += 1; same &= p["classification"] == c["kind"]
                    worst = max(worst, *(abs(x-y) for x, y in zip(c["pooled"], (p["delta_pp"], p["lower95_pp"], p["upper95_pp"]))))
        s = block["primary"]["selection"]
        compared = dict(contrasts=n, same_classes=same, largest_difference_pp=worst, same_selection=all(s[a][str(d)]["lr"] == k[2] and s[a][str(d)]["epoch"] == k[3] for (d, a), k in pick.items() if a in s))
    # losses on the 512 training solutions, from the Note 1 rows
    loss = {}
    for f in (C1/"note1/rows").glob(f"a11_c1_det_{MODEL}_math_*.json"):
        for r in load(f)["rows"]: loss[r["draw"], r["arm"], r["lr"], r["epoch"]] = r["m1"]["train"]["loss_sum"]/r["m1"]["train"]["target_tokens"]
    G = {g[0]: g[6] for g in got}; T = {k: float(100*v.mean()) for k, v in vec.items()}; N = {}
    for d in DRAWS:
        R = [(np.log(G[k]), T[k]) for k in rows if k[0] == d and k[1] == "R" and k[2] in GRID]; x, y = map(np.array, zip(*R))
        u = np.unique(np.round(x, 6)); w = np.array([y[np.abs(x-g) < 1e-5].mean() for g in u]); steps = np.mean([T[d, "R", lr, 2] for lr in GRID])
        same = [k for k in rows if k[0] == d and k[1] in "LR"]; top = max(same, key=lambda k: T[k])
        N[d] = dict(a=T[d, "R", 3e-7, 16]-T[d, "L", 3e-6, 2], b=[(T[d, "L", lr, 2], float(np.interp(np.log(G[d, "L", lr, 2]), u, w)), float(steps)) for lr in (1e-6, 3e-6)],
                    c=T[d, "P", 1e-6, 2]-T[d, "R", 1e-6, 16], f=T[d, "R", 3e-7, 16]-T[d, "L", 3e-7, 2], g=dict(best=list(top[1:]), test=T[top], train_loss=loss.get(top)))
    spread = {a: max(v)-min(v) for a, v in acc.items() if a != "R*"}; P = lambda k: own[k]["pooled"][0]
    pred = {"N-d (this student)": P("P_minus_R") < 3, "N-e (this student)": own["L_minus_R"]["kind"] == "equivalent",
            "N-h (this student)": [at["P-R at 3e-07"]["kind"] == "equivalent", at["K8-R at 3e-07"]["kind"] == "equivalent"], "C1-n (this student)": max(spread.values()) < 2}
    if MODEL == "llama_instruct":
        pred |= {"C1-f": all(own[k]["kind"] == "clear" and P(k) > 0 for k in ("P_minus_R", "L_minus_R")), "C1-g": own["P_minus_L"]["kind"] == "equivalent", "C1-h": P("L_minus_R*") < 3}
    else:
        low = {a: sum(pick[d, a][2] == min(rates[a]) for d in DRAWS) for a in FINAL}
        pred |= {"C1-i": sum(n >= 2 for n in low.values()) >= 3, "C1-j": max(x for a in FINAL for x in acc[a]) < 51.92, "C1-k": own["L_minus_R"]["kind"] == "clear" and P("L_minus_R") > 0,
                 "C1-l": P("P_minus_R") >= 3 and own["P_minus_R"]["pooled"][1] > 0}
    out = dict(model=MODEL, draws=DRAWS, complete=DRAWS == ALL, checkpoints=len(rows), problems=bad, grid_ok=grid_ok, untuned_validation=base_val, rule_e_applies=rule_e, added_rate=extra,
               chosen={f"{a} {d}": [*k[2:], val[k]] for (d, a), k in pick.items()}, accuracy=acc, mean_accuracy={a: float(np.mean(v)) for a, v in acc.items()}, spread=spread,
               own_rate=own, one_rate_per_allocation=dict(rates={a: shared[DRAWS[0], a][2] for a in FINAL}, **one_rate), same_rate=at, published_report=compared, addendum_14_by_draw=N, predictions=pred,
               passed=bool(grid_ok and not bad and (compared is None or compared["same_classes"] and compared["same_selection"] and compared["largest_difference_pp"] < 1e-9)))
    OUT.write_text(json.dumps(out, indent=1, default=float)+"\n")
    short = lambda t: {k: [*(round(x, 2) for x in c["pooled"]), c["kind"], [round(x, 2) for x in c["each"]]] for k, c in t.items()}
    print(json.dumps({k: v for k, v in out.items() if k not in ("own_rate", "one_rate_per_allocation", "same_rate", "addendum_14_by_draw")}, default=float))
    for name, t in (("own rate", own), ("one rate", one_rate), ("same rate", at)):
        for k, v in short(t).items(): print(name, k, v)
    for d, v in N.items(): print(d, json.dumps(v, default=float))


if __name__ == "__main__":
    main()
