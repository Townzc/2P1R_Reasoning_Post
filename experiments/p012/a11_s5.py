"""S5 shape-specific expansions, 3B time budget and same-device V1 transport."""
from dataclasses import replace
import json
from math import isfinite
import shutil
from zipfile import ZipFile

from . import a11_addendum7 as previous
from .a11_grid_data import read

SMALL, LARGE = "qwen_05b_instruct", "qwen_3b_instruct"
REPOS = {SMALL: "Qwen/Qwen2.5-0.5B-Instruct", LARGE: "Qwen/Qwen2.5-3B-Instruct"}
REVISIONS = {SMALL: "7ae557604adf67be50417f59c2c2f167def9a775", LARGE: "aa8e72537993ba99e69dfaafa59ed015b17504d1"}
RATES = (3e-6, 1e-6, 1e-5)
EXTRA = {SMALL: 3e-5, LARGE: 3e-7}
REVIEW = previous.REPORT / "amendment11_addendum8_review_c_v1"


def registered(arm):
    for model in REPOS:
        yield arm("s5", model, "gsm8k")
        for rate in RATES:
            for shape in previous.SHAPES.values():
                yield arm("s5", model, "gsm8k", *shape, lr=rate)
        for lab in ("P", "R"):
            yield arm("s5", model, "gsm8k", *previous.SHAPES[lab], lr=EXTRA[model])


def time_rule(train, greedy, sampled):
    """Use the trainer timer plus both evaluations including scoring, excluding release I/O."""
    times = (train, greedy, sampled)
    if any(type(t) not in (float, int) or not isfinite(t) or t <= 0 for t in times):
        raise ValueError("Missing or invalid S5 timing")
    elapsed = sum(times)
    return {"training_seconds": train, "greedy_seconds": greedy, "sampled_seconds": sampled,
            "total_seconds": elapsed, "limit_seconds": 3000, "two_rates_only": elapsed > 3000}


def trial_timing(greedy, sampled, pilot, science):
    with ZipFile(greedy) as g, ZipFile(sampled) as s:
        first, last = (json.loads(z.read("RESULTS.json")) for z in (g, s))
        tr = json.loads(g.read("training/TIMING.json"))
        timing = [tr, first["generation"], last["generation"]]
        if (any(x["arm"] != pilot.name or x["git"]["git_head"] != science for x in (first, last))
                or any(not x["success"] or x["code_commit"] != science or x["device_index"] != tr["device_index"]
                       for x in timing) or tr != first["train"] or last["responses"] != 1319*8
                or json.loads(s.read("evaluation/SOURCE_CHECKPOINT.json"))["training_run_id"]
                != json.loads(g.read("training/MANIFEST.json"))["run_id"]):
            raise ValueError("3B time trial must use the matched P training and both evaluations")
        return time_rule(tr["wall_seconds"], first["evaluation_wall_seconds_including_scoring"],
                         last["evaluation_wall_seconds_including_scoring"])


def boundary(model, label, counts, slow=False):
    if model not in REPOS or label not in previous.SHAPES or (slow and model != LARGE):
        raise ValueError("Unexpected S5 model or allocation")
    if set(counts) != set(RATES[:2] if slow else RATES) or any(
            type(c) is not int or not 0 <= c <= 1319 for c in counts.values()):
        raise ValueError("Incomplete S5 greedy counts")
    edge = 1e-5 if model == SMALL else 1e-6
    if not slow and label in {"P", "R"} and counts[edge] > max(n for r, n in counts.items() if r != edge):
        return EXTRA[model]
    return None


def gate(a, references, runs, cfg, raw, science, registry):
    if not a.p:
        return
    pilot = type(a)("s5", LARGE, "gsm8k", *previous.SHAPES["P"], lr=3e-6)
    if a.model == LARGE and a != pilot and (a.lr not in RATES[:2] or a.p*a.k*a.e == 8192):
        greedy = registry.greedy_packet(pilot, 17, references, runs)
        _, spec = registry.validate_greedy(pilot, 17, greedy, cfg, raw, science)
        sampled, = runs.glob(spec["training_run_id"] + "_sampled_v[12]/evidence.zip")
        if trial_timing(greedy, sampled, pilot, science)["two_rates_only"] and a.lr not in RATES[:2]:
            raise ValueError("3B time trial restricted the grid to 1e-6 and 3e-6")
    if a.lr == EXTRA[a.model]:
        counts = {}
        for rate in RATES:
            base = replace(a, lr=rate)
            packet = registry.greedy_packet(base, 17, references, runs)
            counts[rate], _ = registry.validate_greedy(base, 17, packet, cfg, raw, science)
        label = {v: k for k, v in previous.SHAPES.items()}[a.p, a.k, a.e]
        if a.lr != boundary(a.model, label, counts):
            raise ValueError("No strict greedy maximum at the registered boundary")


def sample_launcher(device, training, greedy, launch):
    if device not in (0, 1) or any(read(d / "TIMING.json")["device_index"] != device for d in (training, greedy)):
        raise ValueError("S5 training, greedy and sampling must share the same physical device")

    def same_device(work, phase, command, original, role):
        if (phase, original, role) != ("generation", 0, "GPU-1"):
            raise ValueError("Unexpected V1 launch")
        return launch(work, phase, command, device, f"GPU-{device + 1}")
    return same_device


def check_space(model, training, runs):
    if model not in REPOS:
        return previous.check_space(model, training, runs)
    required = (15 if model == LARGE else 4) * 2**30
    eval_bytes = 3 * 2**30
    if training.stat().st_dev == runs.stat().st_dev:
        required += eval_bytes
    train_free, eval_free = shutil.disk_usage(training).free, shutil.disk_usage(runs).free
    if train_free < required or eval_free < eval_bytes:
        raise ValueError(f"Insufficient S5 space in bytes, train {train_free}/{required}, eval {eval_free}/{eval_bytes}")
    return {"training_free_bytes": train_free, "training_required_bytes": required,
            "evaluation_free_bytes": eval_free, "evaluation_required_bytes": eval_bytes}
