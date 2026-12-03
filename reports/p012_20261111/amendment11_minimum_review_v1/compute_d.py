"""Evaluate A11 D-1, D-2 and D-3 against their registered predictions."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
from analysis.p012_registered import bootstrap_delta, differences

GROUPS = {
    "d_g1": ("llama_base", "gsm8k"),
    "d_g2": ("qwen_instruct", "gsm8k"),
    "d_m1": ("qwen_instruct", "math"),
    "d_m2": ("llama_instruct", "math"),
}


def outcomes(path):
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("scores/MANIFEST.json"))
        blob = z.read("scores/labels.jsonl")
        if hashlib.sha256(blob).hexdigest() != manifest["labels_sha256"]:
            raise ValueError(f"Invalid label binding: {path}")
        rows = [json.loads(x) for x in blob.splitlines()]
        by_id = {r["id"]: r["correct"] for r in rows}
        if len(by_id) != len(rows) or any(r["draw"] or type(r["correct"]) is not bool for r in rows):
            raise ValueError("Expected one Boolean greedy label per question")
        acc = sum(by_id.values()) / len(by_id)
        if acc != json.loads(z.read("scores/SUMMARY.json"))["accuracy"]:
            raise ValueError("Recomputed accuracy does not match the evaluator")
    return by_id


def contrast(high, low):
    return bootstrap_delta(differences(high, low))


def run(group, evidence, reference):
    model, task = GROUPS[group]
    n = 1319 if task == "gsm8k" else 5000
    grid = [(512,1),(4096,1),(16384,1)] + ([(8192,2)] if task=="gsm8k" else []) + [(65536,1)]
    rows, labels = {}, {}
    for p,k in grid:
        slug = f"p{p}_k{k}_e2"
        name = f"a11_{group}_{model}_{task}_{slug}_s17_v1_greedy_v1"
        path = evidence/(name+".zip")
        y = labels[p,k] = outcomes(path)
        assert len(y)==n
        with zipfile.ZipFile(path) as z:
            result=json.loads(z.read("RESULTS.json"))
            state=json.loads(z.read("training/checkpoint/trainer_state.json"))
            fit=json.loads(z.read("training/checkpoint/train_results.json"))
            assert state["global_step"]==state["max_steps"]==p*k*2//8
            assert "training/inputs/examples.jsonl" not in z.namelist()
        rows[slug] = {"correct":sum(y.values()),"total":n,"accuracy_pct":100*sum(y.values())/n,
            "completed_updates":state["global_step"],"trainer_runtime_seconds":fit["train_runtime"],
            "trainer_seconds_per_update":fit["train_runtime"]/state["global_step"],
            "training_wall_seconds":result["train"]["wall_seconds"],"evaluation_wall_seconds":result["evaluation_wall_seconds_including_scoring"],
            "train_peak_MiB":result["train"]["peak_gpu_memory_MiB_sampled"],"eval_peak_MiB":result["generation"]["peak_gpu_memory_MiB_sampled"]}
    def acc(p):
        return 100*sum(labels[p,1].values())/n
    # Compare each preregistered extrapolation against observed accuracy and a flat prediction.
    b = (acc(4096)-acc(512))/3
    band = 4 if task=="gsm8k" else 2.5
    ladder={}
    for p,multiplier in ((16384,2),(65536,4)):
        pred=acc(4096)+multiplier*b
        error=acc(p)-pred
        ladder[p]={"observed_pct":acc(p),"linear_prediction_pct":pred,"observed_minus_linear_pp":error,
                   "linear_absolute_error_pp":abs(error),"flat_prediction_pct":acc(4096),
                   "flat_absolute_error_pp":abs(acc(p)-acc(4096)),"hit":abs(error)<=band}
    orig=outcomes(reference/f"tier1_{model}_{task}_s17_v1/P_evidence.zip")
    compared=contrast(labels[4096,1],orig)
    result={"group":group,"seed":17,"model":model,"task":task,"endpoints":rows,"D-1":{"b_pp_per_doubling":b,"band_pp":band,"targets":ladder},
        "D-2":{"contrast":compared,"passed":abs(compared["delta_pp"])<=3}}
    if task=="gsm8k":
        mix=contrast(labels[8192,2],labels[16384,1])
        result["D-3"]={"contrast":mix,"passed":not(mix["delta_pp"]<=-3 and mix["ci_excludes_zero"])}
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group",choices=GROUPS)
    parser.add_argument("evidence",type=Path)
    parser.add_argument("references",type=Path)
    args=parser.parse_args()
    print(json.dumps(run(args.group,args.evidence,args.references),indent=2))
