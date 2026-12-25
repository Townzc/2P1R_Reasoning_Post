"""Addendum 10. Finite S1/S2 queue, per-fit evidence and publication receipts.

The block caller owns admission, budget, GPU lock and timing. Run the CPU-only
simulation with "simulate". The independent publisher uses verify_packet()
and the same commit/row/archive proof as C1 before issuing a retire ACK.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import fcntl
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import time
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from experiments.p012 import a11_addendum10_run as run
from experiments.p012.a11_addendum10_run import ROOT, REVIEW, require, tr, sha256_file, execution_commit
from operations.p012 import (a11_addendum9_evidence as ev, a11_addendum9_gate as gate,
                             a11_addendum10_analysis as analysis)
from operations.p012.a11_addendum9_evidence import encode, publish, sha, blob

MODULE = "experiments.p012.a11_addendum10_run"
INFRA = ("cuda driver error", "cuda error: out of memory", "cuda out of memory", "no space left on device",
         "stale file handle", "input/output error", "nccl system error", "connection reset by peer",
         "transport endpoint is not connected")


class InfrastructureError(RuntimeError):
    """Only a recognized infrastructure failure consumes the single retry."""


def invoke(backend, phase, req, attempts):
    name = req["run_id"]
    attempt = attempts.get(name, 1)
    method = getattr(backend, phase)
    try:
        return method(req, attempt)
    except InfrastructureError:
        if attempt == 2:
            raise
        attempts[name] = 2
        return method(req, 2)


def block_gate(block, s1_rows=None):
    require(block in run.BLOCKS, "Unknown block")
    if block == "S1":
        return dict(run=True, reason="unconditional")
    return analysis.s2_gate(s1_rows or [])


def check_loss(req, value, seen):
    run.first_step(req, value)
    key = (req["model"], req["task"], req["data_sha256"])
    require(seen.setdefault(key, Decimal(str(value))) == Decimal(str(value)),
            "Same input, seed and student produced different first-step losses")


def run_block(block, backend, *, s1_rows=None):
    """Process one admitted block. Persist each validation loser before proceeding."""
    eligibility = block_gate(block, s1_rows)
    if not eligibility["run"]:
        return dict(block=block, gate=eligibility, rows=[], decisions=[], retries=[])
    requests = run.requests()
    rows, decisions, attempts, seen = [], [], {}, {}
    for group in run.expected_groups():
        if group[0] != block:
            continue
        candidates = sorted((r for r in requests if run.group(r) == group), key=lambda r: r["lr"])
        current, counts, prefix = {}, {}, []
        for req in candidates:
            name = req["run_id"]
            result = invoke(backend, "train", req, attempts)
            check_loss(req, result["first_loss"], seen)
            row = dict(run.coordinates(req), val_correct=None, greedy=None, boxed=None)
            rows.append(row)
            current[name] = req, row
            if block == "S1":
                continue
            row["val_correct"] = counts[name] = invoke(backend, "validate", req, attempts)
            prefix.append(req)
            proof = run.decision(prefix, dict(counts))
            for loser in list(current):
                if loser != proof["winner"]:
                    old, old_row = current.pop(loser)
                    backend.retire(old, old_row, proof)
        (chosen, row), = current.values()
        proof = None
        if block != "S1":
            proof = run.decision(candidates, counts)
            rates = {r["lr"]: counts[r["run_id"]] for r in candidates}
            require(proof["complete"] and chosen["run_id"] == proof["winner"]
                    and chosen["lr"] == analysis.select_rate(rates), "Independent selectors disagree")
            backend.select(chosen, proof)
            decisions.append(proof)
        answer = invoke(backend, "test", chosen, attempts)
        greedy, boxed = answer["greedy"], answer["boxed"]
        require(len(greedy) == run.c1.COUNTS[chosen["task"]] and set(greedy) == set(boxed)
                and all(0 <= greedy[i] <= boxed[i] <= 1 and type(greedy[i]) is type(boxed[i]) is int
                        for i in greedy), "Incomplete or inconsistent test labels")
        row.update(greedy=greedy, boxed=boxed)
        backend.retire(chosen, row, proof)
    return dict(block=block, gate=eligibility, rows=rows, decisions=decisions, retries=sorted(attempts))


class Simulation:
    """Synthetic validation counts exercise a tie, replacement and an early leader."""
    def __init__(self):
        self.events, self.live, self.decisions = [], set(), {}
        self.high_water = 0

    def log(self, req, event, **details):
        self.events.append(dict(run_id=req["run_id"], event=event, live=len(self.live), **details))
        self.high_water = max(self.high_water, len(self.live))

    def train(self, req, attempt):
        require(req["run_id"] not in self.live and len(self.live) < 2, "Unexpected retained model")
        self.live.add(req["run_id"])
        self.log(req, "train", attempt=attempt, steps=req["steps"])
        return {"first_loss": req["first_loss"] if req["first_loss"] is not None else 0.5}

    def validate(self, req, attempt):
        require(req["block"] != "S1" and req["run_id"] in self.live, "Unexpected validation")
        choices = ((101, 101, 100), (99, 101, 101), (99, 100, 102))
        hits = choices[len(self.decisions) % 3][run.RATES.index(req["lr"])]
        self.log(req, "validation", val_correct=hits, attempt=attempt)
        return hits

    def select(self, req, proof):
        require(self.live == {proof["winner"]} and proof["complete"], "Wrong live model at selection")
        self.decisions[run.group(req)] = proof["winner"]
        self.log(req, "select", counts=proof["counts"])

    def test(self, req, attempt):
        require(self.live == {req["run_id"]} and (req["block"] == "S1" or
                self.decisions.get(run.group(req)) == req["run_id"]), "Test leakage")
        self.log(req, "test", attempt=attempt)
        ids = self.ids[req["task"]]
        return dict(greedy={q:int(i < len(ids)//2) for i,q in enumerate(ids)}, boxed={q:1 for q in ids})

    def retire(self, req, row, proof):
        self.log(req, "publish_and_verify", tested=row["greedy"] is not None)
        self.live.remove(req["run_id"])
        self.log(req, "retire")


def simulate():
    rows = None
    output = dict(synthetic=True, amendment=run.AMENDMENT, requests_sha256=sha256_file(run.REQUESTS), blocks={})
    for block in run.BLOCKS:
        sim = Simulation()
        sim.ids = tr.read(REVIEW / "REFERENCES.json")["ids"]
        result = run_block(block, sim, s1_rows=rows)
        if block == "S1":
            rows = result["rows"]
        counts = Counter(e["event"] for e in sim.events)
        expected = {"S1": (12,0,12), "S2": (27,27,9)}[block]
        require(tuple(counts[k] for k in ("train", "validation", "test")) == expected
                and counts["retire"] == counts["publish_and_verify"] == counts["train"] and not sim.live,
                "Incomplete CPU simulation")
        output["blocks"][block] = dict(counts=dict(counts), peak_live_models=sim.high_water,
            gate=result["gate"], decisions=result["decisions"], events=sim.events)
    return output


def registration(name):
    found = [r for r in run.requests() if r["run_id"] == name]
    require(len(found) == 1, "Unknown Addendum 10 request")
    return found[0]


def timing(folder, phase, attempt, code):
    record = tr.read(folder / "TIMING.json")
    require(record["code_commit"] == code and record["device_index"] == 0 and record["wall_seconds"] > 0,
            "Timing revision or device mismatch")
    return dict(phase=phase, attempt=attempt, wall_seconds=record["wall_seconds"],
                peak_gpu_memory_MiB_sampled=record["peak_gpu_memory_MiB_sampled"],
                code_commit=code, success=record["success"])


def done(root, req, phase, code):
    folder = run.successful(root, req, phase)
    info = tr.read(folder / "DONE.json")
    target = "CHECKPOINT_FILES.json" if phase == "train" else "RESULT.json"
    require(info["code_commit"] == code and info["phase"] == phase
            and folder == run.path_for(root, req, phase, info["attempt"])
            and info["output_sha256"] == sha256_file(folder / target)
            and tr.read(folder / "REQUEST.json") == req, "Successful phase drift")
    return folder


class HostBackend:
    """Host-only adapter. No launch is performed by the review simulation."""
    def __init__(self, root=ROOT):
        require(root == ROOT and not root.is_symlink(), "Production storage must be the isolated Addendum 10 root")
        self.root = root
        self.code = execution_commit()
        for key in ("jobs", "completed", "archive", "receipts"):
            ev.directory(root, key, create=True)
        ev.directory(root.parent, "training", "a10", create=True)

    def phase(self, req, phase, attempt):
        root = self.root
        work = run.path_for(root, req, phase, attempt)
        if (work / "DONE.json").is_file():
            return done(root, req, phase, self.code)
        if (work / "FAILURE.json").is_file():
            fail = tr.read(work / "FAILURE.json")
            require(fail["reason"] in INFRA and fail["code_commit"] == self.code
                    and tr.read(work / "REQUEST.json") == req, "Unrecognized failed attempt")
            raise InfrastructureError(fail["reason"])
        require(not work.exists(), "Unfinished attempt requires inspection")
        gate.admit(10 if phase == "train" else 0)
        work.mkdir(parents=True)
        tr.save(work / "REQUEST.json", req)
        training = phase == "train"
        env = gate.environment("train" if training else "eval")
        python = gate.PY["train" if training else "eval"]
        launch = [python, "-B", "-m", MODULE]
        tail = [req["run_id"], phase, str(attempt)]
        worker = launch + ["train" if training else "generate"] + tail
        if not training:
            worker = [python, "-B", "-m", "operations.p012.a11_gpu_exec", "--worker", "0",
                      gate.device_uuid(0), *worker]
        tag = "training" if training else "generation"
        old = os.environ.copy()
        try:
            os.environ.clear()
            os.environ.update(env)
            tr.launch(work, tag, worker, 0, "GPU-1")
            if not training:
                with (work / "score.log").open("x") as log:
                    subprocess.run(launch + ["score"] + tail, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   check=True)
        except subprocess.CalledProcessError:
            if (work / "SCIENTIFIC_FAILURE.json").exists():
                raise ValueError("Scientific check failed, preserve evidence and stop") from None
            log = work / ("score.log" if (work / "score.log").exists() else tag + ".log")
            text = log.read_text(errors="replace")[-8192:].lower()
            reason = next((s for s in INFRA if s in text), None)
            if not reason:
                raise
            tr.save(work / "FAILURE.json", dict(phase=phase, attempt=attempt, code_commit=self.code,
                    reason=reason, log_sha256=sha256_file(log)))
            raise InfrastructureError(reason) from None
        finally:
            os.environ.clear()
            os.environ.update(old)
        target = "CHECKPOINT_FILES.json" if training else "RESULT.json"
        require(timing(work, phase, attempt, self.code)["success"], "Missing successful GPU phase")
        tr.save(work / "DONE.json", dict(code_commit=self.code, phase=phase, attempt=attempt,
                                        output_sha256=sha256_file(work / target)))
        return done(root, req, phase, self.code)

    def train(self, req, attempt):
        path = self.phase(req, "train", attempt)
        state = tr.read(path / "checkpoint/trainer_state.json")
        value = tr.losses(state, req["steps"])[0]
        require(tr.read(path / "SMOKE.json") == run.first_step(req, value), "First-step evidence changed")
        return dict(first_loss=value)

    def validate(self, req, attempt):
        return tr.read(self.phase(req, "validation", attempt) / "RESULT.json")["val_correct"]

    def select(self, req, proof):
        publish(self.root / "jobs" / req["run_id"] / "SELECTION.json", encode(proof))
        run.authorize_test(self.root, req)

    def test(self, req, attempt):
        run.authorize_test(self.root, req)
        return tr.read(self.phase(req, "test", attempt) / "RESULT.json")

    def retire(self, req, row, proof):
        # No live generation or validation work uses these weights after this point.
        name = req["run_id"]
        ready = self.root / "completed" / (name + ".json")
        receipt = self.root / "receipts" / (name + ".json")
        if not ready.exists():
            package(self.root, req, row, proof)
        signal = tr.read(ready)
        require(signal["code_commit"] == self.code and signal["row_sha256"] == sha(encode(row))
                and signal["decision_sha256"] == sha(encode(proof)), "Changed release on resume")
        while not receipt.is_file():
            if (self.root.parent / "HOLD").exists():
                raise RuntimeError("Publisher hold, keep pending checkpoint")
            time.sleep(2)
        ack = tr.read(receipt)
        require(all(ack[k] == signal[k] for k in ("name", "run", "zip_sha256", "row_sha256",
                "checkpoint_manifest_sha256", "training_manifest_sha256"))
                and re.fullmatch("[0-9a-f]{40}", ack["commit"]), "Unbound retirement")


def stages(req, proof):
    if req["block"] == "S1":
        require(proof is None, "S1 may not select on validation")
        return ["test"]
    require(type(proof) is dict and req["run_id"] in proof["counts"], "Missing decision")
    candidates = [r for r in run.requests() if run.group(req) == run.group(r) and r["run_id"] in proof["counts"]]
    require(run.decision(candidates, proof["counts"]) == proof, "Decision differs from validation")
    if req["run_id"] == proof["winner"]:
        require(proof["complete"], "Premature test release")
        return ["validation", "test"]
    return ["validation"]


def build_files(root, req, row, proof):
    """Bind retained native records and produce a text-free training manifest."""
    name = req["run_id"]
    work = run.successful(root, req, "train")
    code = tr.read(work / "MANIFEST.json")["code_commit"]
    phases = stages(req, proof)
    if proof:
        for candidate, hits in proof["counts"].items():
            other = done(root, registration(candidate), "validation", code)
            require(tr.read(other / "RESULT.json")["val_correct"] == hits, "Validation evidence changed")
        if "test" in phases:
            run.authorize_test(root, req)
        else:
            require(not any(run.path_for(root, req, "test", a).exists() for a in (1, 2)), "Loser tested")
    files = {"row.json": encode(row), "decision.json": encode(proof)}
    attempts = []
    for phase in ("train", *phases):
        folder = done(root, req, phase, code)
        for a in (1, 2):
            p = run.path_for(root, req, phase, a)
            if not p.exists():
                continue
            stats = timing(p, phase, a, code)
            if p != folder:
                stats["failure"] = tr.read(p / "FAILURE.json")
            attempts.append(stats)
    files["timing.json"] = encode(attempts)
    for member in ("STATUS.json", "MANIFEST.json", "SMOKE.json", "CHECKPOINT_FILES.json",
                   "checkpoint/trainer_state.json"):
        files["training/" + member] = blob(work / member)
    require(sha256_file(work / "inputs/examples.jsonl") == req["data_sha256"], "Native data drift")
    train_sha = sha(files["training/MANIFEST.json"])
    ckpt_sha = sha(files["training/CHECKPOINT_FILES.json"])
    for phase in phases:
        folder = run.successful(root, req, phase)
        _, commit = ev.endpoint(folder, phase, req, work.name, train_sha, ckpt_sha, files)
        require(commit == code, "Evaluation revision changed")
    signal = dict(name=name, run=work.name, block=req["block"], code_commit=code, protocol=analysis.PROTOCOL, amendment=run.AMENDMENT,
                  row_file="row.json", row_sha256=sha(files["row.json"]), decision_sha256=sha(files["decision.json"]),
                  training_manifest_sha256=train_sha, checkpoint_manifest_sha256=ckpt_sha, endpoints=phases,
                  gpu_seconds=math.fsum(x["wall_seconds"] for x in attempts),
                  members_sha256={k:sha(v) for k,v in files.items()})
    return files, signal


def package(root, req, row, proof):
    files, sig = build_files(root, req, row, proof)
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        for k, v in sorted(files.items()):
            z.writestr(ZipInfo(k), v, compress_type=ZIP_DEFLATED, compresslevel=4)
    raw = stream.getvalue()
    sig.update(zip_bytes=len(raw), zip_sha256=sha(raw))
    verify_packet(raw, sig)
    publish(root / "archive" / (req["run_id"] + ".zip"), raw)
    publish(root / "completed" / (req["run_id"] + ".json"), encode(sig))
    return sig


def check_timings(attempts, phases, sig):
    expected = ["train", *phases]
    require([r["phase"] for r in attempts if "failure" not in r] == expected
            and len(attempts) <= len(expected)+1, "Missing phase or excess retries")
    attempt, i = 1, 0
    for row in attempts:
        require(i < len(expected) and row["phase"] == expected[i] and row["attempt"] == attempt
                and row["code_commit"] == sig["code_commit"] and math.isfinite(row["wall_seconds"])
                and row["wall_seconds"] > 0, "Wrong timing or retry order")
        if "failure" in row:
            failure = row["failure"]
            require(attempt == 1 and failure["reason"] in INFRA and
                    all(failure[k] == row[k] for k in ("phase", "attempt", "code_commit"))
                    and re.fullmatch("[0-9a-f]{64}", failure["log_sha256"]), "Invalid retry record")
            attempt += 1
        else:
            require(row["success"] is True, "Unsuccessful training or generation")
            if row["phase"] == "train":
                require(sig["run"] == sig["name"] + ("_retry" if attempt == 2 else ""),
                        "Training attempt differs")
            i += 1
    require(i == len(expected) and math.fsum(r["wall_seconds"] for r in attempts) == sig["gpu_seconds"],
            "Unaccounted GPU time")


def verify_packet(archive: bytes, signal: dict) -> dict:
    """Independently recover the analysis row from the bound public ZIP."""
    sig = signal
    req = registration(sig["name"])
    ev.check_zip(archive, sig)
    with ZipFile(BytesIO(archive)) as z:
        files = {k:z.read(k) for k in z.namelist()}
    require(all(not ev.SENSITIVE.search(v) for v in files.values()), "Private material in Addendum 10")
    proof = json.loads(files["decision.json"])
    phases = stages(req, proof)
    wanted = {"row.json", "decision.json", "timing.json", "training/STATUS.json", "training/MANIFEST.json",
              "training/CHECKPOINT_FILES.json", "training/SMOKE.json", "training/checkpoint/trainer_state.json"}
    for phase in phases:
        wanted.update(phase + "/" + member for member in ("generation/raw.jsonl", "generation/MANIFEST.json",
            "generation/GENERATION_COMPLETE.json", "generation/timing.jsonl", "scores/labels.jsonl",
            "scores/MANIFEST.json", "scores/SUMMARY.json"))
    require(set(files) == wanted and sig["block"] == req["block"] and sig["endpoints"] == phases
            and sig["protocol"] == analysis.PROTOCOL and sig["amendment"] == run.AMENDMENT and sig["row_file"] == "row.json"
            and sig["decision_sha256"] == sha(files["decision.json"])
            and re.fullmatch("[a-f0-9]{40}", sig["code_commit"]), "Invalid Addendum 10 packet")
    check_timings(json.loads(files["timing.json"]), phases, sig)
    m = json.loads(files["training/MANIFEST.json"])
    inventory = json.loads(files["training/CHECKPOINT_FILES.json"])
    shards = [x for x in inventory if ev.SHARD.fullmatch(x["path"])]
    require(shards and all(re.fullmatch("[0-9a-f]{64}", x["sha256"]) and x["bytes"] > 0 and
            Path(x["path"]).name == x["path"] for x in inventory)
            and len(inventory) == len({v["path"] for v in inventory})
            and sig["checkpoint_manifest_sha256"] == sha(files["training/CHECKPOINT_FILES.json"])
            and sig["training_manifest_sha256"] == sha(files["training/MANIFEST.json"])
            and json.loads(files["training/STATUS.json"]) == dict(run_id=sig["run"], success=True)
            and m["run_id"] == sig["run"] and m["request"] == req and m["model"] == run.model_for(req)
            and m["code_commit"] == sig["code_commit"] and m["versions"] == tr.VERSIONS
            and m["requests_sha256"] == sha256_file(run.REQUESTS) and m["source_sha256"] == sha256_file(Path(run.__file__))
            and m["deterministic_env"] == tr.DETERMINISTIC_ENV and m["llamafactory_commit"] == tr.LI_COMMIT
            and m["intermediate_steps"] == [] and 0 < m["maximum_full_tokens"] <= 4096,
            "Training manifest or checkpoint mismatch")
    state = json.loads(files["training/checkpoint/trainer_state.json"])
    losses = tr.losses(state, req["steps"])
    require(state["max_steps"] == req["steps"] and all(math.isfinite(v) for v in losses)
            and run.first_step(req, losses[0]) == json.loads(files["training/SMOKE.json"]),
            "Invalid training history")
    row = dict(run.coordinates(req), val_correct=None, greedy=None, boxed=None)
    for phase in phases:
        prefix = phase + "/generation/"
        scores = phase + "/scores/"
        raw, labels = files[prefix+"raw.jsonl"], files[scores+"labels.jsonl"]
        gen = json.loads(files[prefix+"MANIFEST.json"])
        complete = json.loads(files[prefix+"GENERATION_COMPLETE.json"])
        score = json.loads(files[scores+"MANIFEST.json"])
        summary = json.loads(files[scores+"SUMMARY.json"])
        cfg, _, count, digest = run.endpoint(req, phase)
        binding = gen["checkpoint_verification"]
        expected = dict(run.asdict(cfg), model="checkpoint:"+sig["run"], training_run_id=sig["run"],
                        checkpoint_manifest_sha256=sig["checkpoint_manifest_sha256"])
        require(gen["phase"] == phase and gen["config"] == expected and gen["versions"] == run.grid.EVAL_VERSIONS
                and gen["source_sha256"] == m["source_sha256"]
                and gen["chat_template_sha256"] == sha256_file(Path(cfg.chat_template_file))
                and binding["training_run_id"] == sig["run"] and binding["final_weights"] == shards
                and binding["training_manifest_sha256"] == sig["training_manifest_sha256"]
                and binding["checkpoint_manifest_sha256"] == sig["checkpoint_manifest_sha256"]
                and gen["code_commit"] == score["code_commit"] == sig["code_commit"]
                and gen["input_sha256"] == score["input_sha256"] == digest
                and gen["input_rows"] == complete["requests"] == complete["draws"] == summary["questions"] == count
                and score["generation_manifest_sha256"] == sha(files[prefix+"MANIFEST.json"])
                and score["raw_sha256"] == complete["raw_sha256"] == sha(raw)
                and score["native_raw_sha256"] == complete["native_raw_sha256"]
                and score["labels_sha256"] == sha(labels)
                and score["scorer_sha256"] == sha256_file(Path(run.__file__).with_name("scoring.py"))
                and score["extraction_sha256"] == sha256_file(Path(run.__file__).with_name("evaluation.py")),
                "Unbound generation or scores")
        answers = [json.loads(l) for l in BytesIO(raw)]
        require(len(answers) == count and all("prompt_token_ids" not in a and
                re.fullmatch("[0-9a-f]{64}", a["prompt_sha256"]) and a["finish_reason"] in ("length","stop")
                and len(a["token_ids"]) <= 4096 for a in answers), "Unexpected public response")
        if phase == "test":
            require([a["id"] for a in answers] == tr.read(REVIEW/"REFERENCES.json")["ids"][req["task"]],
                    "Wrong test IDs")
        row.update(run.metrics(phase, answers, answers, map(json.loads, BytesIO(labels))))
        hits = row["val_correct"] if phase == "validation" else sum(row["greedy"].values())
        require(hits/count == summary["accuracy"], "Incorrect endpoint total")
    if proof:
        require(proof["counts"][req["run_id"]] == row["val_correct"], "Selection count differs")
    require(files["row.json"] == encode(row), "Published analysis row differs")
    return row


def retire(root, name, commit, zip_sha256, row_sha256):
    """Validate the public proof and all native evidence before deleting A10 shards."""
    req = registration(name)
    require(re.fullmatch("[0-9a-f]{40}", commit), "Full publication commit required")
    target = ev.directory(root, "receipts")
    with (target / ".lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        sig = json.loads(blob(ev.directory(root, "completed") / (name+".json")))
        require((sig["name"], sig["zip_sha256"], sig["row_sha256"]) == (name, zip_sha256, row_sha256),
                "ACK differs from completion")
        ack = dict(name=name, run=sig["run"], block=req["block"], model=req["model"], commit=commit,
                   zip_sha256=zip_sha256, row_sha256=row_sha256, training_manifest_sha256=sig["training_manifest_sha256"],
                   checkpoint_manifest_sha256=sig["checkpoint_manifest_sha256"])
        dest = target / (name+".json")
        if dest.exists():
            record = json.loads(blob(dest))
            require(all(record[k] == val for k, val in ack.items()), "Conflicting ACK")
            return record
        archive = blob(ev.directory(root, "archive") / (name+".zip"))
        row = verify_packet(archive, sig)
        with ZipFile(BytesIO(archive)) as z:
            proof = json.loads(z.read("decision.json"))
        _, rebuilt = build_files(root, req, row, proof)
        require(rebuilt == {k:v for k,v in sig.items() if k not in ("zip_sha256", "zip_bytes")},
                "Native output differs from publication")
        work = ev.directory(root.parent, "training", "a10", ev.safe_name(sig["run"]))
        ckpt = ev.directory(work, "checkpoint")
        inventory = json.loads(blob(work / "CHECKPOINT_FILES.json"))
        intent = target / (name+".intent")
        shards, identities = ev.validate_shards(ckpt, inventory, intent.exists())
        require(set(x["path"] for x in inventory if x["path"] not in identities)
                <= {x["path"] for x in shards}, "Unexpected missing checkpoint file")
        plan = dict(ack, shards=shards, retired_bytes=sum(x["bytes"] for x in shards))
        publish(intent, encode(plan))
        fd = os.open(ckpt, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for entry in shards:
                key = entry["path"]
                if key not in identities:
                    continue
                s = os.stat(key, dir_fd=fd, follow_symlinks=False)
                require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and
                        (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) == identities[key],
                        "Weight shard changed after verification")
                os.unlink(key, dir_fd=fd)
            os.fsync(fd)
        finally:
            os.close(fd)
        from datetime import datetime, timezone
        record = dict(plan, retired_utc=datetime.now(timezone.utc).isoformat())
        publish(dest, encode(record))
        return record


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("simulate")
    ack = actions.add_parser("retire")
    for key in ("name", "commit", "zip_sha256", "row_sha256"):
        ack.add_argument(key)
    a = parser.parse_args()
    if a.action == "simulate":
        print(json.dumps(simulate(), indent=2, allow_nan=False))
    else:
        print(json.dumps(retire(ROOT, a.name, a.commit, a.zip_sha256, a.row_sha256)))


if __name__ == "__main__":
    main()
