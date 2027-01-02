"""Independent count of the Note 1 measurements that were made next to C1.  The published analysis code is not imported.

    python -B review_note1.py CHECKOUT OUTPUT.json          (numpy)
Every archive: token counts and losses summed again row by row (M1), answers counted again for the three prompts of the untuned students (M2)
and for the one sampled answer per MATH question (M3), sampling seeds, question sets, and the published row.  Then the seven frozen predictions,
with the criteria taken from the text in PREDICTIONS.json, and every number of ANALYSIS.json that they rest on.
"""
import hashlib, json, math, sys, zipfile
from pathlib import Path
import numpy as np

ROOT, OUT = Path(sys.argv[1]), Path(sys.argv[2]); R = ROOT/"reports/p012_20261111/amendment11_addendum9_results_v1"; N = R/"note1"
DRAWS, LAST = (20261203, 20261204, 20261205), dict(L=2, P=2, K8=2, R=16); LI, QI = "llama_instruct", "qwen_instruct"; SETTINGS = [(t, m) for t in ("gsm8k", "math") for m in (LI, QI)]
load = lambda p: json.loads(Path(p).read_bytes()); sha = lambda b: hashlib.sha256(b).hexdigest(); lines = lambda b: [json.loads(x) for x in b.splitlines()]; bad, M1, M2, M3, same = [], {}, {}, {}, {}


def total(rows, n, what):
    if len(rows) != n or [x["index"] for x in rows] != list(range(n)): bad.append(what+": rows")
    return dict(target_tokens=sum(x["target_tokens"] for x in rows), correct=sum(x["correct"] for x in rows), loss_sum=math.fsum(x["loss_sum"] for x in rows))


files = sorted((N/"evidence").glob("*.zip"))
for f in files:
    with zipfile.ZipFile(f) as z: m = {n: z.read(n) for n in z.namelist()}
    b, pub, name = load(N/"bindings"/(f.stem+".json")), json.loads(m["rows.json"]), f.stem; want = lambda ok, what: ok or bad.append(f"{name}: {what}")
    want(b["zip_sha256"] == sha(f.read_bytes()) and b["members_sha256"] == {k: sha(v) for k, v in m.items()} and m["rows.json"] == (N/"rows"/(name+".json")).read_bytes(), "hashes")
    man = json.loads(m["m1/MANIFEST.json"]); want((man["mode"], man["train_on_prompt"], man["packing"], man["dtype"], man["seed"]) == ("forward", False, False, "bfloat16", 17), "settings of the forward pass")
    for r in pub["rows"]:
        k = (r["task"], r["model"], r["draw"], r["arm"], r["lr"], r["epoch"]); g = f"{r['task']}_{r['draw']}"
        tr, he = (lines(m[f"m1/{x}.jsonl"]) for x in (g, r["task"]+"_held")); mine = dict(train=total(tr, 512, name), held=total(he, 500, name))
        for s in mine: want((mine[s]["target_tokens"], mine[s]["correct"]) == (r["m1"][s]["target_tokens"], r["m1"][s]["correct"]) and math.isclose(mine[s]["loss_sum"], r["m1"][s]["loss_sum"], rel_tol=1e-9), s+" totals")
        for s, rows in (("train", tr), ("held", he)):                                                      # every model of a family is measured on the same tokens
            key = (r["task"], r["model"], r["draw"] if s == "train" else 0, s); h = sha("".join(x["labels_sha256"]+x["input_ids_sha256"] for x in rows).encode()); want(same.setdefault(key, h) == h, s+" tokens")
        want(r.get("weights_sha256") == r.get("original_weights_sha256"), "weights"); want(k not in M1, "measured twice"); M1[k] = mine
        if "m3" in r:
            a = lines(m["m3/answers.jsonl"]); want([x["id"] for x in a] == [f"math/test/{i:04d}" for i in range(5000)] and [x["seed"] for x in a] == list(range(20261203, 20266203)) and r["m3"] == {x["id"]: int(x["correct"]) for x in a}, "sampled answers")
            want(json.loads(m["m3/binding.json"])["temperature"] == .7 and r["lr"] == 3e-6 and r["epoch"] == LAST[r["arm"]], "sampling settings"); M3[r["model"], r["draw"], r["arm"]] = np.array([x["correct"] for x in a], float)
    for r in pub["m2_rows"]:
        v = {p: sum(x["correct"] for x in lines(m[f"m2/{q}/answers.jsonl"])) for p, q in (("li_release_math", "b"), ("custom", "c"))}; t = lines(m["m2/test/answers.jsonl"])
        with zipfile.ZipFile(R/f"evidence/base_{r['model']}_{r['task']}.zip") as z: v["omi2"] = sum(x["correct"] for x in lines(z.read("validation/scores/labels.jsonl")))
        best = max(("omi2", "li_release_math", "custom"), key=lambda p: v[p]); want(v == r["validation"] and best == r["selected"] and len(t) == dict(math=5000, gsm8k=1319)[r["task"]] and sum(x["correct"] for x in t) == r["test_correct"], "prompt comparison")
        want(json.loads(m["m2/test/binding.json"])["prompt"] == dict(omi2="a", li_release_math="b", custom="c")[best], "prompt on the test set"); M2[r["task"], r["model"]] = dict(validation=v, selected=best, test=100*sum(x["correct"] for x in t)/len(t))
pool = lambda t, m, a, e, s, lr=3e-6: [sum(M1[t, m, d, a, lr, e][s][k] for d in DRAWS) for k in ("correct", "target_tokens")]; rate = lambda *k: (lambda v: 100*v[0]/v[1])(pool(*k))
acc = {f"{t} {m}": dict(L_train=rate(t, m, "L", 2, "train"), R_pass_8_train=rate(t, m, "R", 8, "train"), L_held=rate(t, m, "L", 2, "held"), R_pass_16_held=rate(t, m, "R", 16, "held")) for t, m in SETTINGS}


def boot(x, seed=20261217, reps=10000):
    rng = np.random.Generator(np.random.PCG64(seed)); q = np.concatenate([x[rng.integers(0, len(x), size=(min(128, reps-i), len(x)))].mean(1) for i in range(0, reps, 128)])*100
    return [float(x.mean()*100), *map(float, np.quantile(q, [.025, .975]))]


sampled = {m: {f"{a}-{b}": boot(sum(M3[m, d, a]-M3[m, d, b] for d in DRAWS)/3) for a, b in (("L", "R"), ("P", "R"), ("P", "L"), ("K8", "R"))} for m in (LI, QI)}; mean = {m: {a: 100*float(np.mean([M3[m, d, a].mean() for d in DRAWS])) for a in LAST} for m in (LI, QI)}
val = {}                                                                                                    # own rate of L, as in C1, for the comparison with the untuned student
for f in (R/"rows").glob("a11_c1_det_*_l_lr*/2/row.json"): r = load(f); val[r["task"], r["model"], r["draw"], r["lr"]] = (r["val_correct"], 100*sum(r["greedy"].values())/len(r["greedy"]))
L = {(t, m): float(np.mean([val[min((k for k in val if k[:3] == (t, m, d)), key=lambda k: (-val[k][0], k[3]))][1] for d in DRAWS])) for t, m in SETTINGS}
for k in M2: M2[k]["L minus untuned"] = L[k]-M2[k]["test"]
g = sampled[LI]; pred = {"N1-a": all(v["L_train"] >= 85 for v in acc.values()), "N1-b": all(v["R_pass_8_train"] >= 97 for v in acc.values()), "N1-c": all(v["R_pass_16_held"] < v["L_held"] for v in acc.values()),
                         "N2-a": M2["math", LI]["test"] >= 25, "N2-b": M2["math", LI]["L minus untuned"] >= 3, "N3-a": g["L-R"][0] >= 3 and (g["L-R"][1] > 0 or g["L-R"][2] < 0), "N3-b": -3 <= g["P-L"][0] <= 3}
a = load(N/"ANALYSIS.json"); worst = 0.
for x in a["m1"]["by_draw"]:
    v = M1.get((x["task"], x["model"], x["draw"], x["arm"], x["lr"], x["epoch"]))
    if v is None or any((v[s]["target_tokens"], v[s]["correct"]) != (x[s]["target_tokens"], x[s]["correct"]) for s in v): bad.append("published analysis: M1")
for x in a["m2"]["settings"]: worst = max(worst, abs(x["test_accuracy_pct"]-M2[x["task"], x["model"]]["test"]), abs(x["primary_L"]["minus_untuned_pp"]-M2[x["task"], x["model"]]["L minus untuned"]))
for m in sampled:
    for k, v in sampled[m].items():
        p = a["m3"]["by_model"][m]["contrasts"][k.replace("-", "_minus_")]["pooled"]; worst = max(worst, *(abs(x-y) for x, y in zip(v, (p["delta_pp"], p["lower95_pp"], p["upper95_pp"]))))
if a["predictions"] != pred or len(a["m1"]["by_draw"]) != len(M1): bad.append("published analysis: predictions or number of measurements")
out = dict(archives=len(files), token_measurements=len(M1), sampled_runs=len(M3), problems=bad, token_accuracy_at_3e6=acc, untuned={f"{t} {m}": M2[t, m] for t, m in M2}, sampled_MATH_at_3e6=dict(mean=mean, differences=sampled), predictions={k: bool(v) for k, v in pred.items()}, largest_difference_from_published=worst)
OUT.write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
