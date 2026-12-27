"""One finite, ordered A14 B block. The caller must hold the existing GPU lock."""

from __future__ import annotations

import os
import shutil
import subprocess as sp
import time

from experiments.p012.local_b0 import launch
from operations.p012 import a11_addendum9_queue as old
from operations.p012 import a11_addendum14 as b
from operations.p012 import a11_addendum14_evidence as evidence
from operations.p012 import a11_addendum14_runtime as runtime
from operations.p012 import a11_note1_queue as note
from operations.p012.a11_addendum14 import ROOT, encode, ev, gate, require, tr

MODULE = "operations.p012.a11_addendum14_runtime"


def events(kind, **fields):
    item = dict(time=old.now(), event=kind, **fields)
    with (b.STATE / "events.jsonl").open("ab") as out:
        out.write(encode(item))
    print(encode(item).decode().strip(), flush=True)


def source(req):
    item = b.coordinate(req)
    return b.run_id(*item)


def pending():
    return [
        p.stem for p in (ROOT / "completed").glob("*.json") if not (ROOT / "receipts" / p.name).is_file()
    ]


def space(gib):
    while shutil.disk_usage(ROOT).free < gib * 2**30 and pending():
        gate.admit(0)
        time.sleep(2)
    gate.admit(gib)
    require(
        shutil.disk_usage(ROOT).free >= gib * 2**30 and not (tr.ROOT / "REVIEW_HOLD").exists(),
        "Check capacity or hold",
    )


def devices(check_idle=True):
    gate.admit(0)
    require(
        not ROOT.is_symlink()
        and ROOT.parent.resolve() == gate.TRAIN_VOLUME.resolve()
        and (
            not check_idle
            or not sp.check_output(
                ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"]
            ).strip()
        ),
        "Unexpected training volume or occupied GPU",
    )
    require(
        note.revision() == b.B3 and not (tr.ROOT / "REVIEW_HOLD").exists(),
        "Wrong measurement revision or hold",
    )
    require(not (ROOT / "events.jsonl").exists(), "Unexpected root")
    for req in b.requests():
        b.native(req)
    for m, family in tr.FAMILIES.items():
        b.evaluation.inputs(m, b.TASK, tr.ROOT)
        frozen = tr.read(b.M1 / f"MASK_{family}_SUMMARY.json")["groups"]
        for key, p in note.data_files(b.TASK, b.DRAWS).items():
            require(tr.sha256_file(p) == frozen[key]["input_sha256"], "M1 data drift")


def invoke(folder, training):
    phase = "train" if training else "eval"
    tag = "training" if training else "generation"
    py = gate.PY[phase]
    prefix = [py, "-B", "-m", MODULE]
    command = prefix + ["train" if training else "generate", folder.name]
    if not training:
        command = [
            py,
            "-B",
            "-m",
            "operations.p012.a11_gpu_exec",
            "--worker",
            "0",
            gate.device_uuid(0),
            *command,
        ]
    env = gate.environment(phase)
    saved = os.environ.copy()
    try:
        os.environ.clear()
        os.environ.update(env)
        launch(folder, tag, command, 0, "GPU-1")
        if not training:
            events("scoring", name=folder.name)
            with (folder / "score.log").open("x") as log:
                sp.run(prefix + ["score", folder.name], env=env, stdout=log, stderr=sp.STDOUT, check=True)
    except sp.CalledProcessError:
        path = folder / ("score.log" if (folder / "score.log").exists() else tag + ".log")
        reason = old.retryable(folder, path)
        if not reason:
            raise
        require((folder / "TIMING.json").is_file(), "Missing attempt timing")
        ev.publish(
            folder / "FAILURE.json",
            encode(dict(phase=tag, reason=reason, log_sha256=tr.sha256_file(path))),
        )
        return reason
    finally:
        os.environ.clear()
        os.environ.update(saved)
    require(tr.read(folder / "TIMING.json")["success"], "Unsuccessful accelerator subprocess")
    return None


def train(req):
    for attempt in (1, 2):
        name = b.run_id(*b.coordinate(req), attempt)
        # Four simultaneous 1B or 1.5B bf16 snapshots fit within this reserve on the shared volume.
        space(24 if req["cell"] == "R" else 10)
        folder = ROOT / "training" / name
        folder.mkdir()
        ev.publish(folder / "REQUEST.json", encode(req))
        events("training", name=name)
        reason = invoke(folder, True)
        if reason is None:
            evidence.check_curve(tr.read(folder / "checkpoint/trainer_state.json"), req)
            return attempt
        require(attempt == 1, "Single retry exhausted")
        events("infrastructure_retry", name=name, reason=reason)
    raise AssertionError


def evaluate(req, epoch, attempt, retried):
    request = b.trial(req, epoch, attempt)
    run = b.endpoint(req, epoch, attempt)
    for suffix in ("", "_retry"):
        space(0)
        name = run + suffix
        folder = ROOT / "evaluations" / name
        folder.mkdir()
        ev.publish(folder / "REQUEST.json", encode(request))
        events("generating", name=name)
        reason = invoke(folder, False)
        if reason is None:
            return folder, run, request, retried
        require(not retried, "Single retry exhausted")
        retried = True
        events("infrastructure_retry", name=name, reason=reason)
    raise AssertionError


def measure(name, request):
    evidence_source = runtime.weights(request)
    job = ROOT / "measurements" / name
    job.mkdir()
    model = request["model"]
    family = tr.FAMILIES[model]
    base = tr.model_spec(family)
    tokenizer = tr.ROOT.parent / "assets" / base["repo"].replace("/", "__")
    run = evidence_source["training_run_id"]
    ckpt = ROOT / "training" / run / "checkpoint"
    digest = evidence_source["checkpoint_manifest_sha256"]
    expected = {v["path"]: v["sha256"] for v in evidence_source["final_weights"]}
    ev.publish(
        job / "SOURCE.json",
        encode(dict(run=run, checkpoint_manifest_sha256=digest, shards=expected, code_commit=b.B3)),
    )
    args = ["forward", "--family", family, "--model", ckpt, "--tokenizer", tokenizer, "--out", job / "m1"]
    for key, path in note.data_files(b.TASK, (request["draw"],)).items():
        args += ["--data", f"{key}={path}"]
    events("teacher_forcing", name=name)
    note.gpu(job, "train", note.M1, args)
    evidence.note.verify_m1(job / "m1", b.M1, family, b.TASK, (request["draw"],), {})
    require(evidence_source == runtime.weights(request), "Weights changed while reading M1")


def run():
    runtime.ticket()
    devices()
    ROOT.mkdir(mode=0o700, exist_ok=True)
    for key in ("training", "evaluations", "measurements", "archive", "completed", "receipts"):
        folder = ev.directory(ROOT, key, create=True)
        require(not any(folder.iterdir()), "Nonempty B folder. Inspect before any resumption.")
    completed = []
    failures = []
    retries = []
    for req in b.requests():
        attempt = train(req)
        retried = attempt == 2
        for epoch in b.EPOCHS[req["cell"]]:
            folder, run_name, request, retried = evaluate(req, epoch, attempt, retried)
            name = folder.name
            try:
                measure(name, request)
            except (sp.CalledProcessError, ValueError, RuntimeError, OSError) as error:
                failed = dict(name=name, reason=type(error).__name__, preserve_weights=True)
                ev.publish(b.STATE / (name + ".deferred.json"), encode(failed))
                failures.append(failed)
                events("measurement_deferred", **failed)
                continue
            signal = evidence.package(folder, run_name)
            completed.append(name)
            events("evidence_ready", name=name, zip_sha256=signal["zip_sha256"])
        if retried:
            retries.append(source(req))
    require(
        not failures and len(completed) == len(set(completed)) == 30,
        "Unresolved M1 measurement. Preserve all affected weights.",
    )
    while pending():
        gate.admit(0)
        time.sleep(2)
    for name in completed:
        sig = tr.read(ROOT / "completed" / (name + ".json"))
        ack = tr.read(ROOT / "receipts" / (name + ".json"))
        require(
            all(
                sig[k] == ack[k]
                for k in (
                    "name",
                    "run",
                    "row_sha256",
                    "zip_sha256",
                    "checkpoint_manifest_sha256",
                    "training_manifest_sha256",
                )
            ),
            "Retirement proof missing",
        )
    events("finished", count=len(completed))
    return dict(block="B", completed=completed, retries=retries, failures=failures)
