"""Independent count of the local Qwen3.5-4B pair on GSM8K from its public files.  The published analysis code is not imported.

    python -B review_gsm4b_local.py CHECKOUT OUTPUT.json          (torch for the registered shuffles, numpy for the interval)
1. Training: order of the problems, learning rate and supervised tokens of every update; mean training loss by pass.
2. Export checks (MERGE.json): kept share of the update per group, and the loss of the separate against the reloaded weights.
3. Answers: counts, paired difference L minus R with an interval over questions, and the four frozen predictions LP-a to LP-d.
4. Release, hours and hashes of the records.  One pair, described on its own and not pooled with the Tinker sets.
"""
import hashlib, json, math, sys
from pathlib import Path
import numpy as np, torch

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; NEW, PACKET = ROOT/"amendment11_gsm4b_local_results_v1", ROOT/"amendment11_gsm4b_local_review_v2"
RELEASE, RATE, STEPS, N = "e39b4d9e2", dict(R=4.905e-6, L=1.635e-4), dict(R=1024, L=128), 1319
load = lambda f: json.loads(f.read_bytes()); rows = lambda f: [json.loads(x) for x in f.read_bytes().splitlines()]; sha = lambda b: hashlib.sha256(b).hexdigest()
enc = lambda x: (json.dumps(x, sort_keys=True, separators=(",", ":"))+"\n").encode(); wrong, out, right, loss, prompts = [], {}, {}, {}, {}
want = lambda ok, what: ok or wrong.append(what)
seq = [i for e in range(16) for i in torch.randperm(512, generator=torch.Generator().manual_seed(17+e)).tolist()]; batches = [seq[8*i:8*i+8] for i in range(1024)]
want(sha(enc(batches)) == load(PACKET/"INPUTS.json")["fields_sha256"]["batches"], "registered order of the problems")
for arm in "RL":
    t, a, m, b = rows(NEW/arm/"TRAIN.jsonl"), rows(NEW/arm/"GREEDY.jsonl"), load(NEW/arm/"MERGE.json"), load(NEW/arm/"BINDINGS.json"); n = STEPS[arm]
    want(len(t) == n and all(x["step"] == i+1 and math.isclose(x["lr"], RATE[arm]*(1+math.cos(math.pi*i/n))/2, rel_tol=1e-12) and x["order_sha256"] == sha(enc(batches[i])) and math.isfinite(x["loss"]) and math.isfinite(x["grad_norm"]) for i, x in enumerate(t)), f"{arm}: updates")
    per = [t[i:i+64] for i in range(0, n, 64)]; want(all(sum(x["targets"] for x in p) == 80401 for p in per), f"{arm}: supervised tokens per pass")
    loss[arm] = [math.fsum(x["loss"]*x["targets"] for x in p)/80401 for p in per]
    want(len(a) == N and all(x["position"] == i+1 and x["seed"] == 17+i for i, x in enumerate(a)) and sum(x["prompt_tokens"] for x in a) == 126917, f"{arm}: answer rows")
    k = m["retention"]; share = {g: k[g]["dot"]/k[g]["squared_norm"] for g in ("attn", "mlp", "unembed")}; share["overall"] = sum(k[g]["dot"] for g in share)/sum(k[g]["squared_norm"] for g in share)
    nll = {s: m["losses"][s]["nll_sum"]/80401 for s in ("separate", "reloaded")}
    want(m["arm"] == arm and m["rounding"] == "stochastic_bf16" and m["seed"] == 20261204 and [k[g]["matrices"] for g in ("attn", "mlp", "unembed", "overall")] == [104, 96, 1, 201] and all(.98 <= v <= 1.02 for v in share.values()) and abs(nll["separate"]-nll["reloaded"]) <= .01, f"{arm}: export checks")
    want(b["train_sha256"] == sha((NEW/arm/"TRAIN.jsonl").read_bytes()) and b["merge_sha256"] == sha((NEW/arm/"MERGE.json").read_bytes()), f"{arm}: hashes")
    right[arm] = np.array([x["correct"] for x in a], int); prompts[arm] = [x["prompt_sha256"] for x in a]
    out[arm] = dict(rate=RATE[arm], updates=n, correct=int(right[arm].sum()), pct=round(100*float(right[arm].mean()), 2), stopped=sum(x["normal"] for x in a), answered=sum(x["boxed"] for x in a), tokens=sum(x["output_tokens"] for x in a),
                    loss={f"pass {p}": round(loss[arm][p-1], 4) for p in (1, 2, 4, 8, 16) if p <= len(loss[arm])}, kept={g: round(v, 4) for g, v in share.items()}, loss_separate_and_reloaded=[round(v, 4) for v in nll.values()])
want(prompts["L"] == prompts["R"], "questions differ between the runs")
d = right["L"]-right["R"]; idx = np.random.Generator(np.random.PCG64(20261217)).integers(0, N, (10000, N)); q = np.quantile(d[idx].mean(1)*100, [.025, .975]); ratio = loss["R"][15]/loss["R"][1]; l, r = (int(right[k].sum()) for k in "LR")
out["L minus R"] = dict(points=round(100*float(d.mean()), 2), interval=[round(float(x), 2) for x in q], only_L=int((d == 1).sum()), only_R=int((d == -1).sum())); out["R, loss of pass 16 / pass 2"] = round(ratio, 4)
out["predictions"] = {"LP-a (R does not memorize)": ratio >= .5, "LP-b (within 3 points)": abs(l-r)*100 < 3*N, "LP-c (L 87-94%, R 86-93%)": 87*N <= 100*l <= 94*N and 86*N <= 100*r <= 93*N, "LP-d (L above R)": l > r}
x, e = load(NEW/"ANALYSIS.json"), load(NEW/"EXECUTION.json"); p = x["paired_L_minus_R"]
want([x["scores"][k]["correct"] for k in "LR"] == [l, r] and abs(p["delta_pp"]-100*float(d.mean())) < 1e-9 and abs(p["lower95_pp"]-q[0]) < .2 and abs(p["upper95_pp"]-q[1]) < .2 and [x["predictions"][f"LP-{k}"] for k in "abcd"] == list(out["predictions"].values()), "published analysis")
want(e["release"].startswith(RELEASE) and not x["pooled"] and x["descriptive_only"], "release or labels")
out["hours"] = {k: v for k, v in e["accounting"].items() if "hours" in k}; out["published interval"] = [round(p["lower95_pp"], 2), round(p["upper95_pp"], 2)]; out["wrong"] = wrong
Path(sys.argv[2]).write_text(json.dumps(out, indent=1, default=lambda v: v.item())+"\n"); print(Path(sys.argv[2]).read_text())
