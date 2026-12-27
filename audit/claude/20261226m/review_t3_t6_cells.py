"""Recount all published T3 and T6 cells from their public rows, without the runner's own checks.

    python -B review_t3_t6_cells.py CHECKOUT OUTPUT.json          (needs torch for the shuffle, numpy for intervals)
Same as 20261225l/review_t3_cells.py, plus the two low-rate P cells of packet 13, T6-f and how far each gap moves with the rate.
Learning rates are compared to a relative tolerance of 1e-12, because cos() differs in the last bit between systems.
"""
from decimal import Decimal as D
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(sys.argv[1])/"reports/p012_20261111"
load = lambda p: json.loads(Path(p).read_bytes())
rows = lambda p: [json.loads(x) for x in Path(p).read_bytes().splitlines()]
fp = lambda x: sha256((json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)+"\n").encode()).hexdigest()
DATA = ROOT/"amendment11_addendum11_t3_data_v1"
cards = load(ROOT/"amendment11_addendum11_review_v1/EVALUATION.json")["questions"]
registered = dict(load(DATA/"REQUESTS.json"))
for packet in ("amendment11_addendum12_review_v2", "amendment11_addendum13_review_v1"):
    for k, v in load(ROOT/packet/"REQUESTS.json").items():
        assert k not in registered or {**registered[k], "reservation_usd": 0} == {**v, "reservation_usd": 0}
        registered[k] = v
manifest = {k: rows(DATA/(k+".jsonl")) for k in ("concise_512", "long_512", "thinking_512", "concise_4096")}
places = [ROOT/"amendment11_addendum11_t3_results_v1", ROOT/"amendment11_addendum12_results_v1", ROOT/"amendment11_addendum13_results_v1"]
flags_at = ROOT/"amendment11_addendum11_t3_descriptive_v1"


def one(folder):
    name, bad = folder.name, []
    want = lambda ok, what: ok or bad.append(what)
    req, res, obs = load(folder/"REQUEST.json"), load(folder/"RESULT.json"), rows(folder/"OBSERVATIONS.jsonl")
    want(req == registered[name], "request")
    want([(r["uid"], r["seed"], r["prefill"], r["prefix_sha256"]) for r in obs] ==
         [(c["uid"], c["seed"], c["prefill"], c["prefix_sha256"]) for c in cards], "questions, seeds or prompts")
    want(all(r["finished"] == (r["sdk_stop"] and r["terminal"]) and (r["sdk_stop"] or r["completion_tokens"] == 16384)
             and (r["boxed"] or not r["correct"]) for r in obs), "flags")
    n = lambda k, g=obs: sum(bool(r[k]) for r in g)
    ended = [r for r in obs if r["finished"]]
    tokens = sum(r["completion_tokens"] for r in obs)
    s = res["summary"]
    want((s["correct"], s["body_correct"], s["boxed"], s["finished"], s["finished_correct"], s["output_tokens"]) ==
         (n("correct"), n("body_correct"), n("boxed"), len(ended), n("correct", ended), tokens), "counts")
    sampling = (D(sum(c["prefill"] for c in cards))*D("0.15")+D(tokens)*D("0.50"))/1_000_000
    training, loss = D(0), None
    if req["spec"]:
        spec, trace = req["spec"], rows(folder/"TRAINING.jsonl")
        items, steps, lr = manifest[spec["data_key"]], spec["expected_steps"], req["training"]["optimizer"]["lr"]
        index = [i for e in range(spec["epochs"]) for i in
                 torch.randperm(spec["n"], generator=torch.Generator().manual_seed(spec["seed"]+e)).tolist()]
        want(len(trace) == steps == len(index)//8, "number of updates")
        for i, r in enumerate(trace):
            take = [items[j] for j in index[8*i:8*i+8]]
            ok = r["step"] == i+1 and r["row_indices"] == index[8*i:8*i+8] and math.isfinite(r["loss"])
            ok &= math.isclose(r["lr"], lr*(1+math.cos(math.pi*i/steps))/2, rel_tol=1e-12, abs_tol=1e-18)
            ok &= r["tokens"] == sum(x["tokens"] for x in take) and r["target_tokens"] == sum(x["supervised_tokens"] for x in take)
            want(ok, f"update {i+1}")
        training = D(sum(r["tokens"] for r in trace))*D("0.75")/1_000_000
        per = spec["n"]//8
        loss = [round(sum(r["loss"]*r["target_tokens"] for r in trace[e*per:(e+1)*per])/sum(r["target_tokens"] for r in trace[e*per:(e+1)*per]), 4)
                for e in range(spec["epochs"])]
    want((D(res["train_uncached_upper_usd"]), D(res["sampling_uncached_upper_usd"])) == (training, sampling), "cost")
    out = dict(correct=n("correct"), finished=len(ended), accuracy_if_finished=round(100*n("correct", ended)/len(ended), 2) if ended else None,
               natural_stop=n("sdk_stop"), mean_tokens=round(tokens/1000), usd=str(training+sampling), training_usd=str(training),
               loss_by_epoch=loss, prior_paid_usd=res["admission"]["prior_paid_usd"])
    extra = flags_at/name/"FLAGS.jsonl"
    if extra.is_file():
        f = rows(extra)
        want([(r["uid"], r["completion_sha256"], r["correct"], r["sdk_stop"], r["finished"]) for r in f] ==
             [(r["uid"], r["completion_sha256"], r["correct"], r["sdk_stop"], r["finished"]) for r in obs], "descriptive flags")
        first = load(flags_at/name/"SUMMARY.json")["summary"]
        want((first["first_correct"], first["first_boxed"], first["natural"]["stopped"]) == (n("first_correct", f), n("first_boxed", f), n("sdk_stop")), "descriptive counts")
        out["first_box_correct"] = n("first_correct", f)
    out["problems"] = bad
    return out, np.array([r["correct"] for r in obs], float)


def interval(x):
    rng = np.random.Generator(np.random.PCG64(20261217))
    draws = np.concatenate([x[rng.integers(0, 1000, size=(125, 1000))].mean(1) for _ in range(80)])*100
    return [round(float(x.mean()*100), 2), *(round(float(q), 2) for q in np.quantile(draws, [.025, .975]))]


cells, bits = {}, {}
for base in places:
    for folder in sorted(base.glob("t[36]_*")) if base.is_dir() else []:
        if (folder/"RESULT.json").is_file():
            cells[folder.name], bits[folder.name] = one(folder)
pairs = {}
for block in ("t3", "t6"):
    for kind in ("concise", "long", "thinking"):
        for a, b in (("r", "l"), ("p", "l"), ("p", "r")):
            each = {s: bits[f"{block}_{kind}_{a}_s{s}"]-bits[f"{block}_{kind}_{b}_s{s}"] for s in (17, 29)
                    if f"{block}_{kind}_{a}_s{s}" in bits and f"{block}_{kind}_{b}_s{s}" in bits}
            for s, x in each.items():
                pairs[f"{block} {kind} {a.upper()}-{b.upper()} s{s}"] = interval(x)
            if len(each) == 2:
                pairs[f"{block} {kind} {a.upper()}-{b.upper()} both"] = interval((each[17]+each[29])/2)
for block in ("t3", "t6"):
    for a in "lr":
        for s in (17, 29):
            for x, y in (("long", "concise"), ("thinking", "long"), ("thinking", "concise")):
                p, q = f"{block}_{x}_{a}_s{s}", f"{block}_{y}_{a}_s{s}"
                if p in bits and q in bits:
                    pairs[f"{block} {x}-{y} {a.upper()} s{s}"] = interval(bits[p]-bits[q])
total = lambda name: sum(bits[f"{name}_s{s}"] for s in (17, 29))/2                                  # both seeds, by question
for a, b in (("p", "r"), ("p", "l"), ("r", "l")):
    pairs[f"concise {a.upper()}-{b.upper()}: default rate minus one third"] = interval(total(f"t3_concise_{a}")-total(f"t3_concise_{b}")-total(f"t6_concise_{a}")+total(f"t6_concise_{b}"))
for a in "lpr":
    pairs[f"concise {a.upper()}: one third minus default rate"] = interval(total(f"t6_concise_{a}")-total(f"t3_concise_{a}"))
net = int(sum((bits[f"t6_concise_p_s{s}"]-bits[f"t6_concise_r_s{s}"]).sum() for s in (17, 29)))
for name in bits:
    if name != "t3_untuned" and "t3_untuned" in bits:
        pairs[f"{name} - untuned"] = interval(bits[name]-bits["t3_untuned"])
out = dict(passed=not any(c["problems"] for c in cells.values()), cells=cells, T6_f=dict(net_correct=net, needed=60, holds=net >= 60), differences_in_points=pairs)
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
