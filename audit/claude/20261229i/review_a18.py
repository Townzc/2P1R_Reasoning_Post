"""Independent count of the Addendum 18 runs from their public files.  The published analysis code is not imported.

    python -B review_a18.py CHECKOUT OUTPUT.json          (torch for the registered shuffles, numpy for the intervals)

Per run: file hashes, registered request and reviewed release, row order and learning rate of all updates, right answers, stops, tokens
and cost from the rows, interruptions, and the loss of pass 16 against pass 2.  When both runs are there: L minus R on each of
the three sets of problems and pooled with equal weights, each with a paired interval, and the frozen predictions G-a to G-e.
"""
import hashlib, json, math, sys
from decimal import Decimal as D
from pathlib import Path
import numpy as np, torch

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; NEW, PACKET, T8, T4, S2 = (ROOT/f"amendment11_addendum{x}" for x in ("18_results_v1", "18_review_v1", "15_results_v1", "11_results_v1", "17_results_v2"))
load = lambda f: json.loads(f.read_bytes()); rows = lambda f: [json.loads(x) for x in f.read_text().splitlines()]; sha = lambda b: hashlib.sha256(b).hexdigest()
RELEASE, PRICE, START = "9959e9d458fd80200f4720c5299344c9e6b72d50", dict(train=D("0.737"), prefill=D("0.10"), sample=D("0.50")), D("285.482324823")
cost = lambda t: sum(PRICE[k]*v for k, v in t.items())/1000000
registered = load(PACKET/"REQUESTS.json"); registered = {r["run_id"]: r for r in (registered if isinstance(registered, list) else registered["requests"])}
out, wrong, right, paid = {}, [], {}, START
for run in ("a11_18_t8_4b_gsm8k_r_d20261204_s17", "a11_18_t8_4b_gsm8k_l_d20261204_s17"):
    f = NEW/run
    if not (f/"RESULT.json").is_file(): continue
    want = lambda ok, what: ok or wrong.append(f"{run}: {what}")
    z, q, g, h, t, a = load(f/"RESULT.json"), load(f/"REQUEST.json"), load(f/"GATE.json"), load(f/"RECOVERY.json"), rows(f/"TRAIN.jsonl"), rows(f/"greedy.jsonl")
    want(all(sha((f/k).read_bytes()) == v for k, v in z["files_sha256"].items()) and set(z["files_sha256"]) == {p.name for p in f.iterdir()}-{"RESULT.json"}, "file hashes")
    want(q == registered[run], "registered request"); want(g["release"] == RELEASE and g["run_id"] == run and D(g["cap_usd"]) == 288 and g == z["gate"], "reviewed release")
    n = q["dose"]["expected_updates"]; seq = [i for e in range(q["dose"]["epochs"]) for i in torch.randperm(512, generator=torch.Generator().manual_seed(q["seed"]+e)).tolist()]
    want(len(t) == n and all(x["step"] == i+1 and x["row_indices"] == seq[8*i:8*i+8] and x["target_tokens"] > 0 and math.isfinite(x["loss"]) and
                             math.isclose(x["learning_rate"], q["learning_rate"]*(1+math.cos(math.pi*i/n))/2, rel_tol=1e-12) for i, x in enumerate(t)), "order or rate of the updates")
    want(len(a) == 1319 and all(x["position"] == i+1 and x["seed"] == 17+i and 0 <= x["output_tokens"] <= 4096 for i, x in enumerate(a)), "answer rows")
    e = z["evaluations"]["greedy"]; want([sum(x[k] for x in a) for k in ("correct", "normal", "boxed")] == [e["correct"], e["normal"], e["boxed"]], "counts")
    used = dict(train=sum(x["input_tokens"] for x in t), prefill=sum(x["prompt_tokens"] for x in a), sample=sum(x["output_tokens"] for x in a)); b = z["accounting"]
    want(z["usage"] == used == h["effective_tokens"], "tokens"); extra = cost(h["extra_tokens"]); paid += cost(used)+extra
    want(cost(used)+extra == D(b["upper_usd"]) == D(z["total_with_interruptions_usd"]) and D(b["settled_after_usd"]) == paid <= 288, "cost or ledger")
    w = lambda p: math.fsum(x["loss"]*x["target_tokens"] for x in t[64*p-64:64*p])/sum(x["target_tokens"] for x in t[64*p-64:64*p])
    right[run.split("_")[5]] = np.array([x["correct"] for x in a], int)
    out[run] = dict(rate=q["learning_rate"], correct=e["correct"], pct=round(100*e["correct"]/1319, 2), stopped=e["normal"], sessions=len(h["attempts"]), errors=len(h["errors"]), usd=str(cost(used)+extra), of_which_wasted=str(extra), ledger=str(paid),
                    loss={f"pass {p}": round(w(p), 4) for p in sorted({1, 2, q["dose"]["epochs"]})}, **({"pass 16 / pass 2": round(w(16)/w(2), 4)} if n == 1024 else {}))
    if n == 1024: ratio = w(16)/w(2)
own = {}
for arm in "rl":
    for seed in (17, 29):
        c = [p for p in (*T8.glob(f"a11_1*_t8_4b_gsm8k_{arm}_*_s{seed}"), *T4.glob(f"a11_11_t4_4b_gsm8k_{arm}_*_s{seed}")) if (p/"greedy.jsonl").is_file()]
        lr = {"r": 4.905e-6, "l": 1.635e-4}[arm]; hit = [p for p in c if math.isclose(load(p/"REQUEST.json")["learning_rate"], lr)]
        if len(hit) == 1: own[arm, seed] = np.array([x["correct"] for x in rows(hit[0]/"greedy.jsonl")], int)
        else: wrong.append(f"first set: {len(hit)} runs for {arm} seed {seed}")
second = {arm: np.array([x["correct"] for x in rows(S2/f"a11_17_t8_4b_gsm8k_{arm}_d20261203_s17"/"greedy.jsonl")], int) for arm in "rl"}
summary = {f"first set, {k[0].upper()}, seed {k[1]}": f"{int(v.sum())} right, {100*v.mean():.2f}%" for k, v in own.items()} | {f"second set, {k.upper()}": f"{int(v.sum())} right, {100*v.mean():.2f}%" for k, v in second.items()}
if len(right) == 2 and len(own) == 4:
    idx = np.random.Generator(np.random.PCG64(20261217)).integers(0, 1319, (10000, 1319)); a = own["l", 17]-own["r", 17]+own["l", 29]-own["r", 29]; b, c = second["l"]-second["r"], right["l"]-right["r"]; panels = {}
    for k, v, m in (("first set", a, 2), ("second set", b, 1), ("third set", c, 1), ("all three", a+2*b+2*c, 6)):
        lo, hi = np.quantile(v[idx].sum(1)*100/(m*1319), [.025, .975]); panels[k] = dict(L_minus_R=round(float(100*v.sum()/(m*1319)), 2), interval=[round(float(lo), 2), round(float(hi), 2)], equivalent=bool(lo > -3 and hi < 3), lower=float(lo))
    summary |= {k: {x: y for x, y in v.items() if x != "lower"} for k, v in panels.items()}
    summary["mean accuracy over the three sets"] = {k.upper(): round(float(100*((own[k, 17].mean()+own[k, 29].mean())/2+second[k].mean()+right[k].mean())/3), 2) for k in "lr"}
    summary["predictions"] = {"G-a (R does not memorize)": bool(ratio >= .5), "G-b (third set within 3 points)": bool(abs(100*c.mean()) < 3), "G-c (third set equivalent)": panels["third set"]["equivalent"], "G-d (three sets equivalent)": panels["all three"]["equivalent"], "G-e (interval of the three sets above zero)": panels["all three"]["lower"] > 0}
Path(sys.argv[2]).write_text(json.dumps(dict(runs=out, summary=summary, wrong=wrong), indent=1)+"\n"); print(Path(sys.argv[2]).read_text())
