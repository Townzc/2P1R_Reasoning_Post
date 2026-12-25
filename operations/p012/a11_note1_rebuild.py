"""Isolated, single-run replay of the eight pre-Note C1 sources for M1 only.

The caller owns the GPU lock. sources() returns the closed list of source
names. endpoints(source) lists its snapshot IDs. rebuild(source) returns
{endpoint: checkpoint_directory} only after verifying every shard and every
logged optimization step. receipt_path(source) identifies REBUILD.json.
remaining(source) re-verifies surviving weights without running a trainer.
No original run is changed. This module never retires any files.
"""
from __future__ import annotations

from hashlib import sha256
from importlib import metadata
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from experiments.p012 import a11_addendum9 as tr
from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_addendum9_gate as gate

BEFORE = tr.REPORT / "amendment11_addendum9_review_b_v3/BEFORE_NOTE.json"
BEFORE_SHA = "8fdb188dabb9e096b98e7b1cb90de237462688be74d979a55bb6b569e83a956f"
B2 = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
WORKER_SHA = "fbcc513b3c21900a6d84c13f88b3fd6ded96d1a73b7f835e3dc94c2bf68dbdc7"
CONTROL_SHA = "8c4bb51ad928cd87004d2964cc5faf5860e9130e3f990c24456432be87564144"
TRAIN = tr.ROOT/"training"
REPLAY = TRAIN/"note1_replay"
SELECT = {tr.run_id(*spec): spec for spec in tr.registered() if spec[:3] == tr.FIRST[:3]
          and spec[4] in (1e-5, 3e-6)}
# SHA-256 of the native MANIFEST.json and checkpoint/trainer_state.json
# from each source's published C1 binding, including the exact training trace.
PINS = {
    "a11_c1_det_qwen_instruct_gsm8k_20261203_k8_lr1em05_s17_v1": (
        "89356971b9971689a665d4466f50ce96efb0595288b88dcb288b76a4e23d3b96",
        "49adb6d322ae1aa4ae4e62ac063aaf35652ba511d516a4c4938c9ed2070780ec"),
    "a11_c1_det_qwen_instruct_gsm8k_20261203_k8_lr3em06_s17_v1": (
        "eac5f8ae2c87189b45435cdae809408030b545095cdc065f05f0b6b8aa46fb95",
        "71c20b9f72c1d4347c713a6b27d92c62333fe1b7b2eb6a2b5e71790b06489e49"),
    "a11_c1_det_qwen_instruct_gsm8k_20261203_l_lr1em05_s17_v1": (
        "3b3a05002f785064d49bbdeef787fff9aac09e48ee08e109b70f5685b49d09b5",
        "92dd34a8ddbc93e290e3a15a6b9cdbdd3adab9ef82d33161ea9ad11c7d08efe2"),
    "a11_c1_det_qwen_instruct_gsm8k_20261203_l_lr3em06_s17_v1": (
        "f20c056170667ed03f664f4bc20deb2d435dfe23ee288e59f17696e56a5ea4e1",
        "b6db348b913403ec15bcb4d910c8bfec1aac52dd9eb6e69efb2f44ef8135ac9d"),
    "a11_c1_det_qwen_instruct_gsm8k_20261203_p_lr1em05_s17_v1": (
        "417c5caadac8cc2a2d9443b8e04359cc0ce4d61404fc3aaa7637f31c02fd8e39",
        "c0dd0880b8dc017987c1b8b33fd5d1d6683fcae2a4a4f1c965f3a2f6e79f0a86"),
    "a11_c1_det_qwen_instruct_gsm8k_20261203_p_lr3em06_s17_v1": (
        "31ec52ff6487fcaaa7dbac626645ecb66f2866189b1d0d7f347b92e26963e60d",
        "5152720d31caa9d39adf89977d58659a78b32345095affa985e1652c3710579d"),
    "a11_c1_det_qwen_instruct_gsm8k_20261203_r_lr1em05_s17_v1": (
        "7be1691ff2552663ad5b71891563cd8a0c9592923138682064b0e32d60f8149b",
        "6e3e6e3e081d2b51ff0b17cd7bf9820b1268481a2d01a698716ec6e6891c8bbc"),
    "a11_c1_det_qwen_instruct_gsm8k_20261203_r_lr3em06_s17_v1": (
        "f6da453b60d3e471c4fee5e778134ecc358b79aa82081556224a259aee928397",
        "4084bb5f86d56f416de4855fcaa92ead09269eb42761e4e7ebc16c9071016c52"),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def require_file(path, expected=None):
    require(path.is_file() and not path.is_symlink(), "Missing file or unexpected symlink")
    if expected is not None:
        require(sha256_file(path) == expected, f"Changed {path.name}")
    return path


def plain_dir(path):
    require(path.is_dir() and not path.is_symlink(), "Missing directory or unexpected symlink")
    return path


def endpoints(source):
    require(source in SELECT and source in PINS, "Source outside the eight approved replays")
    prefix = tuple(f"{source}_step{s}" for s in tr.SNAPSHOTS) if SELECT[source][3] == "R" else ()
    return prefix+(source,)


def prior():
    obj = tr.read(require_file(BEFORE, BEFORE_SHA))
    rows = obj["pre_note_endpoints"]
    require(set(SELECT) == set(PINS) and len(SELECT) == 8 and len(rows) == obj["missing_original_m1"] == 14
            and set(rows) == {name for s in SELECT for name in endpoints(s)}, "Unexpected replay inventory")
    return rows


def sources():
    prior()
    return tuple(SELECT)


def receipt_path(source):
    endpoints(source)
    return REPLAY/source/"REBUILD.json"


def trace(state, n):
    require(state["max_steps"] == n, "Replay schedule differs")
    tr.losses(state, n)
    fields = ("step", "epoch", "learning_rate", "loss", "grad_norm")
    values = [{k: row[k] for k in fields} for row in state["log_history"] if "loss" in row]
    require(all(type(v) in (int, float) and math.isfinite(v) for row in values for v in row.values()),
            "Nonfinite trajectory")
    return values


def compare_trace(original, replay, n):
    expected, observed = trace(original, n), trace(replay, n)
    left, right = fingerprint(expected), fingerprint(observed)
    return {"steps": n, "original_sha256": left, "replay_sha256": right,
            "fields": list(expected[0]), "matched": left == right,
            "max_abs_loss_delta": max(abs(a["loss"]-b["loss"]) for a, b in zip(expected, observed, strict=True)),
            "first_difference": next((a["step"] for a, b in zip(expected, observed, strict=True) if a != b), None)}


def original(source):
    """Bind the private original to the published manifest, state and deletion inventories."""
    names, refs = endpoints(source), prior()
    src = plain_dir(TRAIN/source)
    manifest_sha, state_sha = PINS[source]
    man = tr.read(require_file(src/"MANIFEST.json", manifest_sha))
    spec = man["c1"]
    require(man["run_id"] == spec["run_id"] == source and man["control_only"] is False and
            man["protocol"] == tr.PROTOCOL and man["code_commit"] == B2 and man["device_index"] == 0
            and man["launcher_sha256"] == WORKER_SHA == sha256_file(Path(tr.__file__))
            and man["deterministic_env"] == tr.DETERMINISTIC_ENV and man["deterministic_torch"] is True
            and man["deterministic_cudnn"] is True and man["package_a_sha256"] == tr.DATA_SHA
            and man["versions"] == tr.VERSIONS and man["llamafactory_commit"] == tr.LI_COMMIT,
            "Original source identity mismatch")
    require(spec == tr.describe(*SELECT[source]) and spec["seed"] == 17, "B2 request or input drift")
    require(man["effective_config"] == dict(spec["config"], dataset_dir=str(src/"inputs"),
            output_dir=str(src/"checkpoint")), "Original training configuration drift")
    require(tr.read(require_file(src/"STATUS.json")) == {"run_id": source, "success": True},
            "Unsuccessful original source")
    state = tr.read(require_file(plain_dir(src/"checkpoint")/"trainer_state.json", state_sha))
    trace(state, spec["dose"]["expected_updates"])
    inputs = plain_dir(src/"inputs")
    require_file(inputs/"examples.jsonl", spec["data"]["sha256"])
    require(tr.read(require_file(inputs/"dataset_info.json")) ==
            {spec["data"]["name"]: {"file_name": "examples.jsonl",
                                    "columns": {"prompt": "problem", "response": "solution"}}},
            "Dataset metadata drift")
    if SELECT[source] == tr.FIRST:
        require(man["control_run"] == source+"_control", "Wrong reference name")
        require_file(plain_dir(TRAIN/man["control_run"])/"trainer_state.json", CONTROL_SHA)
    else:
        require(man["control_run"] is None, "Unexpected control binding")
    for name in names:
        inventory = tr.read(require_file(plain_dir(TRAIN/name)/"CHECKPOINT_FILES.json"))
        shards = [x for x in inventory if x["path"].endswith(".safetensors")]
        expected = refs[name]["original_shards"]
        require(len(shards) == len(expected) and {x["path"]: x["sha256"] for x in shards} == expected,
                "Original checkpoint inventory disagrees with pre-Note evidence")
    return man, state


def replay_manifest(man, work):
    cfg = dict(man["effective_config"], dataset_dir=str(work/"inputs"), output_dir=str(work/"checkpoint"))
    return dict(man, effective_config=cfg)


def prepare(source, man):
    work = REPLAY/source
    work.mkdir(mode=0o700, exist_ok=False)
    (work/"inputs").mkdir(mode=0o700)
    for name in ("examples.jsonl", "dataset_info.json"):
        with (work/"inputs"/name).open("xb") as out:
            out.write(require_file(TRAIN/source/"inputs"/name).read_bytes())
    if man["control_run"]:
        ref = man["control_run"]
        target = REPLAY/ref
        target.mkdir(mode=0o700, exist_ok=True)
        path = plain_dir(target)/"trainer_state.json"
        if not path.exists():
            with path.open("xb") as out:
                out.write(require_file(TRAIN/ref/path.name, CONTROL_SHA).read_bytes())
        require_file(path, CONTROL_SHA)
    tr.save(work/"MANIFEST.json", replay_manifest(man, work))


def check_prepared(source, man):
    work = plain_dir(plain_dir(REPLAY)/source)
    data = plain_dir(work/"inputs")
    require(tr.read(require_file(work/"MANIFEST.json")) == replay_manifest(man, work), "Replay manifest drift")
    for name in ("examples.jsonl", "dataset_info.json"):
        require_file(data/name, sha256_file(TRAIN/source/"inputs"/name))
    if man["control_run"]:
        require_file(plain_dir(REPLAY/man["control_run"])/"trainer_state.json", CONTROL_SHA)
    return work


def launch_one(source):
    """Invoked by rebuild in the clean, deterministic training environment only."""
    from huggingface_hub import snapshot_download

    require(os.environ.get("P012_CODE_COMMIT") == B2, "Incorrect B2 runtime identity")
    man, _ = original(source)
    work = check_prepared(source, man)
    require(not any((work/x).exists() for x in ("TIMING.json", "training.log", "checkpoint",
            "SCIENTIFIC_FAILURE.json", "REBUILD.json")), "An attempt already exists")
    tr.verify_versions(tr.VERSIONS)
    vcs = json.loads(metadata.distribution("llamafactory").read_text("direct_url.json"))
    require(vcs["vcs_info"]["commit_id"] == tr.LI_COMMIT, "Different LLaMA-Factory")
    model = man["model"]
    base = Path(snapshot_download(model["repo"], revision=model["revision"], cache_dir="/p012/hf",
                                  local_files_only=True))
    for file in model["files"]:
        asset = base/file["path"]
        require(asset.stat().st_size == file["bytes"] and sha256_file(asset) == file["sha256"],
                "Unexpected initial weights or tokenizer")
    gate.admit(32 if len(endpoints(source)) == 4 else 10)
    tr.launch(work, "training", [sys.executable, "-B", "-m", "experiments.p012.a11_addendum9",
                                 "_worker", str(work)], 0, "GPU-1")


def shard_hashes(directory):
    """Collect every weight shard. Partial inventories cannot pass this comparison."""
    return {p.name: sha256_file(require_file(p)) for p in sorted(plain_dir(directory).glob("*.safetensors"))}


def verify_checkpoint(name, directory, ref):
    observed = shard_hashes(directory)
    expected = ref["original_shards"]
    return {"name": name, "original_release_commit": ref["commit"],
            "original_retirement_sha256": ref["receipt_sha256"], "weights_sha256": observed,
            "original_weights_sha256": expected, "matched": observed == expected and bool(expected)}


def verify_result(source, man, original_state):
    work = check_prepared(source, man)
    timing = tr.read(require_file(work/"TIMING.json"))
    require(timing["success"] is True and timing["code_commit"] == B2 and timing["device_index"] == 0
            and not (work/"SCIENTIFIC_FAILURE.json").exists(), "Replay did not finish successfully")
    state = tr.read(require_file(plain_dir(work/"checkpoint")/"trainer_state.json"))
    steps = man["dose"]["expected_updates"]
    comparison = compare_trace(original_state, state, steps)
    smoke = tr.read(require_file(work/"SMOKE.json"))
    require(smoke == tr.read(require_file(TRAIN/source/"SMOKE.json")) and smoke["passed"] is not False,
            "S1 smoke mismatch")
    control = None
    if man["control_run"]:
        reference = tr.read(require_file(REPLAY/man["control_run"]/"trainer_state.json", CONTROL_SHA))
        control = tr.compare_losses(tr.losses(reference, 128), tr.losses(state, steps)[:128])
        require(control["pass"] and control == tr.read(require_file(work/"CONTROL_COMPARISON.json")),
                "Control trajectory mismatch")
    refs = prior()
    result, paths = {}, {}
    for name in endpoints(source):
        folder = plain_dir(REPLAY/name)/"checkpoint"
        paths[name] = folder
        result[name] = verify_checkpoint(name, folder, refs[name])
    passed = comparison["matched"] and all(v["matched"] for v in result.values())
    receipt = {"source": source, "protocol": tr.PROTOCOL, "original_training_commit": B2,
               "before_note_sha256": BEFORE_SHA, "original_manifest_sha256": PINS[source][0],
               "original_state_sha256": PINS[source][1], "source_sha256": sha256_file(Path(__file__)),
               "worker_sha256": WORKER_SHA, "replay_manifest_sha256": sha256_file(work/"MANIFEST.json"),
               "replay_state_sha256": sha256_file(work/"checkpoint/trainer_state.json"),
               "data_sha256": man["dataset"]["sha256"], "changed_effective_fields": ["dataset_dir", "output_dir"],
               "trace": comparison, "control_128": control, "endpoints": result, "pass": passed,
               "wall_seconds": timing["wall_seconds"], "peak_gpu_memory_MiB": timing["peak_gpu_memory_MiB_sampled"]}
    if not passed:
        tr.save(work/"REBUILD_FAILED.json", receipt)
        raise ValueError("Training trajectory or weight digest mismatch. Do not use this replay.")
    tr.save(receipt_path(source), receipt)
    return paths


def remaining(source):
    """Reopen a verified receipt. Omit fully retired checkpoints without regenerating them."""
    names, refs = endpoints(source), prior()
    plain_dir(plain_dir(REPLAY)/source)
    receipt = tr.read(require_file(receipt_path(source)))
    require(receipt["pass"] is True and receipt["source"] == source and receipt["before_note_sha256"] == BEFORE_SHA
            and receipt["original_training_commit"] == B2 and receipt["worker_sha256"] == WORKER_SHA
            and receipt["original_manifest_sha256"] == PINS[source][0] and receipt["original_state_sha256"] == PINS[source][1]
            and set(receipt["endpoints"]) == set(names) and receipt["trace"]["matched"] is True
            and receipt["trace"]["original_sha256"] == receipt["trace"]["replay_sha256"], "Invalid replay receipt")
    paths = {}
    for name in names:
        approved = receipt["endpoints"][name]
        require(approved["name"] == name and approved["matched"] is True
                and approved["weights_sha256"] == approved["original_weights_sha256"] == refs[name]["original_shards"],
                "Receipt disagrees with original weights")
        folder = REPLAY/name/"checkpoint"
        require(not folder.parent.is_symlink() and not folder.is_symlink(), "Unexpected replay directory alias")
        if not folder.exists():
            continue
        observed = shard_hashes(folder)
        if observed:
            require(observed == approved["weights_sha256"], "Partial or changed replay weights")
            paths[name] = folder
    return paths


def rebuild(source):
    """Replay once. Existing completed runs are verified and adopted without a second fit."""
    names = endpoints(source)
    if receipt_path(source).exists():
        return remaining(source)
    man, state = original(source)
    work = REPLAY/source
    if work.exists():
        require(not (work/"REBUILD_FAILED.json").exists(), "Previous replay failed verification")
        return verify_result(source, man, state)
    gate.admit(32 if len(names) == 4 else 10)
    REPLAY.mkdir(mode=0o700, exist_ok=True)
    plain_dir(REPLAY)
    if any(REPLAY.glob("*/checkpoint/*.safetensors")):
        raise RuntimeError("Previous replay still occupies storage. Complete measurement and retirement first.")
    require(not any((REPLAY/name).exists() for name in names), "Unexpected existing replay snapshot")
    prepare(source, man)
    environment = dict(gate.environment("train"), P012_CODE_COMMIT=B2)
    # Isolate the worker environment from the parent's Note 1 controller.
    subprocess.run([gate.PY["train"], "-B", "-m", "operations.p012.a11_note1_rebuild", "_launch", source],
                   env=environment, check=True)
    return verify_result(source, man, state)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "_launch":
        raise SystemExit("Call rebuild(source) under the controller's GPU lock")
    launch_one(sys.argv[2])
