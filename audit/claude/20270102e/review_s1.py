"""Independent count of the twelve S1 runs of Addendum 10: 16 to 128 problems for sixteen passes at 1e-5, against the old two-pass runs.

    python -B review_s1.py CHECKOUT OUTPUT.json          (numpy; the published analysis code is not imported)
Per run, from its archive: registered request, settings, data hash, learning rates step by step, first loss, test questions and labels
(right, and whether an answer could be extracted).  The old runs come from the frozen label strings, after their hash is checked and the
strings are counted again in the old archives.  Then the frozen predictions S1-a to S1-e.  One seed, so only trends are read.
"""
import hashlib, json, sys, zipfile
from math import cos, isclose, pi
from pathlib import Path
import numpy as np

ROOT, OUT = Path(sys.argv[1]), Path(sys.argv[2]); P = ROOT/"reports/p012_20261111"; NEW, PACKET = P/"amendment11_addendum10_results_v1", P/"amendment11_addendum10_review_v1"
load = lambda p: json.loads(Path(p).read_bytes()); sha = lambda b: hashlib.sha256(b).hexdigest(); bad, missing = [], []
TASK, SIZES, LI = dict(llama_instruct="math", qwen_instruct="math", llama_base="gsm8k"), (16, 32, 64, 128), "llama_instruct"
requests = load(PACKET/"REQUESTS.json"); requests = [r for r in (requests if isinstance(requests, list) else requests["requests"]) if r["block"] == "S1"]
raw = (PACKET/"REFERENCES.json").read_bytes(); ref = json.loads(raw)
if sha(raw) != "ce5e188a736bd9812156bcda795689c1a154e4b6eae4140598e5aa7ec51c5c0e": bad.append("old labels changed")
cell = {}                                                                                              # (student, problems, passes): two arrays, right and extracted
for r in ref["rows"]:
    c = np.array([int(x) for x in r["labels"]]); cell[r["model"], r["n"], r["epochs"]] = c == 2, c > 0
    with zipfile.ZipFile(ROOT/r["archive"]) as z:
        g = [json.loads(x) for x in z.read("scores/labels.jsonl").splitlines()]
    if [x["id"] for x in g] != ref["ids"][r["task"]] or [bool(x["correct"]) for x in g] != list(c == 2) or [x["answer"] is not None for x in g] != list(c > 0): bad.append(f"{r['model']} {r['n']} x {r['epochs']}: old labels")
runs = []
for q in requests:
    found = sorted((NEW/"evidence").glob(q["run_id"]+"*.zip"))
    if len(found) != 1:
        missing.append(q["run_id"]) if not found else bad.append(f"{q['run_id']}: {len(found)} archives")
        continue
    want = lambda ok, what: ok or bad.append(f"{q['run_id']}: {what}")
    with zipfile.ZipFile(found[0]) as z:
        m, state, gen, r = (json.loads(z.read(k)) for k in ("training/MANIFEST.json", "training/checkpoint/trainer_state.json", "test/generation/MANIFEST.json", "row.json"))
        g = [json.loads(x) for x in z.read("test/scores/labels.jsonl").splitlines()]; text = [json.loads(x) for x in z.read("test/generation/raw.jsonl").splitlines()]
    c = gen["config"]; n = len(ref["ids"][q["task"]]); h = [x for x in state["log_history"] if "loss" in x]
    want(m["request"] == q and (q["epochs"], q["lr"], q["steps"]) == (16, 1e-5, q["n"]*2) and TASK[q["model"]] == q["task"], "registered request")
    want(len(h) == q["steps"] == state["max_steps"] and all(x["step"] == i+1 and isclose(x["learning_rate"], 1e-5*(1+cos(pi*(i+1)/q["steps"]))/2, rel_tol=1e-9, abs_tol=1e-15) for i, x in enumerate(h)), "learning rates by step")
    want(h[0]["loss"] == q["first_loss"], "first loss")
    want((c["protocol"], c["task"], c["n"], c["temperature"], c["max_tokens"], c["dtype"], gen["input_rows"]) == ("omi2", q["task"], 1, 0, 4096, "bfloat16", n), "evaluation settings")
    want([x["id"] for x in g] == ref["ids"][q["task"]] == [x["id"] for x in text], "questions")
    right, got = np.array([bool(x["correct"]) for x in g]), np.array([x["answer"] is not None for x in g]); want(not (right & ~got).any(), "right without an answer")
    want(r["greedy"] == {x["id"]: int(x["correct"]) for x in g} and r["boxed"] == {x["id"]: int(x["answer"] is not None) for x in g}, "published row")
    cell[q["model"], q["n"], 16] = right, got; loss = [x["loss"] for x in h]; k = q["n"]//8
    runs.append(dict(model=q["model"], n=q["n"], right=int(right.sum()), accuracy=100*float(right.mean()), answered=100*float(got.mean()), boxed_in_text=int(sum("\\boxed" in x["text"] for x in text)), cut_off=int(sum(x["finish_reason"] == "length" for x in text)),
                     loss_first_pass=float(np.mean(loss[:k])), loss_last_pass=float(np.mean(loss[-k:]))))
for x in runs: print(f"{x['model']:14s} N={x['n']:<4d} right {x['right']:<5d} {x['accuracy']:6.2f}%   answer given {x['answered']:6.2f}%   cut off {x['cut_off']:<5d} loss {x['loss_first_pass']:.3f} -> {x['loss_last_pass']:.3f}")


def boot(x, seed=20261217, reps=10000):
    rng = np.random.Generator(np.random.PCG64(seed)); q = np.concatenate([x[rng.integers(0, len(x), size=(min(128, reps-i), len(x)))].mean(1) for i in range(0, reps, 128)])*100
    return [round(float(v), 2) for v in (x.mean()*100, *np.quantile(q, [.025, .975]))]


out = dict(runs=runs, missing=missing, problems=bad)
if not missing:
    f = lambda *k: 100*float(cell[k][0].mean()); gain = {m: {n: f(m, n, 16)-f(m, n, 2) for n in (*SIZES, 512)} for m in TASK}
    among = lambda *k: 100*float(cell[k][0].sum()/max(1, cell[k][1].sum())); tilt = {m: (v[16]+v[32]-v[128]-v[512])/2 for m, v in gain.items()}
    more = {f"{m} {8*n} x 2 minus {n} x 16": f(m, 8*n, 2)-f(m, n, 16) for m in TASK for n in (16, 32, 64)}
    table = {m: {n: {f"{e} passes": dict(accuracy=round(f(m, n, e), 2), answered=round(100*float(cell[m, n, e][1].mean()), 2), accuracy_when_answered=round(among(m, n, e), 2)) for e in (2, 16) if (m, n, e) in cell} for n in (*SIZES, 256, 512)} for m in TASK}
    pairs = {f"{m} {n}": dict(accuracy=boot(cell[m, n, 16][0].astype(float)-cell[m, n, 2][0]), answered=boot(cell[m, n, 16][1].astype(float)-cell[m, n, 2][1])) for m in TASK for n in (*SIZES, 512)}
    pred = {"S1-a": min(gain[LI][16], gain[LI][32]) >= 3, "S1-b": gain[LI][128] < 0, "S1-c": sum(v >= 5 for v in tilt.values()) >= 2,
            "S1-d": int(cell[LI, 32, 16][1].sum())-int(cell[LI, 32, 2][1].sum()) >= 1000 and among(LI, 32, 16)-among(LI, 32, 2) <= 2, "S1-e": sum(v >= 0 for v in more.values()) >= 7}
    out |= dict(table=table, sixteen_minus_two=pairs, gain=gain, small_minus_large=tilt, more_problems=more, predictions={k: bool(v) for k, v in pred.items()}); compared = None
    for a in (NEW/"analysis").rglob("ANALYSIS.json") if (NEW/"analysis").is_dir() else ():
        doc = load(a); w = [abs(doc["blocks"]["S1"]["models"][m]["repeat_minus_two"][str(n)]["accuracy"][k]-v) for m in TASK for n in (*SIZES, 512) for k, v in zip(("delta_pp", "lower95_pp", "upper95_pp"), pairs[f"{m} {n}"]["accuracy"])]
        compared = dict(largest_difference_pp=max(w), same_predictions={k: doc["predictions"][k]["holds"] for k in pred} == out["predictions"])
    out["published"] = compared
    for m in TASK:
        for n, t in table[m].items(): print(m, n, json.dumps(t))
    for k in ("sixteen_minus_two", "gain", "small_minus_large", "more_problems", "predictions", "published"): print(k, json.dumps(out[k]))
OUT.write_text(json.dumps(out, indent=1, default=float)+"\n"); print(len(runs), "of 12 runs; problems:", bad, "; missing:", len(missing))
