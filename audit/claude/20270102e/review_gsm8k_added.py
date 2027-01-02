"""Independent review of the twelve GSM8K runs added by Addendum 14: R at 3e-7 and L at 5e-6, two students, three draws.

    python -B review_gsm8k_added.py CHECKOUT OUTPUT.json          (numpy; the published analysis code is not imported)
1. Every added checkpoint, from its own archive: recipe, data, versions and question sets equal the C1 run of the same allocation and
   draw except for the rate; learning rates step by step; first loss; validation, greedy and sampled labels counted again.
2. Rates are chosen again on the wider grid and every contrast is computed again (paired bootstrap over questions).
3. The frozen predictions B-a to B-f (Addendum 14) and E-a to E-e (20261228d).
Runs that are still missing are listed.  Nothing is scored before all thirty checkpoints are there.
"""
import hashlib, json, sys, zipfile
from math import cos, isclose, pi
from pathlib import Path
import numpy as np

ROOT, OUT = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"20261228d"))
import clock_exponent as clock

P = ROOT/"reports/p012_20261111"; C1, NEW = P/"amendment11_addendum9_results_v1", P/"amendment11_addendum14_results_v1"
LI, QI, DRAWS, LAST = "llama_instruct", "qwen_instruct", (20261203, 20261204, 20261205), dict(L=2, P=2, K8=2, R=16)
GRID = {(m, a): (1e-6, 3e-6, 1e-5) for m in (LI, QI) for a in LAST}
GRID |= {(m, "K8"): (3e-7, 1e-6, 3e-6, 1e-5) for m in (LI, QI)} | {(m, "R"): (3e-7, 1e-6, 3e-6, 1e-5) for m in (LI, QI)}
GRID |= {(LI, "L"): (1e-6, 3e-6, 5e-6, 1e-5), (QI, "L"): (1e-6, 3e-6, 5e-6, 1e-5, 3e-5)}
ADDED, TWIN = dict(R=3e-7, L=5e-6), dict(R=1e-6, L=3e-6)
load = lambda p: json.loads(Path(p).read_bytes()); sha = lambda b: hashlib.sha256(b).hexdigest(); bad = []
tag = lambda v: f"{v:.0e}".replace("e-", "em")


def read(f):
    with zipfile.ZipFile(f) as z: return {n: z.read(n) for n in z.namelist() if not n.endswith("raw.jsonl")}


def count(files, stage):
    total, n = {}, 0
    for line in files[stage+"/scores/labels.jsonl"].splitlines(): x = json.loads(line); total[x["id"]] = total.get(x["id"], 0)+int(x["correct"]); n += 1
    return total, n


def same(new, old, name):
    a, b = (json.loads(f["training/MANIFEST.json"]) for f in (new, old)); free = {"learning_rate"}
    for k in ("dataset", "dose", "llamafactory_commit", "model", "versions", "deterministic_torch", "deterministic_cudnn", "deterministic_env", "length_report", "launcher_sha256"):
        if a[k] != b[k]: bad.append(f"{name}: training {k}")
    if {k: v for k, v in a["config"].items() if k not in free} != {k: v for k, v in b["config"].items() if k not in free}: bad.append(f"{name}: training settings")
    for s in ("validation", "greedy", "sampled"):
        k = s+"/generation/MANIFEST.json"
        if k in new and k in old:
            a, b = json.loads(new[k]), json.loads(old[k]); drop = {"model", "training_run_id", "checkpoint_manifest_sha256"}
            if {k: v for k, v in a["config"].items() if k not in drop} != {k: v for k, v in b["config"].items() if k not in drop}: bad.append(f"{name}: {s} settings")
            for q in ("input_sha256", "input_rows", "versions", "chat_template_sha256", "seed_rule", "stop_token_ids"):
                if a[q] != b[q]: bad.append(f"{name}: {s} {q}")


def boot(x, seed=20261217, reps=10000):
    rng = np.random.Generator(np.random.PCG64(seed))
    q = np.concatenate([x[rng.integers(0, len(x), size=(min(128, reps-i), len(x)))].mean(1) for i in range(0, reps, 128)])*100
    return float(x.mean()*100), *map(float, np.quantile(q, [.025, .975]))


registered = load(P/"amendment11_addendum14_review_v1/C1_GSM.json"); rows, log = {}, {}
for f in (C1/"rows").glob("a11_c1_det_*_gsm8k_*/*/row.json"):
    b = f.read_bytes(); r = json.loads(b); k = (r["model"], r["draw"], r["arm"], r["lr"], r["epoch"]); x = registered["/".join(map(str, k))]
    if sha(b) != x["row_sha256"] or r["val_correct"] != x["val_correct"]: bad.append(f"{k}: C1 row changed since the registration")
    rows[k] = r
if len(rows) != len(registered) != 0: bad.append("C1 rows missing")

missing = []
for m in (LI, QI):
    for d in DRAWS:
        for lr in (1e-6, 3e-6):                                                                                   # two higher rates of R, for the clock
            with zipfile.ZipFile(C1/f"evidence/a11_c1_det_{m}_gsm8k_{d}_r_lr{tag(lr)}_s17_v1.zip") as z: h = json.loads(z.read("training/checkpoint/trainer_state.json"))["log_history"]
            log[m, d, lr] = tuple(np.array([x[k] for x in h if "loss" in x]) for k in ("learning_rate", "loss"))
        for arm, lr in ADDED.items():
            for e in ((2, 4, 8, 16) if arm == "R" else (2,)):
                step = "" if e == LAST[arm] else f"_step{64*e}"; base = f"{m}_gsm8k_{d}_{arm.lower()}_lr"; found = sorted((NEW/"evidence").glob(f"a11_a14_{base}{tag(lr)}_s17_v[12]{step}.zip"))+sorted((NEW/"evidence").glob(f"a11_a14_{base}{tag(lr)}_s17_v[12]{step}_retry.zip"))
                if len(found) != 1:
                    missing.append(f"{m} {d} {arm} {e}") if not found else bad.append(f"{m} {d} {arm} {e}: {len(found)} archives")
                    continue
                name, files = found[0].stem, read(found[0]); r = json.loads(files["row.json"]); old = read(C1/f"evidence/a11_c1_det_{base}{tag(TWIN[arm])}_s17_v1{step}.zip")
                want = lambda ok, what: ok or bad.append(f"{name}: {what}")
                want((r["model"], r["task"], r["draw"], r["arm"], r["lr"], r["epoch"]) == (m, "gsm8k", d, arm, lr, e), "coordinates"); same(files, old, name)
                v, n = count(files, "validation"); want(n == 500 and sum(v.values()) == r["val_correct"], "validation count")
                g, n = count(files, "greedy"); want(n == 1319 and g == r["greedy"], "greedy labels")
                if "sampled" in r: g, n = count(files, "sampled"); want(n == 8*1319 and g == r["sampled"], "sampled labels")
                state = json.loads(files["training/checkpoint/trainer_state.json"]); h = [x for x in state["log_history"] if "loss" in x]; steps = 64*LAST[arm]
                want(len(h) == steps == state["max_steps"] and all(x["step"] == i+1 and isclose(x["learning_rate"], lr*(1+cos(pi*(i+1)/steps))/2, rel_tol=1e-9, abs_tol=1e-15) for i, x in enumerate(h)), "learning rates by step")
                want(h[0]["loss"] == [x for x in json.loads(old["training/checkpoint/trainer_state.json"])["log_history"] if "loss" in x][0]["loss"], "first loss")
                if arm == "R" and e == 16: log[m, d, lr] = tuple(np.array([x[k] for x in h]) for k in ("learning_rate", "loss"))
                rows[m, d, arm, lr, e] = r

T = {k: 100*sum(r["greedy"].values())/1319 for k, r in rows.items()}; val = {k: r["val_correct"] for k, r in rows.items()}
new = [dict(model=k[0], draw=k[1], arm=k[2], lr=k[3], passes=k[4], validation=val[k], test=round(T[k], 2)) for k in sorted(rows) if k[2] in ADDED and k[3] == ADDED[k[2]]]
for x in new: print(x["model"], x["draw"], f"{x['arm']:2s} {x['lr']:.0e} pass {x['passes']:2d}  validation {x['validation']}  test {x['test']:.2f}")
left = lambda k: float(log[k][1][-64:].mean()/log[k][1][64:128].mean()); share = {f"{m} {d}": round(left((m, d, 3e-7)), 3) for m in (LI, QI) for d in DRAWS if (m, d, 3e-7) in log}
out = dict(checkpoints=len(new), missing=missing, problems=bad, rows=new, loss_left_3e7=share)
if not missing:
    ids = sorted(next(iter(rows.values()))["greedy"]); want = {(m, d, a, lr, e) for (m, a), g in GRID.items() for d in DRAWS for lr in g for e in ((2, 4, 8, 16) if a == "R" else (2,))}
    if set(rows) != want or any(sorted(r["greedy"]) != ids for r in rows.values()): bad.append("grid or question sets")
    pick = {}
    for m in (LI, QI):
        for d in DRAWS:
            for a, e in LAST.items(): pick[m, d, a] = min(((m, d, a, lr, e) for lr in GRID[m, a]), key=lambda k: (-val[k], k[3]))
            pick[m, d, "R*"] = min(((m, d, "R", lr, e) for lr in GRID[m, "R"] for e in (2, 4, 8, 16)), key=lambda k: (-val[k], k[4], k[3])); pick[m, d, "R@2"] = (*pick[m, d, "R"][:4], 2)

    def contrast(m, hi, lo, metric="greedy", table=None):
        key = lambda d, x: (m, d, *x) if isinstance(x, tuple) else pick[m, d, x]; n = 8 if metric == "sampled" else 1
        if any(metric not in rows[key(d, x)] for d in DRAWS for x in (hi, lo)): return None
        each = [np.array([rows[key(d, hi)][metric][i]-rows[key(d, lo)][metric][i] for i in ids], float)/n for d in DRAWS]; c, a, b = boot(sum(each)/3); s = {np.sign(x.mean()) for x in each}
        return dict(pooled=[c, a, b], kind="clear" if s in ({1.}, {-1.}) and abs(c) >= 3 and (a > 0 or b < 0) else "equivalent" if -3 < a and b < 3 else "indeterminate", each=[float(100*x.mean()) for x in each])

    pairs = (("P", "R"), ("L", "R"), ("P", "L"), ("K8", "R"), ("P", "K8"), ("L", "R*"), ("P", "R*"), ("L", "R@2"))
    own = {m: {s: {f"{a}_minus_{b}": c for a, b in pairs if (c := contrast(m, a, b, s))} for s in ("greedy", "sampled")} for m in (LI, QI)}
    fixed = {m: {lr: {f"{a}_minus_R": contrast(m, (a, lr, 2), ("R", lr, 16)) for a in "P L K8".split() if lr in GRID[m, a]} for lr in (3e-7, 1e-6, 3e-6, 1e-5)} for m in (LI, QI)}
    gap = {f"{m} {d}": T[m, d, "R", 3e-7, 16]-T[m, d, "L", 3e-6, 2] for m in (LI, QI) for d in DRAWS}; g = lambda m, k: own[m]["greedy"][k]
    proj = {x["run"]: x["projected"]["0.9"]["test_accuracy"] for x in load(Path(__file__).resolve().parent.parent/"20261228d/PROJECTION_GSM8K_3E7.json")["frozen"]}
    off = {k: round(T[m, d, "R", 3e-7, 16]-proj[k], 2) for m, s in ((LI, "Llama"), (QI, "Qwen")) for d in DRAWS for k in [f"gsm8k/{s}/{d}"]}
    a_low = {f"{m} {d}": [clock.fit(log[m, d, 1e-6], log[m, d, 3e-7])[0], clock.fit(log[m, d, 3e-6], log[m, d, 1e-6])[0]] for m in (LI, QI) for d in DRAWS}
    S = {m: [left((m, d, 3e-7)) for d in DRAWS] for m in (LI, QI)}; winners = {f"{m} {d}": pick[m, d, "R"][3] for m in (LI, QI) for d in DRAWS}
    pred = {"B-a": sum(v == 3e-7 for v in winners.values()) >= 4, "B-b": sum(abs(x) < 2.5 for x in gap.values()) >= 5, "B-c": all(g(m, "P_minus_R")["kind"] == "clear" and g(m, "P_minus_R")["pooled"][0] > 0 for m in (LI, QI)),
            "B-d": all(g(m, "L_minus_R")["kind"] != "clear" for m in (LI, QI)), "B-e": abs(g(QI, "L_minus_R*")["pooled"][0]) <= 1.5, "B-f": all(fixed[m][3e-7]["K8_minus_R"]["kind"] == "equivalent" for m in (LI, QI)),
            "E-a": all(.58 <= x <= .74 for x in S[QI]), "E-b": all(x >= .5 for x in S[LI]), "E-c": float(np.mean([abs(x) for x in off.values()])) < 1.5, "E-d": all(x > y for x, y in a_low.values()), "E-e": sum(.75 <= x <= 1 for x, _ in a_low.values()) >= 5}
    acc = {m: {a: [T[pick[m, d, a]] for d in DRAWS] for a in (*LAST, "R*")} for m in (LI, QI)}; compared = None
    for f in NEW.rglob("*.json"):
        doc = load(f) if "ANALYSIS" in f.name.upper() or "RESULT" in f.name.upper() else {}; doc = doc if "blocks" in doc or not isinstance(doc.get("gsm8k"), dict) else doc["gsm8k"] | dict(decisions=doc["decisions"])
        if isinstance(doc, dict) and set(doc.get("blocks", {})) == {LI, QI}:
            worst, kinds, n = 0., True, 0
            for m in (LI, QI):
                for s in ("greedy", "sampled"):
                    for k, c in own[m][s].items():
                        q = doc["blocks"][m][s]["contrasts"].get(k, {}).get("pooled")
                        if q: n += 1; kinds &= q["classification"] == c["kind"]; worst = max(worst, *(abs(x-y) for x, y in zip(c["pooled"], (q["delta_pp"], q["lower95_pp"], q["upper95_pp"]))))
            compared = dict(file=f.name, contrasts=n, same_classes=kinds, largest_difference_pp=worst, same_predictions=all(pred[k] == v for k, v in doc.get("decisions", {}).items() if k in pred),
                            same_selection=all(doc["blocks"][m]["selection"][a][str(d)]["lr"] == pick[m, d, a][3] and doc["blocks"][m]["selection"][a][str(d)]["epoch"] == pick[m, d, a][4] for m, d, a in pick))
    out |= dict(chosen={f"{m} {a} {d}": [*pick[m, d, a][3:], val[pick[m, d, a]]] for m, d, a in pick}, accuracy={m: {a: [round(x, 2) for x in v] for a, v in t.items()} for m, t in acc.items()}, mean_accuracy={m: {a: round(float(np.mean(v)), 2) for a, v in t.items()} for m, t in acc.items()}, own_rate=own, same_rate={m: {f"{lr:.0e}": c for lr, c in t.items()} for m, t in fixed.items()},
                R_3e7_minus_L_3e6=gap, projection_error=off, exponent_low_then_high=a_low, predictions={k: bool(v) for k, v in pred.items()}, published=compared)
    for m in (LI, QI):
        print(m, json.dumps(out["mean_accuracy"][m]), json.dumps(out["accuracy"][m]))
        for s in own[m]: [print(" own rate", s, k, *(f"{x:.2f}" for x in c["pooled"]), c["kind"], [round(x, 2) for x in c["each"]]) for k, c in own[m][s].items()]
        for lr, t in fixed[m].items(): [print(f" at {lr:.0e}", k, *(f"{x:.2f}" for x in c["pooled"]), c["kind"]) for k, c in t.items()]
    for k in ("chosen", "R_3e7_minus_L_3e6", "projection_error", "exponent_low_then_high", "predictions", "published"): print(k, json.dumps(out[k]))
OUT.write_text(json.dumps(out, indent=1, default=float)+"\n"); print(len(new), "of 30 checkpoints; loss left at 3e-7", share, "; problems:", bad, "; missing:", missing)
