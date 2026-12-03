"""Index B0, B1 and D-G1 for their requested combined retrospective review."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path("reports/p012_20261111")
D0="b1ea23741eb7c8e9382e2bb12f13d9eaf0fa866216cc380a96fe2bd6255d5e75"
B0_HEAD="0ed61b4d932d2a7016ffaebd0fca7f9e33acd2da"
GRID_HEAD="5fd386d49beb7afde4c0bb89070299dd575e6000"
TRANSFER="5fee21ccdc7652337747c4c150dbecd5d26e34a6"
TRANSFER_SHA="9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc"
FOLDERS={"B0":ROOT/"amendment11_b0_results_v1","B1":ROOT/"amendment11_b1_s17_v1","D-G1":ROOT/"amendment11_d_g1_s17_v1"}


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda:src.read(1048576),b""):
            h.update(chunk)
    return h.hexdigest()


def make():
    files={g:sorted(dir.glob("*.zip")) for g,dir in FOLDERS.items()}
    if {g:len(v) for g,v in files.items()}!={"B0":4,"B1":8,"D-G1":5}:
        raise ValueError("Waiting for the complete three-block review set")
    b0=json.loads((FOLDERS["B0"]/"B0_RECONCILED.json").read_bytes())
    assert b0["B0_platform_gate_passed"] is True
    match0={r["evidence_sha256"]:r for r in b0["cells"]}
    items=[]
    for g,archives in files.items():
        for path in archives:
            sha=digest(path)
            with zipfile.ZipFile(path) as z:
                assert z.testzip() is None
                r=json.loads(z.read("RESULTS.json"))
                transport=json.loads(z.read("evaluation/TRANSPORT.json"))
                assert transport["transport_git_head"]==TRANSFER and transport["transport_sha256"]==TRANSFER_SHA
                scoring=json.loads(z.read("scores/MANIFEST.json"))
                label_bytes=z.read("scores/labels.jsonl")
                assert hashlib.sha256(label_bytes).hexdigest()==scoring["labels_sha256"]
                labels=list(map(json.loads,label_bytes.splitlines()))
                inp=z.read("evaluation/inputs.jsonl")
                assert hashlib.sha256(inp).hexdigest()==scoring["input_sha256"]
                expected_ids={json.loads(line)["id"] for line in inp.splitlines()}
                raw_hash=hashlib.sha256()
                raw_ids=set()
                with z.open("evaluation/generation/raw.jsonl") as raw:
                    for line in raw:
                        raw_hash.update(line)
                        item=json.loads(line)
                        assert item["id"] not in raw_ids and item["draw"]==0
                        raw_ids.add(item["id"])
                assert raw_ids==expected_ids=={v["id"] for v in labels}
                assert raw_hash.hexdigest()==scoring["raw_sha256"]
                assert all(v["needs_judge"] is False for v in labels)
                key="correct_exact_or_math_verify" if g=="B1" else "correct"
                assert len(labels)==len({r["id"] for r in labels}) and all(row["draw"]==0 and type(row[key]) is bool for row in labels)
                correct=sum(row[key] for row in labels)
                if g=="B0":
                    row=match0[sha]
                    git=row["checkout"]
                    name=row["task"]+"_"+row["arm"]
                    assert (correct,len(labels))==(row["correct"],row["denominator"])
                else:
                    git=r["git"];name=r["arm"]
                    receipt=json.loads(path.with_suffix(".json").read_bytes())
                    assert receipt["public_archive_sha256"]==sha and correct/len(labels)==r["primary_accuracy"]
                expected=B0_HEAD if g=="B0" else GRID_HEAD
                assert git["P012_CODE_COMMIT"]==git["git_head"]==transport["scientific_git_head"]==expected
                assert git["git_status_porcelain"]==""
                if g=="D-G1":
                    assert "training/inputs/examples.jsonl" not in z.namelist()
                    ref=json.loads(z.read("training/inputs/SHARED_DATA.json"))
                    assert ref["d0_stats_sha256"]==D0
                items.append({"block":g,"endpoint":name,"archive":str(path),"archive_sha256":sha,
                     "correct":correct,"total":len(labels),"full_primary":r.get("full_primary"),
                     "math500_primary":r.get("math500_primary"),"physical_gpu_index":transport["physical_index"],
                     "scientific_commit":expected,"train_seconds":r["train"]["wall_seconds"] if r["train"] else None,
                     "eval_seconds_including_scoring":r["evaluation_wall_seconds_including_scoring"],
                     "train_peak_MiB":r["train"]["peak_gpu_memory_MiB_sampled"] if r["train"] else None,
                     "eval_peak_MiB":r["generation"]["peak_gpu_memory_MiB_sampled"]})
    assert sum(r["total"] for r in items)==59233 and sum(r["train_seconds"] is not None for r in items)==15
    return {"training_seed":17,"endpoints":len(items),"trained_endpoints":15,"greedy_outputs":59233,
       "successful_transport_receipts":len(items),"transport_commit":TRANSFER,"transport_sha256":TRANSFER_SHA,"D0_stats_sha256":D0,"blocks":items}


if __name__=="__main__":
    print(json.dumps(make(),indent=2))
