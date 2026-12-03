"""Independently reconcile four B0 evidence archives and their checkout receipts."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

LAUNCH_HEAD = "0ed61b4d932d2a7016ffaebd0fca7f9e33acd2da"
PREVIEW = "bdb20e9c56046bbf6e230364cd40ec865803944b"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def file_sha(path):
    with path.open("rb") as src:
        h = hashlib.sha256()
        for piece in iter(lambda:src.read(2**20),b""):
            h.update(piece)
        return h.hexdigest()

def unpack_json(z,name):
    return json.loads(z.read(name))

def data(z,name):
    return [json.loads(line) for line in z.read(name).split(b'\n') if line]

def require(condition, message):
    if not condition:
        raise ValueError(message)

def score(z,inputs):
    s=unpack_json(z,"scores/MANIFEST.json")
    for key,file in (("raw_sha256","evaluation/generation/raw.jsonl"),("labels_sha256","scores/labels.jsonl"),
                     ("generation_manifest_sha256","evaluation/generation/MANIFEST.json")):
        require(sha(z.read(file))==s[key],key)
    require(sha(inputs)==s["input_sha256"],"Input digest mismatch")
    ids=[json.loads(line)["id"] for line in inputs.split(b"\n") if line]
    labels=data(z,"scores/labels.jsonl")
    raw=data(z,"evaluation/generation/raw.jsonl")
    for rows in (raw,labels):
        require(len(rows)==len(ids) and {r["id"] for r in rows}==set(ids)
                and all(r["draw"]==0 for r in rows),"Expected one greedy response per frozen ID")
    require(all(type(r["correct"]) is bool and not r["needs_judge"] for r in labels),"Unresolved label")
    correct=sum(r["correct"] for r in labels)
    require(correct/len(ids)==unpack_json(z,"scores/SUMMARY.json")["accuracy"],"Accuracy mismatch")
    return correct,len(ids)

def timing(z,prefix,role):
    proof=unpack_json(z,prefix+"/TIMING.json")
    require(proof["code_commit"]==LAUNCH_HEAD and proof["gpu"]==role and proof["success"] and
            proof["wall_seconds"]>0 and proof["sample_interval_ms"]==200,"Invalid timing receipt")
    samples=csv.reader(io.StringIO(z.read(prefix+"/GPU_MEMORY.csv").decode()))
    values=[int(r[1]) for r in samples if len(r)==2 and r[1].strip().isdigit()]
    require(len(values)==proof["samples"] and max(values)==proof["peak_gpu_memory_MiB_sampled"],"Memory mismatch")
    return proof["wall_seconds"],max(values)

def reconcile(refs,runs,stage):
    table=[]
    for task,index in (("gsm8k",0),("math",1)):
        checkout=json.loads((stage/f"b0-{task}-git.json").read_text())
        require(checkout["review"]==PREVIEW and checkout["P012_CODE_COMMIT"]==checkout["git_head"]==LAUNCH_HEAD
                and checkout["git_status_porcelain"]=="" and checkout["physical_device"]==index,"Dirty or different checkout")
        for arm in ("L","P"):
            old=refs/f"tier1_qwen_instruct_{task}_s17_v1"/(arm+"_evidence.zip")
            name=f"a11_b0_{task}_{arm.lower()}_s17_v1"
            attempt=2 if (task,arm)==("gsm8k","L") else 1
            new=runs/(name+f"_greedy_v{attempt}")/"evidence.zip"
            with zipfile.ZipFile(old) as orig,zipfile.ZipFile(new) as live:
                current=unpack_json(live,"RESULTS.json")
                transport=unpack_json(live,"evaluation/TRANSPORT.json")
                require(transport["scientific_git_head"]==LAUNCH_HEAD and transport["physical_index"]==index and transport["worker_cuda_visible_devices"]==str(index),"Transport binding mismatch")
                request=unpack_json(orig,"evaluation/REQUEST.json")
                inputs=request["input_jsonl"].encode()
                require(live.read("evaluation/inputs.jsonl")==inputs,"Different test rows")
                require(live.read("training/inputs/examples.jsonl")==orig.read("training/inputs/examples.jsonl"),
                        "Different training rows")
                require(unpack_json(live,"training/MANIFEST.json")["config"]==unpack_json(orig,"training/MANIFEST.json")["config"],
                        "Training config changed")
                eval_cfg=unpack_json(live,"evaluation/config.json")
                for key in request["config"]:
                    if key not in {"model","training_run_id","checkpoint_manifest_sha256","chat_template_file"}:
                        require(eval_cfg[key]==request["config"][key],key)
                require(unpack_json(live,"training/STATUS.json")["success"] and unpack_json(live,"evaluation/STATUS.json")["success"],
                        "Endpoint incomplete")
                require(current["original_packet_sha256"]==file_sha(old),"Different original archive")
                previous,n=score(orig,inputs)
                correct,nn=score(live,inputs)
                require(nn==n and current["accuracy"]==correct/n,"Published score differs")
                tr,tm=timing(live,"training",f"GPU-{index+1}")
                ge,gm=timing(live,"evaluation",f"GPU-{index+1}")
                ev=current["evaluation_wall_seconds_including_scoring"]
                require(ev>=ge and current["train_wall_seconds"]==tr,"Wall-clock mismatch")
                table.append({"task":task,"arm":arm,"gpu":index+1,"correct":correct,"denominator":n,
                    "accuracy_pct":100*correct/n,"old_correct":previous,"old_accuracy_pct":100*previous/n,
                    "delta_pp":100*(correct-previous)/n,"within_2pp":100*abs(correct-previous)<=2*n,
                    "train_seconds":tr,"eval_seconds_including_scoring":ev,"generation_seconds":ge,
                    "train_peak_MiB":tm,"eval_gpu_peak_MiB":gm,"peak_MiB":max(tm,gm),
                    "sample_interval_ms":200,"evaluation_attempt":attempt,"transport":transport,"checkout":checkout,"evidence_sha256":file_sha(new)})
    return {"B0_platform_gate_passed":all(r["within_2pp"] for r in table),"cells":table}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("refs","runs","stage"):p.add_argument(arg,type=Path)
    a=p.parse_args()
    print(json.dumps(reconcile(a.refs,a.runs,a.stage),indent=2))
