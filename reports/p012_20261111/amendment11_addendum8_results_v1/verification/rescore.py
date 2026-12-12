"""Regenerate the numeric label files from published responses on CPU, with frozen scoring.

Run at the repository root with math-verify 0.8.0. Optional positional arguments
select endpoint keys. By default the historical H3, H4 and M1 inputs are included. This checks the original scoring path, including the math
fallback, separately from the independent recount and comparison checks.
"""
from __future__ import annotations

from hashlib import sha256
from importlib.metadata import version
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path.cwd()
RESULTS = ROOT / "reports/p012_20261111/amendment11_addendum8_results_v1"
sys.path.insert(0, str(ROOT))
SOURCE = ROOT / "experiments/p012"
BINDINGS = {
    "scorer_sha256": ("scoring.py", "2183b0a13c55456a8c74b68f851dd1b01710904d33096ea57c6ce8c03eae74ed"),
    "extraction_sha256": ("evaluation.py", "f5b2e34643a10b025f0e5b0035def7b6a6d7195654a6c360b6500940df21e53a"),
    "li_normalization_sha256": ("vendor/li_math.py", "97aa6491d6470e5a6470d978a3d02170b9971074d6320781290750e1247ec324"),
}


def require(value, description):
    if not value:
        raise ValueError(description)


def digest(data):
    return sha256(data).hexdigest()


def score_one(key, row, phase):
    from experiments.p012.scoring import label_response, jsonl_bytes

    ref = row["evidence"][phase]
    base = RESULTS.parent if row.get("historical") else RESULTS
    path = base / ref["archive"]
    allow = base if row.get("historical") else RESULTS / "cells" / key
    require(path.resolve().is_relative_to(allow), "archive path")
    blob = path.read_bytes()
    require(digest(blob) == ref["sha256"], "archive hash")
    with ZipFile(io.BytesIO(blob)) as z:
        score = json.loads(z.read("scores/MANIFEST.json"))
        generation = z.read("evaluation/generation/MANIFEST.json")
        inputs = z.read("evaluation/inputs.jsonl")
        raw = z.read("evaluation/generation/raw.jsonl")
        expected = z.read("scores/labels.jsonl")
    config = json.loads(generation)["config"]
    require(score["code_commit"] == json.loads(generation)["code_commit"], "scoring commit")
    if not row.get("historical"):
        require(score["code_commit"] == row["science_commit"], "new endpoint commit")
    require(score["math_verify_version"] == version("math-verify") == "0.8.0", "math-verify version")
    for name, (_, expected_hash) in BINDINGS.items():
        require(score[name] == expected_hash, name)
    for field, payload in (("raw", raw), ("input", inputs), ("labels", expected),
                           ("generation_manifest", generation)):
        require(score[field + "_sha256"] == digest(payload), field + " hash")
    task = "math" if "_math_" in key else "gsm8k"
    n = 8 if phase == "sampled" else 1
    require((config["task"], config["protocol"], config["n"]) == (task, "omi2", n), "contract")
    gold = {r["id"]: r["gold"] for r in map(json.loads, inputs.splitlines())}
    require(len(gold) == len(inputs.splitlines()) == (5000 if task == "math" else 1319), "questions")
    pending = {(item, draw) for item in gold for draw in range(n)}
    labels = []
    for response in map(json.loads, raw.splitlines()):
        ident, draw = response["id"], response["draw"]
        pending.remove((ident, draw))
        label = label_response(response["text"], gold[ident], "omi2", task)
        require(not label["needs_judge"], "unexpected judge")
        label.update(id=ident, draw=draw, judge_applied=False, judge_decision=None)
        labels.append(label)
    require(not pending, "missing responses")
    rebuilt = jsonl_bytes(labels)
    if rebuilt != expected:
        bad = [(a["id"], a["draw"]) for a, b in zip(labels, map(json.loads, expected.splitlines()),
               strict=True) if a != b]
        raise ValueError((key, phase, "label file differs", len(bad), bad[:5]))
    out = {"responses": len(labels), "correct": sum(y["correct"] for y in labels),
           "byte_identical_labels_sha256": digest(rebuilt), "archive_sha256": digest(blob)}
    if task == "gsm8k":
        out["correct_via_math_verify_fallback"] = sum(y["math_verify_fallback_correct"] is True for y in labels)
    return out


def historical_inputs():
    reports = RESULTS.parent
    old = reports / "amendment11_addendum6_results_v1"
    a6 = reports / "amendment11_addendum6_review_v1"
    packet = reports / "amendment11_addendum7_review_b_v1"
    legacy = json.loads((a6 / "SOURCES.json").read_bytes())["greedy"]
    prior = json.loads((old / "INDEX.json").read_bytes())["endpoints"]
    sources = {}
    for key in sorted(set(prior) | set(legacy)):
        ends = "_p512_k1_e2" in key or "_p512_k1_e16" in key
        if not (key.startswith("h4_qwen_instruct_") and key.endswith("_s17") or ends and
                (key.startswith("h3_llama_instruct_") and key.endswith("_lr3em06_s17") or
                 key.startswith("h4_llama_base_") and "_lr" not in key and key.endswith("_s17"))):
            continue
        if key in legacy:
            ref = legacy[key]
        else:
            v = prior[key]["greedy"]
            ref = {**v, "archive": old.name + "/" + v["archive"]}
        sources[key] = {"block": key[:2], "evidence": {"greedy": ref}, "historical": True}
    m1 = reports / "amendment11_addendum7_results_v1"
    for key, row in json.loads((m1 / "M1_INDEX.json").read_bytes())["endpoints"].items():
        require(row["status"] == "accepted", "M1 clearance")
        v = row["evidence"]["greedy"]
        ref = {**v, "archive": m1.name + "/" + v["archive"]}
        sources[key] = {"block": "m1", "evidence": {"greedy": ref}, "historical": True}
    for key, ref in json.loads((packet / "SOURCES.json").read_bytes())["greedy"].items():
        require(key not in sources, "reused M1 endpoint")
        sources[key] = {"block": "m1", "evidence": {"greedy": ref}, "historical": True}
    require(len(sources) == 44, "expected 16 Qwen H4, four Llama GSM8K endpoints and 24 M1 archives")
    return sources


def replay(keys=()):
    for name, (source, check) in BINDINGS.items():
        require(digest((SOURCE / source).read_bytes()) == check, name)
    index_path = RESULTS / "INDEX.json"
    index = json.loads(index_path.read_bytes())["endpoints"] if index_path.exists() else {}
    prior = historical_inputs()
    require(not (index.keys() & prior.keys()), "historical endpoint overwritten")
    index.update(prior)
    output = {}
    for key in sorted(keys or index):
        row = index[key]
        require(row["block"] in ("h3", "h4", "m1", "m2", "e2", "s5"), "numeric endpoints only")
        phases = ("greedy", "sampled") if row["block"] == "s5" and "_base_s17" not in key else ("greedy",)
        require(set(row["evidence"]) == set(phases), "phases")
        output[key] = {phase: score_one(key, row, phase) for phase in phases}
        print("Matched", key, file=sys.stderr, flush=True)
    return output


if __name__ == "__main__":
    print(json.dumps(replay(sys.argv[1:]), indent=2))
