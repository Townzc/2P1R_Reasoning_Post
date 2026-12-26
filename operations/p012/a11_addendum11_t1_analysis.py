"""Addendum 9 §3.5. Offline paired analysis for the two T1 training seeds."""
from __future__ import annotations

import argparse
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from experiments.p012 import a11_addendum9_t12 as t
from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_addendum9_analysis as c1

BASE = t.REPORT/"amendment11_addendum11_results_v1"
T0 = t.REPORT/"amendment11_addendum9_t0_v1"
OUTPUT = BASE/"analysis/T1"
SEEDS = (17,29)
KINDS = ("long","concise")
ARMS = ("L","P","R")


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def baseline():
    """Index the public 500-question labels using the MATH-5000 numeric question IDs."""
    path = t.REPORT/"tinker_lora_pre_math_v1/4b_evidence.zip"
    require(sha256_file(path)==t.BASE4,"Untuned archive changed")
    with ZipFile(path) as z:
        request = json.loads(z.read("baseline0/result/REQUEST.json"))
        observations = [json.loads(x) for x in z.read("baseline0/scores/labels.jsonl").splitlines()]
    require(request["model"]==t.M4 and request["seed"]==17 and request["n"]==1
            and request["evaluation"]["sha256"]==t.MATH[500][1] and len(observations)==500,
            "Incorrect untuned comparison")
    pairs = {}
    for row in observations:
        i = int(row["id"].split("/")[-1])
        require(0<=i<5000 and row["id"]==f"math/test/{i:04d}" and i not in pairs
                and type(row["correct"]) is bool,"MATH-500 question pairing changed")
        pairs[i] = int(row["correct"])
    return dict(sorted(pairs.items())), request


def cell(kind,arm,seed):
    bound = t.request("T1",kind,arm,seed)
    name = bound["run_id"]
    folder = BASE/name
    result = read(folder/"RESULT.json")
    hashes = result["files_sha256"]
    require(result["run_id"]==name and set(hashes)=={"REQUEST.json","TRAIN.jsonl","greedy.jsonl"}
            and all(sha256_file(folder/k)==v for k,v in hashes.items()),"T1 file hash mismatch")
    req = read(folder/"REQUEST.json")
    expected = read(T0/"REPORT.json")["files_sha256"][kind] if arm=="P" else t.FROZEN[kind][1]
    require(req["run_id"]==name and req["block"]=="T1" and req["kind"]==kind and not req["thinking"]
            and req["dataset_sha256"]==expected and req["reference_archive_sha256"]==bound["reference_sha256"]
            and all(req[k]==bound[k] for k in ("cell","seed","model","task","rank","dose","renderer",
                  "learning_rate","cookbook_commit","max_length","train_mlp","train_attn","train_unembed")),
            "T1 request mismatch")
    ev = req["evaluations"]["greedy"]
    require(ev["input_sha256"]==t.MATH[5000][1] and
            all(ev[k]==v for k,v in t.eval_config(seed).items()), "Incorrect T1 evaluation")
    rows = t.jsonl(folder/"greedy.jsonl")
    require(len(rows)==5000 and all(r["position"]==i+1 and r["seed"]==seed+i and
            all(type(r[k]) is bool for k in ("normal","boxed","correct")) for i,r in enumerate(rows)),
            "Missing or reordered T1 questions")
    retained = sum(x["normal"] for x in rows)
    finished_hits = sum(x["correct"] and x["normal"] for x in rows)
    hits = sum(x["correct"] for x in rows)
    stats = dict(questions=5000,correct=hits,accuracy=hits/5000,normal=retained,normal_rate=retained/5000,
                 normal_correct=finished_hits,normal_accuracy=finished_hits/retained if retained else None,
                 boxed=sum(x["boxed"] for x in rows))
    require(all(result["evaluations"]["greedy"][k]==v for k,v in stats.items()),"T1 score mismatch")
    stats.update(run_id=name,seed=seed,kind=kind,arm=arm,upper_usd=result["accounting"]["upper_usd"],
                 result_sha256=sha256_file(folder/"RESULT.json"))
    return stats,[int(x["correct"]) for x in rows]


def paired(by_seed):
    """Pair within question, average the two seeds, then resample questions."""
    import numpy as np
    require(set(by_seed)==set(SEEDS),"Two seeds required")
    values = np.asarray([by_seed[s] for s in SEEDS],dtype=np.float64)
    require(values.ndim==2 and values.shape[0]==2 and values.shape[1] in (500,5000)
            and np.isfinite(values).all() and np.max(np.abs(values))<=2
            and np.equal(values,np.trunc(values)).all(),"Invalid question differences")
    n = values.shape[1]
    per_seed = {s:int(sum(by_seed[s]))*100/n for s in SEEDS}
    rng = np.random.Generator(np.random.PCG64(20261217))
    pool = values.sum(axis=0)
    draws = np.empty(10000,dtype=np.float64)
    for start in range(0,len(draws),128):
        chunk = draws[start:start+128]
        indices = rng.integers(0,n,size=(len(chunk),n))
        chunk[:] = pool[indices].sum(axis=1)*100/(2*n)
    lo,hi = np.quantile(draws,[.025,.975],method="linear")
    total = int(pool.sum())
    obj = dict(questions=n,by_seed_pp=per_seed,delta_pp=total*100/(2*n),lower95_pp=float(lo),upper95_pp=float(hi),
               abs_delta_at_least_3pp=abs(total)*100>=3*2*n,ci_excludes_zero=bool(lo>0 or hi<0),
               draws_sha256=sha256(draws.astype("<f8").tobytes()).hexdigest())
    obj["classification"] = c1.classify(obj,per_seed.values())
    return obj


def differences(x,y):
    return [a-b for a,b in zip(x,y,strict=True)]


def predictions(contrasts,subset):
    long,short = (contrasts[k]["L_minus_R"] for k in KINDS)
    return {"T1-a":long["classification"]=="clear",
            "T1-b":contrasts["concise_minus_long_repeat_cost"]["delta_pp"]>=5,
            "T1-c":contrasts["long"]["P_minus_L"]["classification"]=="equivalent",
            "T1-d":all(subset["long"][a]["delta_pp"]>0 for a in ("L","P")),
            "T1-e":short["classification"]=="clear"}


def prompt_fingerprint(pairs):
    return sha256(json.dumps(sorted(pairs.items()),separators=(",",":")).encode()).hexdigest()


def matching_prompts(names,private):
    """The archived untuned runner predates T1. Check the actual prompt token arrays."""
    path = t.REPORT/"tinker_lora_pre_math_v1/4b_evidence.zip"
    require(sha256_file(path)==t.BASE4,"Wrong baseline archive")
    with ZipFile(path) as z:
        reference = {x["id"]:x["prompt_token_ids"] for x in
                     map(json.loads,z.read("baseline0/result/generation/raw.jsonl").splitlines())}
    require(len(reference)==500 and set(reference)=={f"math/test/{i:04d}" for i in baseline()[0]},
            "Baseline labels and prompts are not paired")
    sha = prompt_fingerprint(reference)
    evidence = {}
    for name in names:
        raw_sha = read(BASE/name/"RESULT.json")["evaluations"]["greedy"]["raw_sha256"]
        if private:
            raw = t.PRIVATE/"a11/addendum11/runs"/name/"greedy/generation/raw.jsonl"
            require(sha256_file(raw)==raw_sha,"T1 generation hash changed")
            subset = {}
            with raw.open("rb") as f:
                n = 0
                for i,row in enumerate(map(json.loads,f)):
                    require(row["id"]==f"math/test/{i:04d}","Wrong numeric evaluation order")
                    if row["id"] in reference:
                        subset[row["id"]] = row["prompt_token_ids"]
                    n += 1
            require(n==5000 and subset==reference,"Unpaired MATH-500 token arrays")
        evidence[name] = dict(raw_sha256=raw_sha,matching_prompts=500,ordered_prompt_sha256=sha)
    receipt = dict(archive_sha256=t.BASE4,sets=evidence)
    if not private:
        require(read(OUTPUT/"PROMPT_CHECKS.json")==receipt,"Mismatched private prompt check receipt")
    return receipt


def analyze(*,private=False):
    untuned,reference = baseline()
    stats,answers = [],{}
    for k in KINDS:
        for a in ARMS:
            for s in SEEDS:
                status,bits = cell(k,a,s)
                require(read(BASE/status["run_id"]/"REQUEST.json")["cookbook_commit"]==reference["cookbook_commit"],
                        "Baseline and T1 cookbook versions differ")
                answers[k,a,s] = bits
                status["math500_correct"] = sum(bits[i] for i in untuned)
                stats.append(status)
    receipt = matching_prompts([row["run_id"] for row in stats],private)
    contrasts,subset,gaps = {},{},{}
    for k in KINDS:
        contrasts[k],subset[k] = {},{}
        for left,right in (("L","R"),("P","L"),("P","R")):
            key = left+"_minus_"+right
            delta = {s:differences(answers[k,left,s],answers[k,right,s]) for s in SEEDS}
            contrasts[k][key] = paired(delta)
            if key=="L_minus_R":
                gaps[k] = delta
        for a in ARMS:
            subset[k][a] = paired({s:[answers[k,a,s][i]-u for i,u in untuned.items()] for s in SEEDS})
    contrasts["concise_minus_long_repeat_cost"] = paired(
        {s:differences(gaps["concise"][s],gaps["long"][s]) for s in SEEDS})
    return receipt,dict(review="pending",protocol=c1.PROTOCOL,block="T1",cells=stats,
                bootstrap=dict(seed=20261217,replicates=10000,unit="test question",confidence=.95,
                               order="MATH-5000 numeric ID",pooling="Within-question mean over seeds 17 and 29",
                               generator="PCG64",quantile="linear"),
                untuned=dict(archive_sha256=t.BASE4,correct=sum(untuned.values()),questions=500,
                             roster_sha256=sha256(json.dumps(list(untuned)).encode()).hexdigest()),
                contrasts=contrasts,math500_minus_untuned=subset,predictions=predictions(contrasts,subset),
                total_upper_usd=str(sum(D(x["upper_usd"]) for x in stats)))


def summary(report):
    def pct(value):
        return "undefined" if value is None else f"{100*value:.2f}%"

    def estimate(stat):
        return f"{stat['delta_pp']:+.2f} [{stat['lower95_pp']:+.2f}, {stat['upper95_pp']:+.2f}]"

    rows = ["# T1 · Qwen3.5-4B on MATH", "",
            "**Pending independent review.** Each row uses 5,000 greedy evaluations at the registered learning rate. "
            "Conditional accuracy uses that row's normal terminations. Both seeds use the same 500 baseline questions.",
            "", "| Answers | Arm | Seed | Correct | Accuracy | Normal | Normal rate | Accuracy when normal | MATH-500 correct |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for c in report["cells"]:
        rows.append(f"| [{c['kind']}](../../{c['run_id']}/RESULT.json) | {c['arm']} | {c['seed']} | "
                    f"{c['correct']} | {pct(c['accuracy'])} | {c['normal']} | {pct(c['normal_rate'])} | "
                    f"{pct(c['normal_accuracy'])} | {c['math500_correct']} |")
    rows.extend(["", "## Paired differences in percentage points", "",
                 "Within each question the two training seeds are averaged before 10,000 paired question resamples "
                 "using PCG64 with seed 20261217. Intervals cover question sampling variability conditional on the "
                 "observed seeds. A clear difference requires at least 3 points in magnitude, a 95% interval excluding zero "
                 "and agreement in sign between seeds. Equivalence requires an interval strictly inside (−3, +3).",
                 "", "| Answers | Contrast | Seed 17 | Seed 29 | Mean [95% interval] | Classification |",
                 "|---|---|---:|---:|---:|---|"])
    for k in KINDS:
        for name,stat in report["contrasts"][k].items():
            rows.append(f"| {k} | {name.replace('_minus_', ' − ')} | {stat['by_seed_pp'][17]:+.2f} | "
                        f"{stat['by_seed_pp'][29]:+.2f} | {estimate(stat)} | {stat['classification']} |")
    rows.extend(["", "The concise minus long difference in L − R is "
                 +estimate(report["contrasts"]["concise_minus_long_repeat_cost"])+" percentage points.",
                 "", "## Paired MATH-500 comparison", "",
                 f"The untuned checkpoint scored {report['untuned']['correct']}/500. "
                 "Each comparison uses exactly those question IDs and the matching OMI2 prompt token sequences. "
                 "The untuned responses are shared by both seed comparisons. "
                 "The historical runner and the T1 runner have different source hashes. "
                 "The [private prompt check receipt](PROMPT_CHECKS.json) binds all 6,000 comparisons to their raw file hashes.",
                 "", "| Answers | L − untuned | P − untuned | R − untuned |","|---|---:|---:|---:|"])
    for k in KINDS:
        rows.append("| "+k+" | "+" | ".join(estimate(report["math500_minus_untuned"][k][a]) for a in ARMS)+" |")
    rows.extend(["", "## Registered predictions", "",
                 "T1-a and T1-e test the clear-difference criterion. T1-b tests a reduction in L − R of at least "
                 "5 percentage points. T1-c tests long P − L for equivalence. T1-d requires both long L and "
                 "long P to exceed the untuned accuracy on MATH-500, averaging over the two training seeds.",
                 "", " · ".join(k+(" met" if v else " unmet") for k,v in report["predictions"].items()),
                 "", f"The 12 T1 cells cost at most USD {report['total_upper_usd']} at uncached token rates. "
                 "The T0 construction cost is separate. T2 was cancelled. "
                 "See the [analysis](ANALYSIS.json) for all counts and unrounded comparisons.", "",
                 "Reproduce offline with the following command.", "",
                 "~~~sh","python -B -m operations.p012.a11_addendum11_t1_analysis --verify","~~~",""])
    return "\n".join(rows)


def artifacts(*,private):
    receipt,report = analyze(private=private)

    def numeric(o):
        return (json.dumps(o,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()

    return {"PROMPT_CHECKS.json":numeric(receipt),"ANALYSIS.json":numeric(report),
            "README.md":summary(report).encode()}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check-private",action="store_true")
    modes.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    files = artifacts(private=args.check_private)
    if args.check_private:
        OUTPUT.mkdir(exist_ok=True,parents=True)
    for name,evidence in files.items():
        path = OUTPUT/name
        if args.check_private and not path.exists():
            with path.open("xb") as fp:
                fp.write(evidence)
        require(path.read_bytes()==evidence, "T1 replay changed "+name)
    print(json.dumps({key:sha256(raw).hexdigest() for key,raw in files.items()}))
