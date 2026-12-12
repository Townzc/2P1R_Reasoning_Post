"""Export B4 approved choice fields and numeric provenance on the host. Never export raw text."""
from hashlib import sha256
import json
import math

from experiments.p012 import a11_b4 as b4, a11_logiqa as b3
from experiments.p012.evaluation import sha256_file
from operations.p012.a11_addendum7_exec import DEVICES, TRANSPORT_SHA
from operations.p012.a11_b3_addendum5_analysis import checked_rows
from operations.p012.a11_b3_output_tokens import attach


def public_choices(private, c):
    rows = b3.choice_rows(private, getattr(c, "family", "qwen"), c.arm, "test", c)
    complete = b3.read(c.result_dir / "COMPLETE.json")
    label = b3.pilot_scorer()
    if [r["id"] for r in rows] != [f"logiqa/test/{i:05d}" for i in range(1572)]:
        raise ValueError("Unregistered question IDs or order")
    with (c.result_dir / "raw.jsonl").open("rb") as raw, (c.result_dir / "labels.jsonl").open("rb") as labels:
        for i, (response, stored, row) in enumerate(zip(raw, labels, rows, strict=True)):
            r = json.loads(response)
            if r["sampling_seed"] != 17+i or label(r, row["gold"]) != json.loads(stored):
                raise ValueError("Seed sequence or frozen letter extraction differs")
        raw.seek(0)
        blob = attach((json.dumps(r) for r in rows), raw, complete["raw_sha256"])
    scores, _, _, _ = checked_rows(blob)
    return blob, scores


def export(private, c, science):
    """Construct both public members from an allowlist, with only digests of private artifacts."""
    c.verify_result(science)
    blob, scores = public_choices(private, c)
    run, ev = c.train_dir, c.result_dir
    proof = b3.read(ev / "COMPLETE.json")
    parked = b3.read(run / "ADAM_STATE_TRANSPORT.json")
    steps = c.check()["dose"]["expected_updates"]
    trans = b3.read(ev / "TRANSPORT.json")
    if (parked["optimizer_steps"] != steps or parked["expected_steps"] != steps
            or parked["adapter_sha256"] != b4.ADAPTER or parked["science_commit"] != science
            or parked["gpu_uuid"] != DEVICES[c.device] or parked["physical_index"] != c.device
            or trans["scientific_git_head"] != science or trans["transport_git_head"] != science
            or trans["physical_index"] != c.device or trans["expected_gpu_uuid"] != DEVICES[c.device]
            or trans["transport_sha256"] != TRANSPORT_SHA or trans["worker_cuda_visible_devices"] != str(c.device)):
        raise ValueError("Unexpected B4 device, adapter or dose")
    state = b3.read(run / "checkpoint/trainer_state.json")
    losses = [(s["step"], s["loss"]) for s in state["log_history"] if "loss" in s]
    if (state["global_step"] != steps or [s for s, _ in losses] != list(range(1, steps+1))
            or not all(math.isfinite(v) for _, v in losses)):
        raise ValueError("Unexpected B4 loss sequence")
    times = {}
    for role, folder in (("train", run), ("greedy", ev)):
        timer = b3.read(folder / "TIMING.json")
        if (not timer["success"] or timer["code_commit"] != science or timer["device_index"] != c.device
                or timer["hardware"].split(",")[0] != DEVICES[c.device]):
            raise ValueError("B4 timing receipt differs")
        times[role] = {k: timer[k] for k in ("wall_seconds", "peak_gpu_memory_MiB_sampled", "samples")}
    meta = {**c.binding, "science_commit": science, "model": b3.MODELS[c.family],
            "revision": b3.model_spec(c.family)["revision"], "gpu_uuid": DEVICES[c.device],
            "training_file_sha256": c.check()["data"]["sha256"], "training_manifest_sha256": sha256_file(run / "MANIFEST.json"),
            "checkpoint_manifest_sha256": proof["checkpoint_manifest_sha256"], "training_steps": steps,
            "private_raw_sha256": proof["raw_sha256"], "private_labels_sha256": proof["labels_sha256"],
            "evaluation_input_sha256": proof["input_sha256"], "choices_sha256": sha256(blob).hexdigest(),
            "adam_sha256": b4.ADAPTER, "generation_transport_sha256": TRANSPORT_SHA, "timing": times,
            "first_step_loss": losses[0][1], "last_64_optimizer_steps_mean_loss": math.fsum(x for _, x in losses[-64:])/64,
            "scores": scores}
    return blob, meta
