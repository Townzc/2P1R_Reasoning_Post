"""Check the released Addendum 7 artifacts locally with Python 3.10+ and the standard library.

Pass the results directory to run against another checkout. No GPU, private LogiQA data or
external downloads are involved. This rechecks evidence and counts without rerunning models.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile


A = "ffc0c32fc8fbe6e51270bd3164952d3b7ff54567"
B = "ac69f89b9192043998736c4c16b0ef2594337c6e"
M1_COMMITS = {
    "llama_instruct": "fedc82205a8dfcaa3679e8ac7dfd342e4d88125f",
    "qwen_instruct": "fedc82205a8dfcaa3679e8ac7dfd342e4d88125f"
}
DEVICES = ("GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb", "GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08")
FIELDS = {"id", "draw", "gold", "strict_prediction", "recognized_letter", "recognition_category", "output_tokens"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def checked(root, record):
    rel = Path(record["archive"])
    require(not rel.is_absolute() and ".." not in rel.parts, "invalid evidence location")
    p = root / rel
    require(not p.is_symlink() and digest(p.read_bytes()) == record["sha256"], "file hash mismatch")
    return p


def same(x, y):
    return math.isclose(x, y, rel_tol=0, abs_tol=1e-10)


def numeric(path, role, row, receipt):
    rec = receipt["phase_records"]
    tr = rec["train"]
    proof = receipt["native_bindings"][role]
    index_sha = row["evidence"][role]["sha256"]
    require(proof["released_archive_sha256"] == index_sha, "released evidence mismatch")
    require(rec[role]["archive_sha256"] == proof["native_archive_sha256"], "original evidence mismatch")
    draws = 8 if role == "sampled" else 1
    expected = 5000 if row["block"] == "m1" else 1319
    with ZipFile(path) as z:
        def read(name):
            return json.loads(z.read(name))

        unchanged = proof["unchanged_members"]
        changes = proof["path_normalization_and_rebound_digests"]
        expected_names = set(unchanged) | set(changes)
        require(len(z.namelist()) == len(expected_names) and set(z.namelist()) == expected_names, "ZIP inventory")
        require(not set(unchanged).intersection(changes), "duplicate member")
        for n in expected_names:
            require(digest(z.read(n)) == (unchanged[n] if n in unchanged else changes[n]["public"]), n)
        raw = "evaluation/generation/raw.jsonl"
        labels = "scores/labels.jsonl"
        inputs = "evaluation/inputs.jsonl"
        manifest = "evaluation/generation/MANIFEST.json"
        cfg = read(manifest)
        comp = read("evaluation/generation/GENERATION_COMPLETE.json")
        scored = read("scores/MANIFEST.json")
        report = read("RESULTS.json")
        summary = read("scores/SUMMARY.json")
        require(report["git"] == {"git_head": row["science_commit"], "git_status_porcelain": "",
                                  "P012_CODE_COMMIT": row["science_commit"]}, "unclean evaluation")
        require(cfg["code_commit"] == scored["code_commit"] == row["science_commit"], "different scorer checkout")
        if "public_text_mask" in proof:
            masks = {
                "h5_llama_base_gsm8k_p512_k8_e2_lr1em06_s29": (
                    "gsm8k/test/0912", 4, 108, "448ad957e96267b80007688e12ff25ceb1783a94b0e249e729672cf2e317080e",
                    "e6c92521abd7d999cb4c9319b8ec9b38c8152e5a342bd7b7812992c798150479"),
                "h5_llama_base_gsm8k_p512_k1_e16_lr1em06_s29": (
                    "gsm8k/test/0229", 7, 1, "99fa3fed964861cfca1695e793e495d7ac4b6f27bb35bcee03d5866c5cd2be66",
                    "59dfc015eca92564c602b22089eb772c57155c3f3f3369725df677ec164f63d0"),
            }
            require(role == "sampled" and receipt["cell"] in masks, "unexpected text mask")
            q, i, n, stream_hash, line_hash = masks[receipt["cell"]]
            note, = proof["public_text_mask"]
            require(note["field"] == "text" and note["scored_label_identical_on_replay"]
                    and note["token_ids_unchanged"] and note["replaced_generated_directory_prefixes"] == n,
                    "replay of masked record")
            require(changes[raw]["native"] == stream_hash, "unrecognized native response stream")
            require(note["native_record_sha256_including_newline"] == line_hash, "changed record binding")
            lines = [line for line in z.open(raw) if b"[generated-directory]" in line]
            require(len(lines) == 1 and digest(lines[0]) == note["public_record_sha256_including_newline"],
                    "masked record digest")
            masked = json.loads(lines[0])
            require(masked["text"].count("[generated-directory]") == n and
                    (masked["id"], masked["draw"]) == (note["question_id"], note["draw"]) == (q, i),
                    "masked record identity")
            raw_hash = changes[raw]["public"]
        else:
            raw_hash = unchanged[raw]
        require(scored["raw_sha256"] == comp["raw_sha256"] == raw_hash, "raw responses")
        require(scored["labels_sha256"] == unchanged[labels], "labels")
        require(scored["input_sha256"] == cfg["input_sha256"] == unchanged[inputs], "input file")
        require(scored["generation_manifest_sha256"] == digest(z.read(manifest)), "generation binding")
        info = cfg["checkpoint_verification"]
        require(info["all_final_files_verified"] and info["training_run_id"] == row["training_run_id"], "weight check")
        for name in ("training_manifest_sha256", "checkpoint_manifest_sha256"):
            require(info[name] == tr[name] == row[name], name)
        settings = cfg["config"]
        require((settings["n"], settings["temperature"], settings["top_p"], settings["seed"]) ==
                (draws, 0.7 if draws == 8 else 0, 1.0, 17), "decoding settings")
        if role == "sampled":
            source = read("evaluation/SOURCE_CHECKPOINT.json")
            require(source["archive_sha256"] == row["evidence"]["greedy"]["sha256"], "greedy predecessor")
            require(source["checkpoint_manifest_sha256"] == row["checkpoint_manifest_sha256"], "sampled weights")
        else:
            require(unchanged["training/inputs/examples.jsonl"] == tr["data_sha256"], "training file")
            require(unchanged["training/MANIFEST.json"] == tr["training_manifest_sha256"], "training manifest")
            require(unchanged["training/CHECKPOINT_FILES.json"] == tr["checkpoint_manifest_sha256"], "weight manifest")
            train = read("training/MANIFEST.json")
            require(train["run_id"] == tr["name"] and train["code_commit"] == row["science_commit"], "training ID")
            state = read("training/checkpoint/trainer_state.json")
            log = [(r["step"], r["loss"]) for r in state["log_history"] if "loss" in r]
            require(state["global_step"] == tr["training_steps"] == train["dose"]["expected_updates"], "training dose")
            require([x[0] for x in log] == list(range(1, state["global_step"] + 1)), "loss sequence")
            require(all(math.isfinite(x[1]) for x in log) and log[0][1] == tr["first_loss"], "loss values")
        order = [json.loads(line)["id"] for line in z.open(inputs)]
        require(len(order) == len(set(order)) == comp["requests"] == expected, "test question inventory")
        values = {}
        for line in z.open(labels):
            item = json.loads(line)
            key = item["id"], item["draw"]
            require(key not in values and type(item["correct"]) is bool, "repeated or missing label")
            values[key] = item["correct"]
        total = len(values)
        require(total == comp["draws"] == expected * draws == summary["responses"], "incomplete response set")
        counts = Counter()
        by_question = defaultdict(int)
        ids = set(order)
        for line in z.open(raw):
            r = json.loads(line)
            q, i = r["id"], r["draw"]
            require(q in ids and type(i) is int and 0 <= i < draws, "unexpected response")
            correct = values.pop((q, i))
            by_question[q] += int(correct)
            if draws == 8:
                pos = r["question_position"]
                require(0 <= pos < expected and order[pos] == q, "draw order")
                require(20261203 + 8 * pos + i == r["sampling_seed"], "draw seed")
            require(r["finish_reason"] in ("length", "stop"), "unexpected finish")
            counts.update(correct=int(correct), output_tokens=len(r["token_ids"]), length_cap=int(r["length_capped"]))
        require(not values and set(by_question) == ids, "unmatched records")
        accuracy = counts["correct"] / total
        require(same(accuracy, report["primary_accuracy"]) and same(accuracy, summary["accuracy"]), "accuracy")
        require(same(counts["output_tokens"] / total, summary["mean_completion_tokens"]), "token count")
        require(same(counts["length_cap"] / total, summary["length_cap_rate"]), "length cap")
        if draws == 8:
            questions = read("scores/QUESTIONS.json")
            require(len(questions) == expected and all(by_question[v["id"]] == 8 * v["p"] for v in questions),
                    "per-question sample rate")
        return dict(questions=expected, responses=total, accuracy_pct=100 * accuracy, **counts)


def choices(path, meta):
    records = list(map(json.loads, path.read_bytes().splitlines()))
    require(len(records) == 1572 and meta["choices_sha256"] == digest(path.read_bytes()), "choices file")
    strict = tolerant = capped = tokens = 0
    allowed = {"valid_box", "invalid_box", "length_limit", "explicit_letter", "exact_option_text",
               "unresolved", "conflicting"}
    for i, r in enumerate(records):
        require(set(r) == FIELDS and r["id"] == f"logiqa/test/{i:05d}" and r["draw"] == 0, "choice schema")
        c, n = r["recognition_category"], r["output_tokens"]
        require(c in allowed and type(n) is int and 0 <= n <= 4096, "category or length")
        require(r["gold"] in list("ABCD") and all(r[k] in [None, *"ABCD"] for k in
                ("recognized_letter", "strict_prediction")), "non-letter data")
        require(c != "length_limit" or n == 4096, "length-limited record")
        ok = c != "length_limit" and r["gold"] == r["strict_prediction"]
        strict += ok
        tolerant += ok or (c in {"explicit_letter", "exact_option_text"} and r["gold"] == r["recognized_letter"])
        capped += c == "length_limit"
        tokens += n
    scores = meta["scores"]
    require((strict, tolerant, capped, tokens) == (scores["strict_correct"], scores["tolerant_correct"],
            scores["length_limit"], scores["total_output_tokens"]), "B4 score mismatch")
    return dict(questions=1572, responses=1572, strict_correct=strict, tolerant_correct=tolerant,
                length_cap=capped, output_tokens=tokens)


def inspect(root, key, row):
    science = A if row["block"] in ("h5", "f1", "t2") else B
    if row["block"] == "m1":
        science, = [h for model, h in M1_COMMITS.items() if key.startswith("m1_" + model + "_math_")]
    require(row["launch"] == row["clearance"] and row["launch"]["target_commit"] == science, "launch clearance")
    require(row["status"] == row["clearance"]["verdict"] == "accepted", "unreviewed endpoint")
    require(row["science_commit"] == row["clearance"]["target_commit"] == science, "checkout differs")
    receipt = checked(root, row["receipt"])
    record = load(receipt)
    require(record["cell"] == key and record["launch"] == row["launch"], "endpoint identity")
    train = record["phase_records"]["train"]
    smoke = train["smoke"]
    refs = list(smoke["reference_losses"].values())
    require(train["first_loss"] == smoke["observed"] and smoke["pass"] is (True if refs else None), "smoke verdict")
    require(all(abs(x - train["first_loss"]) <= 0.00020000001 for x in refs), "first loss discrepancy")
    for volume in ("training", "evaluation"):
        disk = train["storage"]
        require(disk[volume + "_free_bytes"] >= disk[volume + "_required_bytes"], "storage check")
    phases = ["train", "greedy"] + (["sampled"] if row["block"] in ("h5", "f1") else [])
    last = ""
    for p in phases:
        v = record["phase_records"][p]
        require(v["device"] == train["device"] and v["gpu_uuid"] == DEVICES[v["device"]], "device mismatch")
        if row["block"] == "m1":
            require(row["physical_index"] == v["device"] and row["gpu_uuid"] == v["gpu_uuid"], "M1 index")
        if row["block"] in ("h5", "t2", "f1") or (row["block"] == "m1" and science == B):
            require(v["device"] == 0, "numeric arm on unauthorized device")
        require(record["routes"][p]["physical_index"] == v["device"], "route index")
        require(record["routes"][p]["expected_gpu_uuid"] == v["gpu_uuid"], "route UUID")
        require(last <= v["started_utc"] <= v["completed_utc"] and v["returncode"] == 0, "phase order")
        require(v["science"] == science and record["routes"][p]["git_head"] == science, "phase commit mismatch")
        last = v["completed_utc"]
    retirement = load(receipt.with_name("RETIREMENT.json"))
    require(retirement["endpoint"] == key and retirement["run_name"] == train["name"] == row["training_run_id"],
            "retired endpoint")
    require(retirement["git_tree_and_native_sha256_verified"] and retirement["commit_verified"], "release proof")
    require(retirement["weights"] and last <= retirement["started_utc"] <= retirement["completed_utc"], "retirement time")
    for w in retirement["weights"]:
        events = [event for event in retirement["actions"] if event["shard"] == w["path"]]
        require([e["action"] for e in events] == ["before_unlink", "removed"], "shard events")
        require(retirement["started_utc"] <= events[0]["utc"] <= events[1]["utc"] <= retirement["completed_utc"],
                "shard removal times")
    expected = {k: v["sha256"] for k, v in {**row["evidence"], "receipt": row["receipt"]}.items()}
    require(retirement["published_sha256"] == expected, "released hashes")
    paths = {k: checked(root, ref) for k, ref in row["evidence"].items()}
    if key.startswith("b4_"):
        meta = load(paths["metrics"])
        require(set(paths) == {"metrics", "choices"} and meta["science_commit"] == science, "B4 public files")
        require(meta["first_step_loss"] == train["first_loss"] and meta["training_steps"] == train["training_steps"],
                "B4 training")
        require(meta["private_raw_sha256"] == record["phase_records"]["greedy"]["raw_sha256"], "B4 raw binding")
        return {"greedy": choices(paths["choices"], meta)}
    require(set(paths) == set(phases[1:]), "unexpected evaluation phases")
    return {p: numeric(paths[p], p, row, record) for p in paths}


def recount(results):
    answers = {}
    for root in (results, results / "b4"):
        if not (root / "INDEX.json").exists():
            continue
        for key, row in load(root / "INDEX.json")["endpoints"].items():
            require(key not in answers, "duplicate cell")
            answers[key] = inspect(root, key, row)
    require(answers, "no endpoints")
    return {"cells": len(answers), "evaluations": sum(map(len, answers.values())),
            "responses": sum(r["responses"] for a in answers.values() for r in a.values()), "recount": answers}


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    print(json.dumps(recount(root), indent=2, sort_keys=True, allow_nan=False))
