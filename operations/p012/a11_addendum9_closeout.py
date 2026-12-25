"""Offline C1 closeout. Reconstruct the admitted grid and per-question counts without ANALYSIS.json."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

SCIENCE = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
PROTOCOL = "29c90cacc67c09bf7a72e7457857d9a206b43e03"
REPO = Path(__file__).resolve().parents[2]
B = REPO / "reports/p012_20261111/amendment11_addendum9_review_b_v2"
B_HASH = "a9b485b452eff671dbe8c6e6df728b7131ff20e963274bfe176f189909bf87e3"
MODELS = ("qwen_instruct", "llama_instruct")
DRAWS = (20261203, 20261204, 20261205)
RATES = {"gsm8k": (1e-6, 3e-6, 1e-5), "math": (3e-7, 1e-6, 3e-6)}
EXTEND = {"gsm8k": {1e-6: 3e-7, 1e-5: 3e-5}, "math": {3e-7: 1e-7, 3e-6: 1e-5}}
EPOCHS = {"L": (2,), "P": (2,), "K8": (2,), "R": (2, 4, 8, 16)}


def check(value, reason):
    if not value:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def read(path):
    check(path.is_file() and not path.is_symlink(), f"Missing or aliased {path.name}")
    return path.read_bytes()


@lru_cache(None)
def frozen():
    data = read(B / "BINDINGS.json")
    check(digest(data) == B_HASH, "Unrecognized review B")
    meta = json.loads(data)
    inputs = {}
    for name, expected in meta["input_sha256"].items():
        payload = read(REPO / name)
        check(digest(payload) == expected, "Review input changed")
        inputs[Path(name).name] = json.loads(payload)
    checks = {}
    for spec in inputs["CHECKS.json"]:
        spec.pop("historical_manifest_sha256")
        checks[spec["model"], spec["task"], spec["draw"], spec["cell"], spec["lr"]] = spec
    return checks, inputs["ENDPOINTS.json"], inputs["DATA.json"]["tasks"], meta["source_sha256"]


def inspect_training(files, sig, spec, req, source, receipt):
    run = sig["run"]
    manifest = json.loads(files["training/MANIFEST.json"])
    sources = frozen()[3]
    check(manifest["code_commit"] == SCIENCE and manifest["protocol"] == PROTOCOL
          and manifest["run_id"] == run and manifest["c1"] == spec and manifest["config"] == spec["config"]
          and manifest["dataset"] == spec["data"] and manifest["dose"] == spec["dose"]
          and manifest["launcher_sha256"] == sources["experiments/p012/a11_addendum9.py"]
          and manifest["native_manifest_sha256"] == sig["training_manifest_sha256"]
          and manifest["deterministic_torch"] and manifest["deterministic_cudnn"]
          and not manifest["control_only"], "Training manifest drift")
    check(json.loads(files["training/STATUS.json"]) == dict(success=True, run_id=run), "Failed training")
    if run != source:
        check(manifest["source_run"] == source and manifest["step"] == req["epoch"]*64
              and manifest["epoch"] == req["epoch"], "Wrong intermediate checkpoint")
    state = files["training/checkpoint/trainer_state.json"]
    history = json.loads(state)
    n = spec["dose"]["expected_updates"]
    curve = [r for r in history["log_history"] if "loss" in r]
    smoke = json.loads(files["training/SMOKE.json"])
    check(history["global_step"] == history["max_steps"] == n and [r["step"] for r in curve] == list(range(1,n+1))
          and smoke["observed"] == curve[0]["loss"] and smoke["s1"] == spec["s1_first_loss"], "Invalid loss trace")
    if smoke["s1"] is not None:
        check(smoke["passed"] is True and abs(Decimal(str(smoke["observed"]))-Decimal(str(smoke["s1"]))) <= Decimal(".0002"),
              "S1 mismatch")
    if spec["is_control_pair"]:
        proof = json.loads(files["training/CONTROL_PASS.json"])
        check(proof["pass"] and proof["saved"] == source and proof["saved_state_sha256"] == digest(state)
              and proof["saved_losses"] == [r["loss"] for r in curve[:128]]
              and len(proof["reference_losses"]) == 128 and all(
                abs(Decimal(str(a))-Decimal(str(b))) <= Decimal(".0002")
                for a,b in zip(proof["saved_losses"], proof["reference_losses"])), "Control mismatch")
    listing = files["training/CHECKPOINT_FILES.json"]
    entries = json.loads(listing)
    shards = [x for x in entries if re.fullmatch(r"model(?:-\d{5}-of-\d{5})?\.safetensors", x["path"])]
    tokenizers = [x for x in entries if x["path"] in {"tokenizer.json","tokenizer_config.json","merges.txt",
                                                       "vocab.json","added_tokens.json"}]
    check(shards and digest(listing) == sig["checkpoint_manifest_sha256"]
          and receipt["shards"] == shards and receipt["tokenizers_kept_by_digest"] == tokenizers
          and len({x["path"] for x in entries}) == len(entries)
          and receipt["retired_bytes"] == sum(x["bytes"] for x in shards)
          and re.fullmatch("[0-9a-f]{40}", receipt["commit"])
          and all(receipt[k] == sig[k] for k in ("name","run","zip_sha256","row_sha256",
                    "checkpoint_manifest_sha256","training_manifest_sha256")), "Retirement mismatch")
    return dict(training_state_sha256=digest(state), source_manifest_sha256=manifest.get("source_manifest_sha256",
                manifest["native_manifest_sha256"]), boundary_sha256=manifest["boundary_sha256"])


def inspect_stage(files, sig, req, stage, receipt):
    gen, scored = stage+"/generation/", stage+"/scores/"
    g = json.loads(files[gen+"MANIFEST.json"])
    done = json.loads(files[gen+"GENERATION_COMPLETE.json"])
    scores = json.loads(files[scored+"MANIFEST.json"])
    summary = json.loads(files[scored+"SUMMARY.json"])
    raw, labels = files[gen+"raw.jsonl"], files[scored+"labels.jsonl"]
    _, endpoints, tasks, sources = frozen()
    contract = endpoints[req["model"]+"_"+req["task"]]
    val = stage == "validation"
    count, n = (500 if val else contract["questions"]), (8 if stage=="sampled" else 1)
    cfg = dict(contract["sampled_config" if n==8 else "greedy_config"])
    source = tasks[req["task"]]["holdout500"]["sha256"] if val else contract["test_sha256"]
    if sig["run"]:
        cfg.update(model="checkpoint:"+sig["run"], training_run_id=sig["run"],
                   checkpoint_manifest_sha256=sig["checkpoint_manifest_sha256"])
        proof = g["checkpoint_verification"]
        check(proof["training_run_id"] == sig["run"] and proof["final_weights"] == receipt["shards"]
              and all(proof[k] == sig[k] for k in ("checkpoint_manifest_sha256","training_manifest_sha256"))
              and done["native_raw_sha256"] == next(x["raw_sha256"] for x in receipt["native_streams"]
                                                    if x["endpoint"]==stage), "Wrong evaluated weights or native stream")
    check(g["config"] == cfg and g["code_commit"] == scores["code_commit"] == SCIENCE
          and g["source_sha256"] == sources["experiments/p012/a11_addendum9_eval.py"]
          and scores["scorer_sha256"] == sources["experiments/p012/scoring.py"]
          and scores["extraction_sha256"] == sources["experiments/p012/evaluation.py"]
          and g["chat_template_sha256"] == contract["template_sha256"]
          and g["input_sha256"] == scores["input_sha256"] == source
          and scores["generation_manifest_sha256"] == digest(files[gen+"MANIFEST.json"])
          and scores["raw_sha256"] == done["raw_sha256"] == digest(raw)
          and scores["native_raw_sha256"] == done["native_raw_sha256"]
          and scores["labels_sha256"] == digest(labels), "Evaluation evidence mismatch")
    check(done["requests"] == g["input_rows"] == summary["questions"] == count
          and done["draws"] == summary["responses"] == count*n, "Evaluation dose mismatch")
    ids, totals = [], {}
    for i,(a,b) in enumerate(zip(BytesIO(raw), BytesIO(labels), strict=True)):
        output, verdict = json.loads(a), json.loads(b)
        if i<count:
            ids.append(verdict["id"])
            totals[verdict["id"]] = 0
        key = (ids[i%count], i//count)
        check((output["id"],output["draw"]) == (verdict["id"],verdict["draw"]) == key and
              type(verdict["correct"]) is bool and (n == 1 or output["sampling_seed"] == 20261203+i%count*8+i//count),
              "Response and score misaligned")
        totals[key[0]] += verdict["correct"]
    check(len(totals) == count and i+1 == count*n and summary["accuracy"] == sum(totals.values())/(count*n),
          "Wrong scored counts")
    return totals, count*n, digest(json.dumps(ids).encode())


def verify_endpoint(base: Path, name: str) -> dict:
    check(re.fullmatch("[a-z0-9_]+", name), "Invalid endpoint name")
    binding = read(base/"bindings"/(name+".json"))
    sig = json.loads(binding)
    archive = read(base/"evidence"/(name+".zip"))
    check(sig["name"]==name and sig["code_commit"]==SCIENCE and sig["protocol"]==PROTOCOL
          and digest(archive)==sig["zip_sha256"] and len(archive)==sig["zip_bytes"], "Archive binding mismatch")
    with ZipFile(BytesIO(archive)) as z:
        check(sorted(z.namelist())==sorted(sig["members_sha256"]), "Wrong archive members")
        files = {k:z.read(k) for k in z.namelist()}
    check(all(digest(v)==sig["members_sha256"][k] for k,v in files.items()), "Member hash mismatch")
    req = json.loads(files["REQUEST.json"])
    row = dict(req)
    stages, source, receipt, extra = ["validation"], None, {}, {}
    student, task = req["model"], req["task"]
    check(student in MODELS and task in RATES, "Unknown setting")
    if req["epoch"]:
        spec = frozen()[0][student,task,req["draw"],req["arm"],req["lr"]]
        check(req["attempt"] in (1,2) and req["epoch"] in EPOCHS[req["arm"]], "Wrong attempt or epoch")
        source = spec["run_id"][:-1]+str(req["attempt"])
        expected = source if req["epoch"]==EPOCHS[req["arm"]][-1] else source+"_step"+str(req["epoch"]*64)
        check(sig["run"] == expected, "Wrong run")
        path = Path(source)/str(req["epoch"])/"row.json"
        stages.append("greedy")
        if task=="gsm8k" and source==expected:
            stages.append("sampled")
        receipt = json.loads(read(base/"retirements"/(name+".json")))
        check([s["endpoint"] for s in receipt["native_streams"]]==stages, "Missing retained stream")
        extra = inspect_training(files, sig, spec, req, source, receipt)
    else:
        expected = f"base_{student}_{task}"
        path = Path(name)/"baseline.json"
        check(set(req)=={"model","task","epoch"} and sig["run"] is None, "Invalid baseline")
    check(name in (expected,expected+"_retry") and sig["endpoints"]==stages and sig["row_file"]==path.name,
          "Name or stage mismatch")
    payload = read(base/"rows"/path)
    check(payload==files[path.name] and digest(payload)==sig["row_sha256"], "Row binding mismatch")
    responses, orders = 0, {}
    for stage in stages:
        values, size, order = inspect_stage(files, sig, req, stage, receipt)
        responses += size
        orders[stage] = order
        if stage=="validation":
            row["val_correct"] = sum(values.values())
        else:
            row[stage] = values
    check(json.loads(payload)==row, "Row differs from per-question labels")
    return dict(name=name, passed=True, source=source, request=req, val_correct=row["val_correct"],
                row=str(path), binding_sha256=digest(binding), orders=orders, responses=responses,
                archive_bytes=len(archive), retired_bytes=receipt.get("retired_bytes",0), **extra)


def expected_grid(base, observed):
    expected, decisions = set(), set()
    for task, rates in RATES.items():
        for model in MODELS:
            for arm, epochs in EPOCHS.items():
                key = task, model, DRAWS[0], arm
                check(all((*key,r,epochs[-1]) in observed for r in rates), "Missing first-draw final row")
                counts = {r:observed[(*key,r,epochs[-1])]["val_correct"] for r in rates}
                best = min(rates, key=lambda r:(-counts[r],r))
                extension = EXTEND[task].get(best)
                file = f"{task}_{model}_{arm}.json"
                decisions.add(file)
                data = read(base/"decisions"/file)
                info = json.loads(data)
                check((info["task"],info["model"],info["cell"],info["draw"],info["extra_lr"]) ==
                      (task,model,arm,DRAWS[0],extension) and len(info["validation_correct"])==3 and
                      {float(r):v for r,v in info["validation_correct"].items()}==counts, "Decision mismatch")
                for d in DRAWS:
                    for r in rates + ((extension,) if extension else ()):
                        for epoch in epochs:
                            k = task,model,d,arm,r,epoch
                            expected.add(k)
                            check(k in observed, "Missing registered snapshot")
                            check(observed[k]["boundary_sha256"]==(digest(data) if r==extension else None),
                                  "Wrong boundary evidence")
    check(set(observed)==expected, "Unexpected snapshots")
    actual = {x.name for x in (base/"decisions").glob("*.json")} - {"FIRST_FORECAST.json"}
    check(actual==decisions, "Unexpected decision files")
    return expected


def verify_results(base: Path) -> dict:
    observed, baselines, lineage, orders, records = {}, set(), {}, {}, []
    names = sorted(x.stem for x in (base/"bindings").glob("*.json"))
    check(len(names)>=256, "Missing C1 endpoint bindings")
    for name in names:
        rec = verify_endpoint(base,name)
        records.append(rec)
        req = rec["request"]
        pair = req["task"], req["model"]
        for stage,order in rec["orders"].items():
            k = pair[0], stage=="validation"
            check(orders.setdefault(k,order)==order, "Input order changed")
        if not rec["source"]:
            check(pair not in baselines, "Duplicate baseline")
            baselines.add(pair)
            continue
        key = (*pair,req["draw"],req["arm"],req["lr"],req["epoch"])
        check(key not in observed, "Duplicate logical snapshot")
        observed[key] = rec
        identity = rec["source"],rec["training_state_sha256"],rec["source_manifest_sha256"]
        check(lineage.setdefault(key[:-1],identity)==identity, "Snapshots came from different training runs")
    check(baselines=={(t,m) for t in RATES for m in MODELS}, "Incomplete baseline grid")
    expected_grid(base, observed)
    check({p.stem for p in (base/"evidence").glob("*.zip")}==set(names)
          and {p.stem for p in (base/"retirements").glob("*.json")}=={x["name"] for x in observed.values()}
          and {p.relative_to(base/"rows").as_posix() for p in (base/"rows").rglob("*.json")}=={x["row"] for x in records},
          "Unexpected or missing result files")
    return dict(passed=True, science_commit=SCIENCE, protocol=PROTOCOL, training_runs=len(lineage),
                extra_training_runs=len(lineage)-144, trained_snapshots=len(observed), baselines=len(baselines),
                endpoints=len(records), decisions=16, by_task=dict(Counter(k[0] for k in observed)),
                bindings_digest=digest("".join(x["binding_sha256"] for x in records).encode()),
                **{k:sum(x[k] for x in records) for k in ("responses","archive_bytes","retired_bytes")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("name", nargs="?")
    a = parser.parse_args()
    print(json.dumps(verify_endpoint(a.base,a.name) if a.name else verify_results(a.base), indent=2))
