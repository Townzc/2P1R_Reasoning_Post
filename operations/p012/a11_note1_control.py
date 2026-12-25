"""Final-only R control required by the Addendum 9 B v3 verdict, condition 1.

The caller holds the GPU lock. run() accepts no scientific parameters and
returns the verified final checkpoint directory keyed by original endpoint.
receipt_path() locates the portable CONTROL_FINAL.json evidence. No M1/M3
measurement, scoring, publication or file retirement is performed here.
"""
from __future__ import annotations

from importlib import metadata
import json
import os
from pathlib import Path
import subprocess
import sys

from experiments.p012 import a11_addendum9 as tr
from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_addendum9_gate as gate, a11_note1_rebuild as prior
from operations.p012.a11_note1_rebuild import fingerprint, plain_dir, require, require_file

VERDICT_COMMIT = "aa5d06b8b6c6e0a3ec3a731edaa7ab77c3211591"
VERDICT_SHA = "92a3aa75332a200b8343e206eae71020cbd7a4ab64f8bbe7ca14e98e069e886a"
SOURCE = tr.run_id("qwen_instruct", "gsm8k", 20261203, "R", 3e-6)
ENDPOINTS = (SOURCE,)
CONTROL = prior.TRAIN/"note1_control"
STEPS = 1024


def receipt_path():
    return CONTROL/SOURCE/"CONTROL_FINAL.json"


def control_manifest(original):
    require(original["run_id"] == SOURCE and original["c1"]["intermediate_steps"] == [128, 256, 512]
            and original["control_only"] is False and original["control_run"] is None
            and original["dose"]["expected_updates"] == STEPS, "Unexpected control source")
    return dict(prior.replay_manifest(original, CONTROL/SOURCE),
                c1=dict(original["c1"], intermediate_steps=[]))


def prepare(original):
    man = control_manifest(original)
    CONTROL.mkdir(mode=0o700, exist_ok=True)
    require(not any(plain_dir(CONTROL).iterdir()), "Existing post-save control state")
    work = CONTROL/SOURCE
    work.mkdir(mode=0o700)
    (work/"inputs").mkdir(mode=0o700)
    for name in ("examples.jsonl", "dataset_info.json"):
        with (work/"inputs"/name).open("xb") as out:
            out.write(require_file(prior.TRAIN/SOURCE/"inputs"/name).read_bytes())
    tr.save(work/"MANIFEST.json", man)


def check_prepared(original):
    work = plain_dir(plain_dir(CONTROL)/SOURCE)
    require(tr.read(require_file(work/"MANIFEST.json")) == control_manifest(original), "Control configuration drift")
    inputs = plain_dir(work/"inputs")
    for name in ("examples.jsonl", "dataset_info.json"):
        require_file(inputs/name, sha256_file(prior.TRAIN/SOURCE/"inputs"/name))
    return work


def launch():
    """Use the pinned B2 trainer with the original deterministic process environment."""
    from huggingface_hub import snapshot_download

    require(os.environ.get("P012_CODE_COMMIT") == prior.B2, "Unexpected worker identity")
    original, _ = prior.original(SOURCE)
    work = check_prepared(original)
    require({p.name for p in CONTROL.iterdir()} == {SOURCE}
            and {p.name for p in work.iterdir()} == {"inputs", "MANIFEST.json"}, "Control attempt already exists")
    tr.verify_versions(tr.VERSIONS)
    vcs = json.loads(metadata.distribution("llamafactory").read_text("direct_url.json"))
    require(vcs["vcs_info"]["commit_id"] == tr.LI_COMMIT, "Different LLaMA-Factory")
    model = original["model"]
    root = Path(snapshot_download(model["repo"], revision=model["revision"], cache_dir="/p012/hf",
                                  local_files_only=True))
    for record in model["files"]:
        asset = root/record["path"]
        require(asset.stat().st_size == record["bytes"] and sha256_file(asset) == record["sha256"],
                "Unexpected original asset")
    gate.admit(10)
    tr.launch(work, "training", [sys.executable, "-B", "-m", "experiments.p012.a11_addendum9",
                                 "_worker", str(work)], 0, "GPU-1")


def compare(original_state, control_state):
    """An exact comparison of 1,024 logged optimizer losses, including the second half."""
    expected, actual = (tr.losses(state, STEPS) for state in (original_state, control_state))
    for state in (original_state, control_state):
        prior.trace(state, STEPS)  # verifies schedule, finite fields and complete ordered log
    differences = [abs(x-y) for x, y in zip(expected, actual, strict=True)]
    return {"steps": STEPS, "original_sha256": fingerprint(expected), "control_sha256": fingerprint(actual),
            "matched": actual == expected, "max_abs_error": max(differences),
            "first_difference": next((i for i, d in enumerate(differences, 1) if d), None),
            "post_save_max_abs_error": max(differences[512:]), "control_losses": actual}


def verify(original, original_state):
    work = check_prepared(original)
    timing = tr.read(require_file(work/"TIMING.json"))
    require(timing["success"] is True and timing["device_index"] == 0 and timing["code_commit"] == prior.B2
            and not (work/"SCIENTIFIC_FAILURE.json").exists(), "Incomplete control training")
    state_path = require_file(plain_dir(work/"checkpoint")/"trainer_state.json")
    trace = compare(original_state, tr.read(state_path))
    observed = sorted(p.name for p in CONTROL.iterdir())
    records, paths = {}, {}
    frozen = prior.prior()
    for step, name in zip((STEPS,), ENDPOINTS, strict=True):
        path = CONTROL/name/"checkpoint"
        paths[name] = path
        expected = frozen[name]
        require(len(expected["original_shards"]) == 2, "Both original shards are required")
        if path.is_dir():
            plain_dir(path.parent)
            record = prior.verify_checkpoint(name, path, expected)
        else:
            record = dict(name=name, matched=False, weights_sha256={}, original_weights_sha256=expected["original_shards"])
        records[name] = dict(record, step=step, directory=name+"/checkpoint")
    passed = observed == sorted(ENDPOINTS) and trace["matched"] and all(r["matched"] for r in records.values())
    receipt = {"source": SOURCE, "original_training_commit": prior.B2, "worker_sha256": prior.WORKER_SHA,
               "control_source_sha256": sha256_file(Path(__file__)), "protocol": tr.PROTOCOL,
               "review_commit": VERDICT_COMMIT, "verdict_sha256": VERDICT_SHA, "condition": 1,
               "before_note_sha256": prior.BEFORE_SHA, "original_manifest_sha256": prior.PINS[SOURCE][0],
               "original_state_sha256": prior.PINS[SOURCE][1], "data_sha256": original["dataset"]["sha256"],
               "control_manifest_sha256": sha256_file(work/"MANIFEST.json"),
               "control_state_sha256": sha256_file(state_path), "control_timing_sha256": sha256_file(work/"TIMING.json"),
               "control_intermediate_steps": [], "original_intermediate_steps": [128, 256, 512],
               "changed_fields": ["effective_config.dataset_dir", "effective_config.output_dir", "c1.intermediate_steps"],
               "wall_seconds": timing["wall_seconds"], "peak_gpu_memory_MiB": timing["peak_gpu_memory_MiB_sampled"],
               "expected_directories_only": observed == sorted(ENDPOINTS), "trace": trace,
               "endpoints": records, "pass": passed}
    if not passed:
        tr.save(work/"CONTROL_FINAL_FAILED.json", receipt)
        raise ValueError("Control loss, snapshot set or shard mismatch. Preserve all outputs and stop.")
    tr.save(receipt_path(), receipt)
    return paths


def remaining():
    """Reopen a passed report without training again. Skip fully retired endpoints."""
    plain_dir(plain_dir(CONTROL)/SOURCE)
    report = tr.read(require_file(receipt_path()))
    refs = prior.prior()
    trace = report["trace"]
    require(report["pass"] is True and report["source"] == SOURCE and report["original_training_commit"] == prior.B2
            and report["verdict_sha256"] == VERDICT_SHA and report["worker_sha256"] == prior.WORKER_SHA
            and report["control_intermediate_steps"] == [] and report["expected_directories_only"] is True
            and report["original_state_sha256"] == prior.PINS[SOURCE][1] and trace["matched"] is True
            and len(trace["control_losses"]) == trace["steps"] == STEPS
            and trace["control_sha256"] == trace["original_sha256"] == fingerprint(trace["control_losses"])
            and set(report["endpoints"]) == set(ENDPOINTS), "Control receipt drift")
    paths = {}
    for name in ENDPOINTS:
        data = report["endpoints"][name]
        require(data["matched"] is True and data["original_weights_sha256"] == data["weights_sha256"]
                == refs[name]["original_shards"], "Receipt differs from original weights")
        path = CONTROL/name/"checkpoint"
        require(not path.parent.is_symlink() and not path.is_symlink(), "Unexpected control directory alias")
        if path.exists():
            actual = prior.shard_hashes(path)
            if actual:
                require(actual == data["weights_sha256"], "Partial or changed control shards")
                paths[name] = path
    return paths


def run():
    """Called under the controller's GPU lock. No automatic retry or deletion."""
    if receipt_path().exists():
        return remaining()
    original, state = prior.original(SOURCE)
    work = CONTROL/SOURCE
    if work.exists():
        require(not (work/"CONTROL_FINAL_FAILED.json").exists(), "Previous control failed verification")
        return verify(original, state)
    gate.admit(10)
    prepare(original)
    env = dict(gate.environment("train"), P012_CODE_COMMIT=prior.B2)
    subprocess.run([gate.PY["train"], "-B", "-m", "operations.p012.a11_note1_control", "_launch"],
                   env=env, check=True)
    return verify(original, state)


if __name__ == "__main__":
    if sys.argv[1:] != ["_launch"]:
        raise SystemExit("Call run() under the controller's GPU lock")
    launch()
