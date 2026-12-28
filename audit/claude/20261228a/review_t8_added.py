"""Independent count of the eight T8 runs made with the merged version (Addendum 16) from their public files.  Only the packet, release and limit differ from 20261227a/review_t8_cells.py.

    python -B review_t8_added.py CHECKOUT OUTPUT.json          (needs torch for the registered shuffles, numpy for intervals)

Per run: file hashes, registered request and reviewed release, row order and learning rate of all updates, right answers, stops,
token counts and cost from the rows.  If the run was interrupted: the abandoned fit is a prefix of the registered one, its cost is
billed once, and no answer from it is scored.  Then validation counts of all four rates, and accuracy at the low rate against T4.
"""
import hashlib, json, math, sys
from decimal import Decimal as D
from pathlib import Path
import numpy as np, torch

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; T8, T4 = ROOT/"amendment11_addendum15_results_v1", ROOT/"amendment11_addendum11_results_v1"
load = lambda f: json.loads(f.read_bytes()); rows = lambda f: [json.loads(x) for x in f.read_text().splitlines()]; sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
SPEC = {r["run_id"]: r for r in load(ROOT/"amendment11_addendum16_review_v1/REQUESTS.json")}
RELEASE, PRICE, N = "327ef10039d08947fcbb508e04b90a3195db8ea2", dict(train=D("0.737"), prefill=D("0.10"), sample=D("0.50")), dict(gsm8k=1319, math=5000)
TAG = {1.635e-5: None, 4.905e-5: "lr4905em8", 1.635e-4: "lr1635em7", 4.905e-4: "prior"}
cost = lambda **k: sum(PRICE[a]*b for a, b in k.items())/1000000
out, wrong = {}, []


def order(n, passes, seed): return [i for e in range(passes) for i in torch.randperm(n, generator=torch.Generator().manual_seed(seed+e)).tolist()]


def trace(what, t, spec, seq):
    d = spec["dose"]; base = t[0]["learning_rate"]
    want(what, all(x["step"] == i+1 and x["row_indices"] == seq[8*i:8*i+8] and x["target_tokens"] > 0 and math.isfinite(x["loss"]) and
                   math.isclose(x["learning_rate"], base*(1+math.cos(math.pi*i/d["expected_updates"]))/2, rel_tol=1e-12) for i, x in enumerate(t)), "order or rate of the updates")
    return base


def want(run, ok, what):
    if not ok: wrong.append(f"{run}: {what}")


def paired(a, b):
    d = np.array(a, float)-np.array(b, float); g = np.random.Generator(np.random.PCG64(20261217)); n = len(d)
    lo, hi = np.quantile([d[g.integers(0, n, n)].mean()*100 for _ in range(10000)], [.025, .975]); return dict(delta_pp=round(100*d.mean(), 2), interval=[round(lo, 2), round(hi, 2)])


for f in sorted(x for x in T8.glob("a11_1*/RESULT.json") if x.parent.name in SPEC and load(x.parent/"GATE.json")["release"] == RELEASE):
    f, run = f.parent, f.parent.name; z, q, g, spec = load(f/"RESULT.json"), load(f/"REQUEST.json"), load(f/"GATE.json"), SPEC[run]; d = spec["dose"]
    want(run, all(sha(f/k) == v for k, v in z["files_sha256"].items()), "file hashes")
    want(run, {k: v for k, v in q.items() if k != "learning_rate"} == {k: v for k, v in spec.items() if k != "learning_rate"} and q["learning_rate"] in spec["allowed_rates"], "registered request")
    want(run, g["release"] == RELEASE and g["cap_usd"] == 288 and g["run_id"] == run, "reviewed release")
    t = rows(f/"TRAIN.jsonl"); seq = order(d["distinct_rows"], d["epochs"], q["seed"]); want(run, len(t) == d["expected_updates"] == (128 if q["cell"] == "L" else 1024) and len(seq) == 8*len(t), "number of updates")
    want(run, trace(run, t, spec, seq) == q["learning_rate"], "rate in the log"); used = dict(train=spec["forecast_tokens"]["train"], prefill=0, sample=0); ends = {}
    for k in spec["evaluations"]:
        x = rows(f/(k+".jsonl")); e = z["evaluations"][k]; n = N[q["task"]] if k == "greedy" else 500
        want(run, len(x) == n and all(r["position"] == i+1 and r["seed"] == q["seed"]+i and 0 <= r["output_tokens"] <= 4096 for i, r in enumerate(x)), k+" rows")
        want(run, (sum(r["correct"] for r in x), sum(r["normal"] for r in x), sum(r["boxed"] for r in x)) == (e["correct"], e["normal"], e["boxed"]), k+" counts")
        used["prefill"] += sum(r["prompt_tokens"] for r in x); used["sample"] += sum(r["output_tokens"] for r in x); ends[k] = dict(correct=e["correct"], of=n, pct=round(100*e["correct"]/n, 2), stopped=e["normal"], mean_tokens=round(e["mean_output_tokens"], 1))
    b = z["accounting"]; want(run, z["usage"] == used and cost(**used) == D(b["upper_usd"]) and D(b["reserved_usd"]) == D("1.5")*D(b["forecast_usd"]) and D(b["prior_paid_usd"])+D(b["prior_reserved_usd"])+D(b["reserved_usd"]) <= b["cap_usd"], "tokens or cost")
    w = lambda a: math.fsum(r["loss"]*r["target_tokens"] for r in a)/sum(r["target_tokens"] for r in a)
    out[run] = dict(rate=q["learning_rate"], seed=q["seed"], **ends, last_pass_loss=round(w(t[-(len(t)//d["epochs"]):]), 4), usd=str(D(b["upper_usd"])))
    if (f/"RECOVERY.json").is_file():
        h = load(f/"RECOVERY.json"); lost = D(0); steps = []
        for k in h["attempts"]:
            if k["action"] == "retrain":
                v = rows(f/f"VOID_TRAIN_{k['attempt']}.jsonl"); s = k["fault"]["summary"]; trace(run, v, spec, seq); same = sum(x["target_tokens"] == y["target_tokens"] for x, y in zip(v, t))
                want(run, len(v) == s["returned"] and same == len(v) and cost(train=s["trace_tokens"]) == D(k["ledger"]["discarded_usd"]), "abandoned fit"); steps.append(dict(repeated_after=len(v), largest_loss_gap=round(max(abs(x["loss"]-y["loss"]) for x, y in zip(v, t)), 4)))
            if k["action"] == "resample":
                s = k["fault"]["summary"]; want(run, cost(**s["tokens"]) == D(k["ledger"]["discarded_usd"]), "abandoned answers"); steps.append(dict(panel_repeated=k["fault"]["phase"], answers_received=s["received"], calls=s["submitted"]))
            if k["action"] == "restore": want(run, D(k["ledger"]["discarded_usd"]) == 0 and k["fault"]["summary"]["optimizer"] == len(t) and k["fault"]["summary"]["save_after_optimizer"], "restored state"); steps.append(dict(restored="final state"))
            lost += D(k["ledger"]["discarded_usd"])
        want(run, sha(f/"RECOVERY.json") == z["recovery_sha256"] and lost == D(h["discarded_usd"]) and lost+D(b["upper_usd"]) == D(z["total_with_interruptions_usd"]), "interruption record"); out[run].update(recovered=steps, abandoned_usd=str(lost), patch=h["revision"])

choice = {}
for task in N:
    for arm in "RPL":
        c = {}
        for lr, tag in TAG.items():
            p = T8/f"a11_15_t8_4b_{task}_{arm.lower()}_low_s17" if tag is None else T4/f"a11_11_t4_4b_{task}_{arm.lower()}_{tag}_s17"
            if (p/"holdout500.jsonl").is_file(): c[f"{lr:g}"] = sum(r["correct"] for r in rows(p/"holdout500.jsonl"))
        choice[f"{task} {arm}"] = c
low = {}
for task in N:
    for arm in "RP":
        p = T8/f"a11_15_t8_4b_{task}_{arm.lower()}_low_s17/greedy.jsonl"
        if p.is_file():
            x = [r["correct"] for r in rows(p)]
            for tag in ("lr4905em8", "lr1635em7"): low[f"{task} {arm}: low rate minus {tag}"] = paired(x, [r["correct"] for r in rows(T4/f"a11_11_t4_4b_{task}_{arm.lower()}_{tag}_s17/greedy.jsonl")])
Path(sys.argv[2]).write_text(json.dumps(dict(runs=out, validation_of_500=choice, seed_17=low, wrong=wrong), indent=1)+"\n"); print(Path(sys.argv[2]).read_text())
