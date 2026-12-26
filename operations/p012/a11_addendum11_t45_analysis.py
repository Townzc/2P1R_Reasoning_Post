"""Read-only T4 holdout selection and T5 replication. Uses released numeric rows and pinned archives."""
from __future__ import annotations

import argparse
from decimal import Decimal as D
import json
from zipfile import ZipFile

from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_addendum11_tinker as a
from operations.p012 import a11_addendum11_t4_prior as history
from operations.p012 import a11_addendum9_analysis as c1
from operations.p012.a11_addendum11_t1_analysis import BASE,ARMS,read,require,differences

ORIGINAL = a.ORIGINAL[a.M4]
RATES = (ORIGINAL,*a.LOWER)
TASKS = ("gsm8k","math")
OUT = BASE/"analysis/T4_T5"


def select(validation):
    """No test labels or test statistics enter this function."""
    require(set(validation)==set(RATES) and all(type(x) is int and 0<=x<=500 for x in validation.values()),
            "Incomplete T4 validation set")
    winners = [rate for rate in RATES if validation[rate]==max(validation.values())]
    require(len(winners)==1,"No new T4 tie rule after inspecting labels")
    return winners[0]


def endpoint(folder,key,job):
    req,report = (read(folder/f) for f in ("REQUEST.json","RESULT.json"))
    require(all(req[k]==v for k,v in job.items()) and report["run_id"]==job["run_id"]
            and req["thinking"] is False,"Wrong T4 or T5 binding")
    hashes = report["files_sha256"]
    allowed = ({"REQUEST.json","holdout500.jsonl"} if job.get("validation_only") else
               {"REQUEST.json","TRAIN.jsonl","greedy.jsonl"}|({"holdout500.jsonl"} if job["block"]=="T4" else set()))
    require(set(hashes)==allowed and all(sha256_file(folder/k)==v for k,v in hashes.items()),"Evidence mismatch")
    rows = a.t.jsonl(folder/(key+".jsonl"))
    n = 500 if key=="holdout500" else c1.N[job["task"]]
    ev = req["evaluations"][key]
    require(len(rows)==n and ev["temperature"]==0 and ev["n"]==1 and all(
        r["position"]==i+1 and r["seed"]==job["seed"]+i and type(r["correct"]) is bool for i,r in enumerate(rows)),
        "Missing or reordered T4/T5 endpoint")
    bits = [int(r["correct"]) for r in rows]
    require(sum(bits)==report["evaluations"][key]["correct"],"Wrong correct count")
    return bits,ev["input_sha256"]


def reference(job):
    archive=a.reference(job)
    req=read(BASE/job["run_id"]/"REQUEST.json")
    require(sha256_file(archive)==req["reference_archive_sha256"],"Incorrect original-rate archive")
    with ZipFile(archive) as z:
        train=json.loads(z.read("training/REQUEST.json"))
        eval_req=json.loads(z.read("evaluation/REQUEST.json"))
        labels=list(map(json.loads,z.read("scores/labels.jsonl").splitlines()))
    require(train["dataset"]["sha256"]==req["dataset_sha256"] and train["seed"]==17
            and train["learning_rate"]==a.ORIGINAL[job["model"]] and eval_req["n"]==1
            and eval_req["evaluation"]["sha256"]==req["evaluations"]["greedy"]["input_sha256"]
            and len(labels)==c1.N[job["task"]] and all(r["id"]==f"{job['task']}/test/{i:04d}"
                and type(r["correct"]) is bool for i,r in enumerate(labels)), "Historical question pairing changed")
    return [int(r["correct"]) for r in labels]


def stat(vectors):
    count=len(vectors["L"])
    require(count in (1319,5000) and all(len(vectors[k])==count for k in ARMS),"Wrong T4/T5 test count")
    result=dict(questions=count,correct={k:sum(vectors[k]) for k in ARMS},
                accuracy_pct={k:100*sum(vectors[k])/count for k in ARMS})
    for left,right in (("P","R"),("L","R"),("P","L")):
        result[left+"_minus_"+right] = c1.bootstrap(differences(vectors[left],vectors[right]))
    return result


def decisions(t4,t5):
    def both(task,contrast,fn):
        return all(fn(t4[task]["rates"][rate][contrast]["delta_pp"]) for rate in a.LOWER)
    return {"T4-a":both("math","L_minus_R",lambda x:x>=3),
            "T4-b":both("gsm8k","L_minus_R",lambda x:x>=3),
            "T4-c":both("math","P_minus_L",lambda x:x<=3),
            "T5-a":all(t5[model][29]["L_minus_R"]["delta_pp"]>=3 for model in (a.M4,a.M9))}


def analyze():
    t4,t5 = {},{}
    jobs = [j for j in a.plan() if j["block"] in ("T4","T5")]+history.plan()
    require(len(jobs)==len({r["run_id"] for r in jobs})==24,"Wrong T4 or T5 registry")
    for task in TASKS:
        matching=[r for r in jobs if r["block"]=="T4" and r["task"]==task]
        require(len(matching)==9,"Incomplete T4 grid")
        validation = {arm:{} for arm in ARMS}
        validation_hashes=set()
        for j in matching:
            values,digest = endpoint(BASE/j["run_id"],"holdout500",j)
            validation[j["cell"]][j["learning_rate"]] = sum(values)
            validation_hashes.add(digest)
        require(len(validation_hashes)==1,"T4 holdout order differs")
        for arm in ARMS:
            requests = [read(BASE/j["run_id"]/"REQUEST.json") for j in matching if j["cell"]==arm]
            require(len(requests)==3 and len({(x["dataset_sha256"],x["reference_archive_sha256"]) for x in requests})==1,
                    "T4 validation and training sources differ")
        chosen = {k:select(v) for k,v in validation.items()}
        scores={rate:{} for rate in RATES}
        test_hashes=set()
        for j in matching:
            if j.get("validation_only"):
                continue
            arm=j["cell"]
            values,digest=endpoint(BASE/j["run_id"],"greedy",j)
            scores[j["learning_rate"]][arm]=values
            test_hashes.add(digest)
            if j["learning_rate"]==a.LOWER[0]:
                scores[ORIGINAL][arm]=reference(j)
        require(len(test_hashes)==1,"T4 test order differs")
        t4[task]=dict(val_correct=validation,chosen_lr=chosen,
                      rates={k:stat(v) for k,v in scores.items()},
                      selected=stat({arm:scores[chosen[arm]][arm] for arm in ARMS}))
    for model in (a.M4,a.M9):
        results={17:{},29:{}}
        test_hashes=set()
        for j in jobs:
            if j["block"]=="T5" and j["model"]==model:
                values,digest=endpoint(BASE/j["run_id"],"greedy",j)
                test_hashes.add(digest)
                results[29][j["cell"]]=values
                results[17][j["cell"]]=reference(j)
        require(len(test_hashes)==1,"T5 test order differs")
        t5[model]={s:stat(x) for s,x in results.items()}
    require(t4["gsm8k"]["rates"][ORIGINAL]==t5[a.M4][17],"Original 4B evidence disagrees across blocks")
    costs={k:sum(D(read(BASE/r["run_id"]/"RESULT.json")["accounting"]["upper_usd"])
                 for r in jobs if r["block"]==k) for k in ("T4","T5")}
    return dict(protocol=a.PROTOCOL,review="pending",t4=t4,t5=t5,predictions=decisions(t4,t5),
                bootstrap=dict(replicates=10000,seed=20261217,unit="test question",generator="PCG64",
                               confidence=.95,quantile="linear",scope="descriptive single-seed intervals"),
                result_sha256={r["run_id"]:sha256_file(BASE/r["run_id"]/"RESULT.json") for r in jobs},
                upper_usd={k:str(v) for k,v in costs.items()})


def document(result):
    def comparison(row,field):
        x=row[field]
        return f"{x['delta_pp']:+.2f} [{x['lower95_pp']:+.2f}, {x['upper95_pp']:+.2f}]"

    def line(title,row):
        accuracy=" | ".join(f"{row['accuracy_pct'][key]:.2f}" for key in ARMS)
        values=" | ".join(comparison(row,q) for q in ("L_minus_R","P_minus_R","P_minus_L"))
        return f"| {title} | {accuracy} | {values} |"

    text=["# Qwen3.5 LoRA learning rates and seed replication","",
          "**Combined analysis pending independent review.** The [numeric report](ANALYSIS.json) includes the 24 "
          "result hashes, exact learning rates and unrounded contrasts. "
          "Accuracy is in percent. Differences and paired 95% intervals are in percentage points. "
          "Intervals use 10,000 question resamples at seed 20261217 and describe one training seed at a time. "
          "They do not measure training-seed variability.","","## T4 · Qwen3.5-4B, seed 17","",
          "Each arm uses its unique highest holdout count out of 500. The historical checkpoint received only a "
          "validation evaluation. Its original test scores are reused. Every selected rate is one of the two lower rates.",
          "", "| Task | Arm | Original | 1.635e-4 | 4.905e-5 | Chosen rate |","|---|---|---:|---:|---:|---:|"]
    for task in TASKS:
        group=result["t4"][task]
        for arm in ARMS:
            counts=" | ".join(str(group["val_correct"][arm][rate]) for rate in RATES)
            text.append(f"| {task.upper()} | {arm} | {counts} | {group['chosen_lr'][arm]:.6g} |")
    header=" | L | P | R | L − R | P − R | P − L |"
    ruler="|---|---:|---:|---:|---:|---:|---:|"
    text.extend(["","| Task and learning rate"+header,ruler])
    for task in TASKS:
        group=result["t4"][task]
        text.append(line(f"**{task.upper()} · selected**",group["selected"]))
        for rate in RATES:
            text.append(line(f"{task.upper()} · {rate:.7g}",group["rates"][rate]))
    text.extend(["","## T5 · GSM8K, original learning rate","",
                 "Seed 17 is the existing checkpoint. Seed 29 is the replication. "
                 "The 4B original-rate row for seed 17 is the same evidence used in T4. "
                 "The large 4B difference at the original rate is specific to that setting.","",
                 "| Student, seed and rate"+header,ruler])
    for model in (a.M4,a.M9):
        for seed in (17,29):
            text.append(line(f"{model.split('/')[-1]} · {seed} · {a.ORIGINAL[model]:.7g}",result["t5"][model][seed]))
    text.extend(["","## Registered predictions","",
                 " · ".join(k+(" met" if flag else " unmet") for k,flag in result["predictions"].items()),"",
                 "T4-a and T4-b require L − R of at least 3 points at both lower rates for MATH and GSM8K, "
                 "respectively. T4-b misses that threshold on GSM8K at 1.635e-4. "
                 "T4-c requires MATH P − L of at most 3 points at both lower rates. "
                 "T5-a requires L − R of at least 3 points for both students at the original rate on seed 29.","",
                 f"Uncached token charges are bounded by USD {result['upper_usd']['T4']} for T4 including six "
                 f"validation-only runs and USD {result['upper_usd']['T5']} for T5. "
                 "Historical training and test evaluations are counted only in their original blocks.","",
                 "Reproduce this summary offline from the repository root.","",
                 "~~~sh","python -B -m operations.p012.a11_addendum11_t45_analysis --verify","~~~",""])
    return "\n".join(text).encode()


def artifacts():
    result = analyze()
    require(all(group["chosen_lr"][arm] in a.LOWER for group in result["t4"].values() for arm in ARMS)
            and result["t4"]["gsm8k"]["rates"][a.LOWER[0]]["L_minus_R"]["delta_pp"]<3,
            "Narrative no longer matches results")
    return {"ANALYSIS.json":(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n").encode(),
            "README.md":document(result)}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare",action="store_true")
    mode.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    files = artifacts()
    if args.prepare:
        OUT.mkdir(exist_ok=True,parents=True)
    for name,raw in files.items():
        target=OUT/name
        if args.prepare and not target.exists():
            with target.open("xb") as f:
                f.write(raw)
        require(target.read_bytes()==raw,"Changed T4/T5 artifact")
    print(json.dumps({name:sha256_file(OUT/name) for name in files}))
