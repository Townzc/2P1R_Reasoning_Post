"""GPU subprocesses for the isolated Addendum 14 GSM8K panel."""

from __future__ import annotations

import importlib.metadata as metadata
import json
import math
import os
import sys
from pathlib import Path

from experiments.p012.checkpoints import verify_checkpoint
from experiments.p012.evaluation import execution_commit, sha256_file
from experiments.p012.local_b0 import save
from operations.p012 import a11_addendum14 as b
from operations.p012.a11_addendum14 import ROOT, ev, require, tr
from operations.p012.a11_addendum14 import evaluation as evaluator


def ticket():
    item = tr.read(b.STATE / "B_START.json")
    require(
        item["block"] == "B"
        and item["admission"]["admit"]
        and item["admission"]["protocol"] == b.PROTOCOL
        and item["audit"]["verdict"] == "accepted"
        and item["audit"]["target_commit"] == execution_commit()
        and item["checks"] == b.check_host(execution_commit()),
        "Unapproved GPU job",
    )
    return item


def prepare(req, work, attempt):
    """Create a native C1 worker input, with distinct authorization and unmodified control proof."""
    from huggingface_hub import snapshot_download

    ticket()
    b.native(req)
    name = b.run_id(*b.coordinate(req), attempt)
    require(work == ROOT / "training" / name and not work.is_symlink(), "Unexpected training workspace")
    tr.verify_versions(tr.VERSIONS)
    vcs = json.loads(metadata.distribution("llamafactory").read_text("direct_url.json"))
    require(vcs["vcs_info"]["commit_id"] == tr.LI_COMMIT, "Unpinned LLaMA-Factory")
    weights = tr.model_spec(tr.FAMILIES[req["model"]])
    src = Path(
        snapshot_download(
            weights["repo"], revision=weights["revision"], cache_dir="/p012/hf", local_files_only=True
        )
    )
    for item in weights["files"]:
        p = src / item["path"]
        require(
            p.stat().st_size == item["bytes"] and sha256_file(p) == item["sha256"], "Initialization drift"
        )
    raw = ev.blob(tr.ROOT / "data" / b.TASK / str(req["draw"]) / req["data"]["file"])
    require(ev.sha(raw) == req["data"]["sha256"], "Training bytes changed")
    inputs = work / "inputs"
    inputs.mkdir()
    (inputs / "examples.jsonl").write_bytes(raw)
    save(
        inputs / "dataset_info.json",
        {
            req["config"]["dataset"]: dict(
                file_name="examples.jsonl", columns=dict(prompt="problem", response="solution")
            )
        },
    )
    effective = dict(req["config"], dataset_dir=str(inputs), output_dir=str(work / "checkpoint"))
    manifest = dict(
        run_id=name,
        code_commit=execution_commit(),
        protocol=tr.PROTOCOL,
        authority=b.PROTOCOL,
        control_commit=b.B2,
        control_sha256=b.CONTROL,
        admission_sha256=sha256_file(b.STATE / "B_START.json"),
        registration_sha256=sha256_file(b.REVIEW / "REQUESTS.json"),
        entry_sha256=sha256_file(Path(__file__)),
        c1=req,
        model=weights,
        package_a_sha256=tr.DATA_SHA,
        deterministic_env=tr.DETERMINISTIC_ENV,
        deterministic_torch=True,
        deterministic_cudnn=True,
        cell=req["cell"],
        dataset=req["data"],
        dose=req["dose"],
        length_report=req["length_report"],
        config=req["config"],
        effective_config=effective,
        device_index=0,
        versions=tr.VERSIONS,
        llamafactory_commit=tr.LI_COMMIT,
        launcher_sha256=sha256_file(Path(tr.__file__)),
        control_only=False,
        control_run=None,
        boundary_sha256=None,
    )
    save(work / "MANIFEST.json", manifest)


def train(work):
    req = tr.read(work / "REQUEST.json")
    (item,) = [x for x in b.requests() if x == req]
    (attempt,) = [i for i in (1, 2) if b.run_id(*b.coordinate(item), i) == work.name]
    prepare(item, work, attempt)
    # The worker uses this one function to verify the registration. run_exp, optimizer, callbacks
    # and asynchronous copies after steps 128, 256 and 512 are the original reviewed functions.
    with b.replace(tr, "run_id", b.run_id):
        tr.worker(work)
    state = tr.read(work / "checkpoint/trainer_state.json")
    count = req["dose"]["expected_updates"]
    losses = tr.losses(state, count)
    require(
        state["max_steps"] == count
        and all(math.isfinite(v) for v in losses)
        and losses[0] == tr.read(work / "SMOKE.json")["observed"],
        "Incomplete loss trace",
    )
    save(work / "CHECKPOINT_FILES.json", tr.inventory(work / "checkpoint"))
    manifest = tr.read(work / "MANIFEST.json")
    for step in req["intermediate_steps"]:
        target = work.parent / (work.name + "_step" + str(step))
        save(target / "CHECKPOINT_FILES.json", tr.inventory(target / "checkpoint"))
        save(
            target / "MANIFEST.json",
            dict(
                manifest,
                run_id=target.name,
                source_run=work.name,
                step=step,
                epoch=step // 64,
                source_manifest_sha256=sha256_file(work / "MANIFEST.json"),
            ),
        )
        save(target / "STATUS.json", dict(run_id=target.name, success=True))
    save(work / "STATUS.json", dict(run_id=work.name, success=True))


def weights(request):
    req = b.lookup(request)
    name = b.endpoint(req, request["epoch"], request["attempt"])
    work = ev.directory(ROOT, "training", name)
    digest = sha256_file(work / "CHECKPOINT_FILES.json")
    manifest = tr.read(work / "MANIFEST.json")
    require(
        manifest["c1"] == req
        and manifest["code_commit"] == execution_commit()
        and manifest["authority"] == b.PROTOCOL,
        "Wrong model source",
    )
    return verify_checkpoint(str(work / "checkpoint"), name, digest, work.parent)


def labels(out, stage):
    folder = out / stage
    scores = folder / "scores"
    if scores.exists():
        require(
            (scores / "SUMMARY.json").is_file() and stage == "validation",
            "Incomplete or repeated scoring",
        )
        summary = tr.read(scores / "SUMMARY.json")
    else:
        summary = evaluator.score_generation(folder / "inputs.jsonl", folder / "generation", scores)
    ids = [json.loads(raw)["id"] for raw in (folder / "inputs.jsonl").read_bytes().splitlines()]
    n = 8 if stage == "sampled" else 1
    with (scores / "labels.jsonl").open() as f:
        values = evaluator.v1.question_scores(ids, map(json.loads, f), n)
    counts = {v["id"]: v["correct"] for v in values}
    require(
        len(counts) == len(ids) == (500 if stage == "validation" else 1319)
        and sum(counts.values()) / (n * len(ids)) == summary["accuracy"],
        "Incorrect evaluation denominator",
    )
    return counts


class Stages(dict):
    """Yield C1 stages in order. Freeze L selection before opening its test generation."""

    def __init__(self, data, req, out):
        super().__init__(data)
        self.req, self.out = req, out

    def items(self):
        yield "validation", self["validation"]
        sample = "sampled" in self
        if self.req["cell"] == "L":
            count = sum(labels(self.out, "validation").values())
            choice = b.l_decision(self.req, count)
            save(self.out / "SELECTION.json", choice)
            sample = choice["sample"]
        yield "greedy", self["greedy"]
        if sample:
            yield "sampled", self["sampled"]


def generate(out, request, req):
    ticket()

    def cases(model, task, root):
        require(model == req["model"] and task == "gsm8k" and root == ROOT, "Wrong evaluation path")
        return Stages(original(model, task, tr.ROOT), req, out)

    original = evaluator.inputs
    with (
        b.replace(tr, "run_id", b.run_id),
        b.replace(evaluator, "ROOT", ROOT),
        b.replace(evaluator, "inputs", cases),
    ):
        evaluator.evaluate(request, out)


def score(out, request, req):
    ticket()
    choice = tr.read(out / "SELECTION.json") if req["cell"] == "L" else None
    result = dict(request)
    for stage in b.stages(req, request["epoch"], choice):
        values = labels(out, stage)
        if stage == "validation":
            result["val_correct"] = sum(values.values())
            if choice is not None:
                require(choice == b.l_decision(req, result["val_correct"]), "L validation count changed")
        else:
            result[stage] = values
    require(("sampled" in result) == (out / "sampled").exists(), "Unexpected sampled test")
    ev.publish(out / "row.json", ev.encode(result))


if __name__ == "__main__":
    os.umask(0o077)
    action, name = sys.argv[1:]
    name = ev.safe_name(name)
    if action == "train":
        train(ev.directory(ROOT, "training", name))
    else:
        out = ev.directory(ROOT, "evaluations", name)
        request = tr.read(out / "REQUEST.json")
        req = b.lookup(request)
        require(
            name.removesuffix("_retry") == b.endpoint(req, request["epoch"], request["attempt"]),
            "Wrong checkpoint",
        )
        {"generate": generate, "score": score}[action](out, request, req)
