"""Publish training, the registered evaluation stages and M1 as a single verified unit."""

from __future__ import annotations

import json
import math
import re
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_addendum14 as b
from operations.p012 import a11_note1_verify as note
from operations.p012.a11_addendum14 import (
    ROOT,
    encode,
    ev,
    evaluation,
    require,
    sha,
    tr,
)


def timing(folder, phase, revision):
    item = tr.read(folder / "TIMING.json")
    require(
        item["success"]
        and item["device_index"] == 0
        and item["phase"] == phase
        and item["code_commit"] == revision
        and item["wall_seconds"] > 0,
        "Failed or changed GPU job",
    )
    return encode(
        {
            k: item[k]
            for k in ("wall_seconds", "peak_gpu_memory_MiB_sampled", "code_commit", "success", "phase")
        }
    )


def members(root, name, run):
    require(root == ROOT, "Isolated B evidence only")
    folder = ev.directory(root, "evaluations", ev.safe_name(name))
    request = tr.read(folder / "REQUEST.json")
    req = b.lookup(request)
    epoch, attempt = request["epoch"], request["attempt"]
    source = b.run_id(*b.coordinate(req), attempt)
    require(name in (run, run + "_retry") and run == b.endpoint(req, epoch, attempt), "Wrong snapshot")
    files = {"REQUEST.json": ev.blob(folder / "REQUEST.json"), "row.json": ev.blob(folder / "row.json")}
    train_sha, ckpt_sha, code = ev.training_files(root, run, source, request, files)
    manifest = json.loads(files["training/MANIFEST.json"])
    require(
        manifest["c1"] == req
        and manifest["authority"] == b.PROTOCOL
        and manifest["admission_sha256"] == sha256_file(b.STATE / "B_START.json"),
        "Wrong B training source",
    )
    decision = None
    if req["cell"] == "L":
        files["SELECTION.json"] = ev.blob(folder / "SELECTION.json")
        decision = json.loads(files["SELECTION.json"])
    stages = b.stages(req, epoch, decision)
    expected = dict(request)
    for stage in stages:
        labels, commit = ev.endpoint(
            ev.directory(folder, stage), stage, request, run, train_sha, ckpt_sha, files
        )
        require(code == commit, "Mixed code revisions")
        if stage == "validation":
            expected["val_correct"] = sum(labels.values())
        else:
            expected[stage] = labels
    require(
        json.loads(files["row.json"]) == expected
        and ("sampled" in stages) == (folder / "sampled").exists()
        and (decision is None or decision == b.l_decision(req, expected["val_correct"])),
        "Labels or L gate disagree",
    )
    files["TIMING.json"] = timing(folder, "generation", code)
    job = ev.directory(root, "measurements", name)
    files["M1_TIMING.json"] = timing(job, "teacher_forcing", b.B3)
    files["M1_SOURCE.json"] = ev.blob(job / "SOURCE.json")
    note.verify_m1(job / "m1", b.M1, tr.FAMILIES[req["model"]], b.TASK, (req["draw"],), files)
    signal = dict(
        name=name,
        run=run,
        row_file="row.json",
        row_sha256=sha(files["row.json"]),
        checkpoint_manifest_sha256=ckpt_sha,
        training_manifest_sha256=train_sha,
        protocol=b.PROTOCOL,
        code_commit=code,
        admission_sha256=manifest["admission_sha256"],
        endpoints=stages,
        members_sha256={k: sha(v) for k, v in files.items()},
    )
    validate(files, signal, code, manifest["admission_sha256"])
    return files, signal


def check_curve(state, req):
    steps = req["dose"]["expected_updates"]
    curve = tr.losses(state, steps)
    history = [v for v in state["log_history"] if "loss" in v]
    require(
        state["max_steps"] == steps
        and all(math.isfinite(v) for v in curve)
        and all(
            math.isclose(
                x["learning_rate"],
                req["lr"] * (1 + math.cos(math.pi * x["step"] / steps)) / 2,
                abs_tol=1e-16,
                rel_tol=1e-10,
            )
            and x["epoch"] == x["step"] / 64
            for x in history
        ),
        "Incorrect B loss or cosine schedule",
    )
    return curve


def panel(files, stage, req, signal, private=None):
    def raw(k):
        return files[stage + "/" + k]

    def doc(k):
        return json.loads(raw(k))

    info = doc("generation/MANIFEST.json")
    scored = doc("scores/MANIFEST.json")
    done = doc("generation/GENERATION_COMPLETE.json")
    meta = tr.read(evaluation.REVIEW / "ENDPOINTS.json")[req["model"] + "_gsm8k"]
    n = 8 if stage == "sampled" else 1
    size = 500 if stage == "validation" else 1319
    spec = meta["sampled_config" if n == 8 else "greedy_config"]
    wanted = (
        tr.read(tr.DATA)["tasks"][b.TASK]["holdout500"]["sha256"]
        if stage == "validation"
        else meta["test_sha256"]
    )
    cfg = dict(
        spec,
        model="checkpoint:" + signal["run"],
        training_run_id=signal["run"],
        checkpoint_manifest_sha256=signal["checkpoint_manifest_sha256"],
    )
    evidence = info["checkpoint_verification"]
    require(
        info["config"] == cfg
        and info["input_rows"] == size
        and info["input_sha256"] == scored["input_sha256"] == wanted
        and info["code_commit"] == scored["code_commit"] == signal["code_commit"]
        and info["chat_template_sha256"] == meta["template_sha256"]
        and info["seed_rule"] == (meta["seed_rule"] if n == 8 else None)
        and info["source_sha256"] == sha256_file(Path(evaluation.__file__))
        and evidence["training_run_id"] == signal["run"]
        and evidence["training_manifest_sha256"] == signal["training_manifest_sha256"]
        and evidence["checkpoint_manifest_sha256"] == signal["checkpoint_manifest_sha256"],
        "Generation registration mismatch",
    )
    require(
        scored["labels_sha256"] == sha(raw("scores/labels.jsonl"))
        and scored["generation_manifest_sha256"] == sha(raw("generation/MANIFEST.json"))
        and done["draws"] == size * n
        and done["requests"] == size
        and done["native_raw_sha256"] == scored["native_raw_sha256"]
        and sha(raw("generation/raw.jsonl")) == done["raw_sha256"] == scored["raw_sha256"],
        "Broken generation chain",
    )
    originals = None
    if private is not None:
        from experiments.p012.scoring import label_response

        p = private / b.TASK / ("holdout500.jsonl" if stage == "validation" else "test.jsonl")
        require(sha256_file(p) == wanted, "Wrong private evaluation set")
        originals = [json.loads(line) for line in p.read_bytes().splitlines()]
        require(len(originals) == size, "Missing private questions")
    order = []
    totals = {}
    for i, (generation, label) in enumerate(
        zip(BytesIO(raw("generation/raw.jsonl")), BytesIO(raw("scores/labels.jsonl")), strict=True)
    ):
        value, z = json.loads(generation), json.loads(label)
        key = z["id"]
        if i < size:
            require(
                key not in totals and (stage == "validation" or key == f"gsm8k/test/{i:04d}"),
                "Question order changed",
            )
            totals[key] = 0
            order.append(key)
        require(
            i < size * n
            and key == order[i % size] == value["id"]
            and value["draw"] == z["draw"] == i // size
            and type(z["correct"]) is bool
            and not z["judge_applied"]
            and "prompt_token_ids" not in value
            and len(value["token_ids"]) <= 4096
            and (n == 1 or value["sampling_seed"] == 20261203 + 8 * (i % size) + i // size),
            "Unpaired labels or changed V1 seed",
        )
        if originals is not None:
            native = originals[i % size]
            replay = label_response(value["text"], native["gold"], "omi2", b.TASK)
            require(
                key == native["id"] and all(z[k] == v for k, v in replay.items()),
                "Independent offline score mismatch",
            )
        totals[key] += z["correct"]
    require(
        len(totals) == size
        and i + 1 == size * n
        and sum(totals.values()) / (size * n) == doc("scores/SUMMARY.json")["accuracy"],
        "Incorrect test total",
    )
    return totals


def validate(files, signal, release, ticket_sha, private=None):
    require(
        signal["protocol"] == b.PROTOCOL
        and signal["code_commit"] == cfull(release)
        and signal["row_file"] == "row.json"
        and signal["row_sha256"] == sha(files["row.json"])
        and signal["admission_sha256"] == ticket_sha
        and all(not ev.SENSITIVE.search(v) for v in files.values()),
        "Unbound or sensitive evidence",
    )

    def read(k):
        return json.loads(files[k])

    request = read("REQUEST.json")
    req = b.lookup(request)
    name, run = signal["name"], signal["run"]
    epoch, attempt = request["epoch"], request["attempt"]
    require(name in (run, run + "_retry") and run == b.endpoint(req, epoch, attempt), "Swapped endpoint")
    split = read("SELECTION.json") if req["cell"] == "L" else None
    stages = b.stages(req, epoch, split)
    require(stages == signal["endpoints"], "Unexpected evaluation stages")
    metadata = {
        "REQUEST.json",
        "TIMING.json",
        "row.json",
        "M1_TIMING.json",
        "M1_SOURCE.json",
        "training/MANIFEST.json",
        "training/STATUS.json",
        "training/CHECKPOINT_FILES.json",
        "training/SMOKE.json",
        "training/TIMING.json",
        "training/checkpoint/trainer_state.json",
    }
    if split is not None:
        metadata.add("SELECTION.json")
    _, m1files = note.selection(tr.FAMILIES[req["model"]], b.TASK, (req["draw"],))
    expected_files = (
        metadata
        | m1files
        | {
            stage + "/" + k
            for stage in stages
            for k in (
                "generation/raw.jsonl",
                "generation/MANIFEST.json",
                "generation/GENERATION_COMPLETE.json",
                "generation/timing.jsonl",
                "scores/labels.jsonl",
                "scores/MANIFEST.json",
                "scores/SUMMARY.json",
            )
        }
    )
    require(
        set(files) == expected_files
        and signal["members_sha256"] == {k: sha(v) for k, v in files.items()},
        "Wrong public evidence inventory",
    )
    model = read("training/MANIFEST.json")
    status = read("training/STATUS.json")
    ckpt = read("training/CHECKPOINT_FILES.json")
    require(
        model["run_id"] == run
        and model["control_commit"] == b.B2
        and model["control_sha256"] == b.CONTROL
        and model["native_manifest_sha256"] == signal["training_manifest_sha256"]
        and model["admission_sha256"] == ticket_sha
        and sha(files["training/CHECKPOINT_FILES.json"]) == signal["checkpoint_manifest_sha256"]
        and status == dict(run_id=run, success=True)
        and model["authority"] == b.PROTOCOL
        and model["protocol"] == tr.PROTOCOL
        and model["code_commit"] == release
        and model["c1"] == req
        and model["registration_sha256"] == sha256_file(b.REVIEW / "REQUESTS.json")
        and model["config"] == req["config"]
        and model["deterministic_torch"]
        and model["deterministic_cudnn"]
        and model["deterministic_env"] == tr.DETERMINISTIC_ENV
        and model["launcher_sha256"] == sha256_file(Path(tr.__file__))
        and model["entry_sha256"] == sha256_file(Path(__file__).with_name("a11_addendum14_runtime.py"))
        and model["boundary_sha256"] is None
        and model["model"] == tr.model_spec(tr.FAMILIES[req["model"]])
        and model["llamafactory_commit"] == tr.LI_COMMIT
        and model["dataset"] == req["data"]
        and model["dose"] == req["dose"],
        "Incorrect training or control provenance",
    )
    curve = check_curve(read("training/checkpoint/trainer_state.json"), req)
    require(curve[0] == read("training/SMOKE.json")["observed"], "First-step mismatch")
    row = dict(request)
    for stage in stages:
        totals = panel(files, stage, req, signal, private)
        if stage == "validation":
            row["val_correct"] = sum(totals.values())
        else:
            row[stage] = totals
    require(
        read("row.json") == row and (split is None or split == b.l_decision(req, row["val_correct"])),
        "Selection or per-question verification failed",
    )
    for name0, code in (
        ("training/TIMING.json", release),
        ("TIMING.json", release),
        ("M1_TIMING.json", b.B3),
    ):
        stamp = read(name0)
        require(
            stamp["success"] and stamp["code_commit"] == code and stamp["wall_seconds"] > 0,
            "Timing mismatch",
        )
    expected = {k["path"]: k["sha256"] for k in ckpt if ev.SHARD.fullmatch(k["path"])}
    require(
        expected
        and read("M1_SOURCE.json")
        == dict(
            run=run,
            checkpoint_manifest_sha256=signal["checkpoint_manifest_sha256"],
            shards=expected,
            code_commit=b.B3,
        ),
        "M1 did not read the tested weights",
    )
    m1 = note.verify_m1_files(files, b.M1, tr.FAMILIES[req["model"]], b.TASK, (req["draw"],))[req["draw"]]
    return dict(row=row, m1=m1, first_loss=curve[0], decision=split, shards=expected)


def cfull(revision):
    require(re.fullmatch("[0-9a-f]{40}", revision), "Expected full revision")
    return revision


def verify(data, signal, release, ticket_sha, private=None):
    ev.check_zip(data, signal)
    with ZipFile(BytesIO(data)) as z:
        require(
            all(not Path(k).is_absolute() and ".." not in Path(k).parts for k in z.namelist()),
            "Unsafe path",
        )
        files = {k: z.read(k) for k in z.namelist()}
    return validate(files, signal, release, ticket_sha, private)


def package(out, run):
    with b.replace(ev, "members", members):
        return ev.package(ROOT, out, run)


def retire(name, commit, zip_sha256, row_sha256):
    ev.safe_name(name)
    ticket = tr.read(b.STATE / "B_START.json")
    sig = tr.read(ev.directory(ROOT, "completed") / (name + ".json"))
    require(
        sig["name"] == name and sig["zip_sha256"] == zip_sha256 and sig["row_sha256"] == row_sha256,
        "Wrong retirement",
    )
    verify(
        ev.blob(ev.directory(ROOT, "archive") / (name + ".zip")),
        sig,
        ticket["checks"]["release"],
        sha(ev.encode(ticket)),
    )
    # M1 and C1-style evidence share one digest and a single publication acknowledgment.
    with b.replace(ev, "members", members):
        return ev.retire(ROOT, name, commit, zip_sha256, row_sha256)
