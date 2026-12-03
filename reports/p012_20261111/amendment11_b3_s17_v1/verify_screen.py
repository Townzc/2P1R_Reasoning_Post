"""Check each public LogiQA packet and recompute the registered three-part screen."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re
import sys
import zipfile

SCIENCE = "5fd386d49beb7afde4c0bb89070299dd575e6000"
ADAPTER = "9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc"
TEACHER = "e66e6342e257a09c2a354a82b72f10eac7d68b97210eb075c3521bf7f1262dad"
FILES = {"RESULTS.json","evaluation/COMPLETE.json","evaluation/TIMING.json","evaluation/TRANSPORT.json",
         "evaluation/GPU_MEMORY.csv","evaluation/labels.jsonl","evaluation/INPUT_HASHES.json",
         "evaluation/MODEL_OUTPUTS.jsonl"}
TRAIN = {"training/"+s for s in ("CHECKPOINT_FILES.json","TIMING.json","STATUS.json","GPU_MEMORY.csv","MANIFEST.json","config.yaml")}


def labels(buf, draws):
    seen = defaultdict(dict)
    for row in map(json.loads, buf.splitlines()):
        key, draw = row["id"], row["draw"]
        assert row["gold"] in "ABCD" and row["prediction"] in (None,"A","B","C","D")
        assert type(row["correct"]) is bool and draw not in seen[key]
        assert row["correct"] == (not row["unfinished"] and row["gold"] == row["prediction"])
        seen[key][draw] = row["correct"]
    assert all(set(v) == set(range(draws)) for v in seen.values())
    return {k:sum(v.values()) for k,v in seen.items()}


def packet(path):
    receipt = json.loads(path.with_suffix(".json").read_bytes())
    assert sha256(path.read_bytes()).hexdigest() == receipt.pop("evidence_sha256")
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == (FILES if receipt["arm"] == "base" else FILES | TRAIN)
        result = json.loads(z.read("RESULTS.json"))
        assert result == receipt
        manifest = json.loads(z.read("evaluation/COMPLETE.json"))
        log = json.loads(z.read("evaluation/TRANSPORT.json"))
        assert manifest["code_commit"] == result["evaluation"]["code_commit"] == log["scientific_git_head"] == SCIENCE
        assert log["physical_index"] == 0 and log["transport_sha256"] == ADAPTER
        if result["train"]:
            assert result["train"]["code_commit"] == SCIENCE
        buf = z.read("evaluation/labels.jsonl")
        assert sha256(buf).hexdigest() == manifest["labels_sha256"]
        verdicts = labels(buf, result["draws"])
        assert (len(verdicts),sum(verdicts.values())) == (result["rows"],result["correct"])
        hashes = json.loads(z.read("evaluation/INPUT_HASHES.json"))
        assert hashes["input_file_sha256"] == manifest["input_sha256"]
        assert set(verdicts) == set(hashes["id_messages_sha256"])
        assert all(re.fullmatch(r"[0-9a-f]{64}",v) for v in hashes["id_messages_sha256"].values())
        allowed = {"id","draw","sampling_seed","finish_reason"}
        seen = set()
        hidden = 0
        for row in map(json.loads, z.read("evaluation/MODEL_OUTPUTS.jsonl").splitlines()):
            key = (row["id"],row["draw"])
            assert key not in seen and key[0] in verdicts and 0 <= key[1] < result["draws"]
            seen.add(key)
            if row.get("source_overlap_withheld"):
                assert set(row) == allowed | {"source_overlap_withheld","private_raw_row_sha256"}
                assert re.fullmatch(r"[0-9a-f]{64}",row["private_raw_row_sha256"])
                hidden += 1
            else:
                assert set(row) == allowed | {"text","token_ids"}
        assert hidden == result["source_overlap_rows_withheld"]
        assert len(seen) == len(verdicts) * result["draws"] == result["responses"]
    return result, verdicts


def verify(directory, reference):
    schema = json.loads((directory/"TEST_SCHEMA.json").read_bytes())
    assert schema["checked_before_student_inference"] and schema["device"] == "CPU"
    assert schema["rows"] == schema["unique_ids"] == 1572
    assert schema["rows_with_nonempty_field"] == dict(id=1572,messages=1572,gold=1572)
    teacher_path = reference/"amendment9_logiqa_results_review_v1/a9_t0_logiqa_9b_train_n8_v1/evidence.zip"
    with zipfile.ZipFile(teacher_path) as z:
        teacher_buf = z.read("score/labels.jsonl")
    assert sha256(teacher_buf).hexdigest() == TEACHER
    teacher = labels(teacher_buf, 8)
    assert len(teacher) == 300
    major = {k for k,v in teacher.items() if v >= 4}
    actual = {}
    reports = {}
    for path in sorted(directory.glob("a11_b3_*.zip")):
        result, scores = packet(path)
        family, arm, mode = [result[k] for k in ("family","arm","mode")]
        assert len(scores) == (1572 if mode == "test" else 300)
        if mode == "pilot":
            assert set(scores) == set(teacher)
        actual[family, arm, mode] = scores
        reports[path.stem] = {k:result[k] for k in ("correct","responses","source_overlap_rows_withheld")}
        if mode == "test":
            with zipfile.ZipFile(path) as z:
                rows = list(map(json.loads,z.read("evaluation/labels.jsonl").splitlines()))
            reports[path.stem]["format_counts"] = {
                "finished_with_valid_letter":sum(not r["unfinished"] and r["prediction"] is not None for r in rows),
                "missing_box":sum(r["missing_box"] for r in rows),
                "invalid_or_incomplete_box":sum(r["invalid_or_incomplete_box"] for r in rows),
                "unfinished":sum(r["unfinished"] for r in rows),
            }
    screens = {}
    for family in ("qwen","llama3"):
        path = directory/f"SCREEN_{family}.json"
        if not path.is_file():
            continue
        d = json.loads(path.read_bytes())
        test, pilot = actual[family,"base","test"], actual[family,"base","pilot"]
        acc = sum(test.values())/len(test)
        diff = 79.77 - 100*acc
        difficult = sum(pilot[k] < 4 for k in major)
        frac = difficult / len(major)
        assert d["accuracy"] == acc and d["teacher_gap_pp"] == diff
        assert (d["teacher_majority"],d["student_below_majority"],d["fraction"]) == (len(major),difficult,frac)
        assert d["passed"] == (0.3 <= acc <= 0.7 and diff >= 15 and frac >= 0.3)
        screens[family] = d
    return {"endpoints":reports,"screens":screens}


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
