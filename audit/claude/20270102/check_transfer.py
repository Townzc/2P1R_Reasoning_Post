"""Compare the record of a move to another A800 with the evidence published from the first one.

python check_transfer.py CHECKOUT RELOCATION_YYYYMMDD OUT.json
"""
import hashlib, json, sys, zipfile
from pathlib import Path

base = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1"
here = base/"verification"/sys.argv[2]
sha = lambda b: hashlib.sha256(b).hexdigest()
lines = lambda b: [json.loads(x) for x in b.splitlines()]
record = json.loads((here/"CHECKS.json").read_bytes())
packet = base/"evidence"/(record["source"]["run"]+".zip")
old = zipfile.ZipFile(packet)
loss = [h["loss"] for h in json.loads(old.read("training/checkpoint/trainer_state.json"))["log_history"] if "loss" in h]
steps, answers = (lines((here/f).read_bytes()) for f in ("TRAIN.jsonl", "VALIDATION.jsonl"))
labels = {x["id"]: x["correct"] for x in lines(old.read("validation/scores/labels.jsonl"))}
order = [x["id"] for x in lines(old.read("validation/generation/raw.jsonl"))]
shards = [[x["path"], x["bytes"], x["sha256"]] for x in json.loads(old.read("training/CHECKPOINT_FILES.json")) if x["path"].endswith(".safetensors")]
out = {
    "the packet is the published one": sha(packet.read_bytes()) == record["source"]["zip_sha256"],
    "both tables have the recorded hashes": all(sha((here/f).read_bytes()) == h for f, h in record["filenames_sha256"].items()),
    "first loss column equals the published losses": [float(s["initial"]) for s in steps] == loss and [s["step"] for s in steps] == list(range(1, 129)),
    "both loss columns are the same": all(s["initial"] == s["reproduction"] for s in steps),
    "weight hashes equal the published ones": shards == record["shards"] and len(shards) == 2,
    "first answer column equals the published labels": [a["initial"] for a in answers] == [labels[i] for i in order] and [a["id_sha256"] for a in answers] == [sha(i.encode()) for i in order],
    "both answer columns are the same": all(a["initial"] == a["reproduction"] for a in answers),
    "correct answers": [sum(a[k] for a in answers) for k in ("initial", "reproduction")],
}
out["passed"] = all(v for k, v in out.items() if k != "correct answers") and out["correct answers"] == [242, 242]
Path(sys.argv[3]).write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
