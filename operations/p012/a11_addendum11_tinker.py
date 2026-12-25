"""Addendum 11 T1 L/R, T5 and T4. Only explicit run commands open paid sessions."""
from __future__ import annotations

import argparse
import datetime as dt
from decimal import Decimal
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from experiments.p012 import a11_addendum9 as c1, a11_addendum9_t12 as t, scoring, tinker_lora as old
from experiments.p012.evaluation import sha256_file
from experiments.p012.training_config import grid_dose

PROTOCOL = "27effac9ae6d74ac5d65e482621fa743a0519352"
SCIENCE = "322530b920dafd1dacf8fce74f4a214431a2033d"
VERDICT = "36f8c56cfc46acee0d1c3e04748445e2227b0bea"
DEADLINE = dt.datetime(2027,1,4,tzinfo=ZoneInfo("America/Los_Angeles"))
RUNS = t.PRIVATE / "a11/addendum11/runs"
M4, M9 = t.M4, "Qwen/Qwen3.5-9B"
ORIGINAL = {M4:t.RATES[M4], M9:0.00047297908091376354}
LOWER = (1.635e-4,4.905e-5)
OLD_SHA = "3360ca269fe2962638d041ef678720ce6a8276dfd794f08ea9776e50197d96a4"
T12_PLAN = "76b9fa6d7a25172ee211d206f5c1b90fb7b6698a169d0b2aa189010205af9047"
T12_CHECKS = "808a5bed886663917abc8b014c5c1de29bcfe2833cf53b1c7b19ef7c8f2fd44c"
GSM = {M4:dict(L="998ad956100765b4ef145b7fa51085d6443b30377f3bd1446fadf40ead651fdb",
               P="b13a0f04a201c2ff68c0d6c5db46617cf4c1d344ae80b7a67f363e202cca0a33",
               R="21b2a9ee5616ed64290cbb085100c22cd72b5d2db169fc67efa6bd1d22b09fc3"),
       M9:dict(L="dd19bcebb69aa0f1319703f0c76256c437b2a950d739fb04002110b6f92342f6",
               P="a1b763779bb7cf0597031d5bca7cda62bee59cb53cecf5f3fd21bfad5a43ce47",
               R="21c582f831cd81073da09fb8833309d564d8eea0d2a05ec35c64ca850415c502")}


class Stop(Exception):
    """Errors safe to display without SDK request contents."""


def require(ok, message):
    if not ok:
        raise Stop(message)


def plan():
    jobs = []
    for kind in ("long","concise"):
        for seed in (17,29):
            for cell in ("L","R"):
                req = t.request("T1",kind,cell,seed)
                jobs.append(dict(run_id=req["run_id"], block="T1", model=M4, task="math",
                    kind=kind, cell=cell, seed=seed, learning_rate=ORIGINAL[M4]))
    for size, model in ((4,M4),(9,M9)):
        for cell in "LPR":
            jobs.append(dict(run_id=f"a11_11_t5_{size}b_gsm8k_{cell.lower()}_s29", block="T5", model=model,
                task="gsm8k", kind="main", cell=cell, seed=29, learning_rate=ORIGINAL[model]))
    for task in ("math","gsm8k"):
        for lr, tag in zip(LOWER,("1635em7","4905em8"),strict=True):
            for cell in "LPR":
                jobs.append(dict(run_id=f"a11_11_t4_4b_{task}_{cell.lower()}_lr{tag}_s17", block="T4",
                    model=M4,task=task,kind="main",cell=cell,seed=17,learning_rate=lr))
    return jobs


def schedule(run_id):
    matches = [r for r in plan() if r["run_id"] == run_id]
    require(len(matches)==1, "Unregistered Addendum 11 job")
    return matches[0]


def reference(job):
    model, cell, task = job["model"], job["cell"], job["task"]
    if task == "math":
        return t.prior_path(cell,job["seed"])
    size = 4 if model == M4 else 9
    folder = t.REPORT/f"tinker_lora_qwen3_5_{size}b_gsm8k_{cell.lower()}_s17_v1"
    return t.checked(folder/"evidence.zip",GSM[model][cell])


def verify_sources():
    t.checked(Path(old.__file__),OLD_SHA)
    t.checked(Path(scoring.__file__),"2183b0a13c55456a8c74b68f851dd1b01710904d33096ea57c6ce8c03eae74ed")
    t.checked(Path(scoring.__file__).with_name("evaluation.py"),"f5b2e34643a10b025f0e5b0035def7b6a6d7195654a6c360b6500940df21e53a")
    t.checked(Path(scoring.__file__).parent/"vendor/li_math.py","97aa6491d6470e5a6470d978a3d02170b9971074d6320781290750e1247ec324")
    require({k:version(k) for k in t.VERSIONS}==t.VERSIONS and version("math-verify")=="0.8.0",
            "Use the pinned Tinker environment")


def binding(job):
    """Bind datasets, unmodified optimizer and evaluation to a reviewed archive."""
    require(job == schedule(job["run_id"]), "Grid substitution")
    model, cell, task, seed = (job[k] for k in ("model","cell","task","seed"))
    path = reference(job)
    with ZipFile(path) as z:
        train, ev = [json.loads(z.read(s+"/REQUEST.json")) for s in ("training","evaluation")]
        train_tokens = json.loads(z.read("training/USAGE.json"))["training_input_tokens"]
        sampled = json.loads(z.read("evaluation/USAGE.json"))["sampling"]
        for stage, req in (("training",train),("evaluation",ev)):
            require(json.loads(z.read(stage+"/VERSIONS.json")) == t.VERSIONS and
                    (req["model"],req["asset"],req["rank"],req["learning_rate"],req["cookbook_commit"],
                     req["seed"],req["sampling_concurrency"]) ==
                    (model,train["asset"],32,ORIGINAL[model],t.COOKBOOK,seed if task=="math" else 17,32),
                    "Reference LoRA recipe changed")
    require(train["cell"]==cell and train["dose"]==grid_dose(cell) and ev["n"]==1 and
            ev["evaluation"]["task"]==task, "Reference dose or task changed")
    dataset = train["dataset"]
    tests = {"greedy":ev["evaluation"]}
    forecast = dict(train=train_tokens, prefill=sampled["prefill_tokens_uncached_upper"],
                    sample=sampled["completion_tokens"])
    if job["block"] == "T1":
        frozen = t.read(t.checked(t.REVIEW/"T12_REQUESTS.json",T12_PLAN))
        spec = t.request("T1",job["kind"],cell,seed)
        require(cell in ("L","R") and spec in frozen["training"] and spec["dataset"]["status"]=="frozen_prefix"
                and spec["post"]["evaluation"]==tests["greedy"], "T1 must use the reviewed 512 rows")
        dataset = spec["dataset"]
        checked = t.read(t.checked(t.REVIEW/"T12_CHECKS.json",T12_CHECKS))
        lengths = checked["renderer"][model]["training"][job["kind"]]["sequence_tokens"]
        forecast["train"] = (lengths["total"]-lengths["count"])*train["dose"]["epochs"]
        # Upper endpoints of the two response length ranges in the T packet review.
        forecast["sample"] = 5000 * (1000 if job["kind"]=="long" else 520)
    if job["block"] == "T4":
        hold = t.read(t.checked(c1.DATA,c1.DATA_SHA))["tasks"][task]["holdout500"]
        tests["holdout500"] = dict(task=task, path=str(t.PRIVATE/f"a11/addendum9/data/{task}/holdout500.jsonl"),
                                  sha256=hold["sha256"])
        n = 5000 if task=="math" else 1319
        for key in ("prefill","sample"):
            forecast[key] += math.ceil(forecast[key]*500/n)
    for k, spec in {"train":dataset, **tests}.items():
        rows = old.read_rows(spec)
        n = {"train":train["dose"]["distinct_rows"], "greedy":5000 if task=="math" else 1319, "holdout500":500}[k]
        require(len(rows)==len({r["parent_id" if k=="train" else "id"] for r in rows})==n, "Incomplete data")
    return dict(job=job, dataset=dataset, evaluations=tests, asset=train["asset"], forecast_tokens=forecast,
                reference_sha256=sha256_file(path), accepted_review_commit=VERDICT if job["block"]=="T1"
                else train["accepted_review_commit"])


def cost(tokens, prices):
    total = Decimal(0)
    for key in ("train","prefill","sample"):
        rate = Decimal(str(prices[key]))
        require(rate.is_finite() and rate>0 and type(tokens[key]) is int and tokens[key]>=0, "Invalid rate or tokens")
        total += rate*tokens[key]
    return total/1_000_000


def common(bound, prices, forecast):
    job = bound["job"]
    return dict(job,asset=bound["asset"],rank=32,source_sha256=OLD_SHA,cookbook_commit=t.COOKBOOK,
        prices_per_million={k:float(prices[k]) for k in ("train","prefill","sample")}, sampling_concurrency=32,
        accepted_review_commit=bound["accepted_review_commit"], prediction_commit=PROTOCOL, authority=PROTOCOL,
        code_commit=SCIENCE, reference_sha256=bound["reference_sha256"], track="tinker_lora",
        exploratory=True, excluded_from_H0_H3=True, cookbook_learning_rate=ORIGINAL[job["model"]],
        forecast=dict(admitted=True,forecast_usd=str(forecast),margin=1.5,cap_usd=280))


def invoke(req, folder):
    """T4 varies the optimizer rate only. Keep the original tokenizer LR consistency check."""
    if req["block"] != "T4":
        return old.run(req, folder)
    require(req["learning_rate"] in LOWER and req["model"]==M4,"Unregistered T4 schedule")
    # The reviewed loader compares the request LR with the cookbook default even
    # though tokenization is independent of it. Supply the original LR only to
    # that check. The training loop receives the registered lower rate unchanged.
    loader = old.load_renderer
    def load_original_renderer(request):
        return loader(dict(request, learning_rate=ORIGINAL[M4]))
    try:
        old.load_renderer = load_original_renderer
        return old.run(req,folder)
    finally:
        old.load_renderer = loader


def verify_training(req, folder, expected):
    require(t.read(folder/"COMPLETE.json")["success"] and t.read(folder/"REQUEST.json")==req and
            t.read(folder/"VERSIONS.json")==t.VERSIONS, "Incomplete training")
    dose = grid_dose(req["cell"])
    order = [i for e in range(dose["epochs"]) for i in old.epoch_order(dose["distinct_rows"],req["seed"],e)]
    steps = dose["expected_updates"]
    losses = t.jsonl(folder/"train_loss.jsonl")
    require(t.read(folder/"ROW_ORDER.json")==order and len(losses)==steps and all(
        r["step"]==i+1 and r["row_indices"]==order[i*8:(i+1)*8] and r["target_tokens"]>0 and
        math.isfinite(r["loss"]) and r["learning_rate"]==old.cosine_lr(req["learning_rate"],i,steps)
        for i,r in enumerate(losses)), "Training trace differs from registered schedule")
    actual = t.read(folder/"USAGE.json")["training_input_tokens"]
    require(actual==expected and t.read(folder/"STATE.json")["path"] and t.read(folder/"SAMPLER.json")["path"],
            "Token count or retained adapter mismatch")
    return actual


def score(req, folder):
    gen = folder/"generation"
    meta = t.read(gen/"MANIFEST.json")
    require(t.read(folder/"COMPLETE.json")["success"] and t.read(folder/"REQUEST.json")==req and
            t.read(folder/"VERSIONS.json")==t.VERSIONS and meta["renderer"]==old.RENDERER and
            all(meta["config"][k]==v for k,v in dict(t.eval_config(req["seed"]), task=req["task"]).items()),
            "Generation configuration drift")
    totals = t.read(folder/"USAGE.json")["sampling"]
    sampled = prefill = 0
    with (gen/"raw.jsonl").open() as stream:
        for i,(source,line) in enumerate(zip(old.read_rows(req["evaluation"]),stream,strict=True)):
            raw = json.loads(line)
            require(raw["sampling_seed"]==req["seed"]+i and source["id"]==raw["id"] and raw["draw"]==0,
                    "Evaluation order or sampling seed changed")
            sampled += len(raw["token_ids"])
            prefill += len(raw["prompt_token_ids"])
    require((prefill,sampled)==(totals["prefill_tokens_uncached_upper"],totals["completion_tokens"]),
            "Sampling usage mismatch")
    summary = scoring.score_generation(Path(req["evaluation"]["path"]),gen,folder/"scores")
    return dict(questions=summary["questions"],accuracy=summary["accuracy"],prefill=prefill,sample=sampled,
                labels_sha256=sha256_file(folder/"scores/labels.jsonl"),raw_sha256=sha256_file(gen/"raw.jsonl"))


def run(run_id):
    from operations.p012 import a11_addendum11_ledger as ledger
    verify_sources()
    job = schedule(run_id)
    bound = binding(job)
    root = RUNS/run_id
    require(not root.exists(), "Existing run. Reconcile before any resubmission")
    require(dt.datetime.now(dt.timezone.utc)<DEADLINE, "New launches closed")
    rates = ledger.prices(job["model"])
    forecast = cost(bound["forecast_tokens"],rates)
    if not ledger.reserve(run_id,forecast):
        return dict(run_id=run_id,admitted=False)
    root.mkdir(parents=True,exist_ok=False,mode=0o700)
    os.environ["P012_CODE_COMMIT"] = SCIENCE
    base = common(bound,rates,forecast)
    train = dict(base,mode="train",dataset=bound["dataset"],dose=grid_dose(job["cell"]))
    old.write_json(root/"ADMISSION.json",dict(protocol=PROTOCOL,job=job,forecast_usd=str(forecast),
        tokens=bound["forecast_tokens"],source_sha256=sha256_file(Path(__file__))))
    print(json.dumps(dict(run_id=run_id,admitted=True,forecast_usd=str(forecast))),flush=True)
    invoke(train,root/"training")
    amount = verify_training(train,root/"training",bound["forecast_tokens"]["train"])
    sampler = t.read(root/"training/SAMPLER.json")["path"]
    tokens = dict(train=amount,prefill=0,sample=0)
    evaluations = {}
    for name,spec in bound["evaluations"].items():
        req = dict(base,mode="generate",n=1,run_id=run_id+"_"+name,evaluation=spec,sampler_path=sampler)
        print(json.dumps(dict(run_id=run_id,phase=name)),flush=True)
        invoke(req,root/name)
        evaluations[name] = score(req,root/name)
        for k in ("prefill","sample"):
            tokens[k] += evaluations[name][k]
    actual = cost(tokens,rates)
    result = dict(run_id=run_id,admitted=True,upper_usd=str(actual),tokens=tokens,evaluations=evaluations)
    old.write_json(root/"RESULT.json",result)
    ledger.settle(run_id,actual)
    old.write_json(root/"COMPLETE.json",dict(success=True,result_sha256=sha256_file(root/"RESULT.json")))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("plan","check","run"))
    cli.add_argument("run_id",nargs="?")
    args = cli.parse_args()
    os.umask(0o077)
    if args.action=="plan":
        return plan()
    if args.action=="check":
        verify_sources()
        jobs = [schedule(args.run_id)] if args.run_id else plan()
        return [dict(job,forecast_tokens=binding(job)["forecast_tokens"]) for job in jobs]
    return run(args.run_id)


if __name__=="__main__":
    try:
        print(json.dumps(main()),flush=True)
    except Exception as exc:
        raise SystemExit("Stopped. "+(str(exc) if isinstance(exc,Stop) else type(exc).__name__)) from None
