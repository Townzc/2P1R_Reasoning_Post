"""Read and authenticate released Addendum 6 endpoints without model execution."""

from dataclasses import replace
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

from experiments.p012 import a11_addendum6 as reg, a11_grid as grid
from experiments.p012.a11_grid_data import checked, read
from experiments.p012.evaluation import last_boxed
from operations.p012.a11_addendum4_analysis import greedy, sampled, read_member

LABELS = {**{v: k for k, v in reg.SHAPES.items()}, **dict(zip(reg.SOLUTIONS, ("S2", "S4"))),
          **dict(zip(reg.EPOCHS, ("E4", "E8")))}


def coordinate(a, seed):
    return a.model, LABELS[(a.p, a.k, a.e)] if a.p else "U", seed, a.lr if a.p else 0


def last_losses(z, steps):
    state = json.loads(z.read("training/checkpoint/trainer_state.json"))
    losses = [(r["step"], r["loss"]) for r in state["log_history"] if "loss" in r and r["step"] > steps - 64]
    if (state["global_step"] != steps or [s for s, _ in losses] != list(range(steps - 63, steps + 1))
            or any(not math.isfinite(v) for _, v in losses)):
        raise ValueError("Final 64 loss values are incomplete or nonfinite")
    return math.fsum(v for _, v in losses) / 64


def diagnostics(path, loss):
    with ZipFile(path) as z:
        scoring = json.loads(z.read("scores/MANIFEST.json"))
        labels = [json.loads(line) for line in read_member(z, "scores/labels.jsonl", scoring["labels_sha256"]).splitlines()]
        verdicts = {(r["id"], r["draw"]): r["correct"] for r in labels}
        if len(verdicts) != len(labels):
            raise ValueError("Repeated endpoint label")
        cap = no_box = normal = correct_normal = tokens = 0
        digest = sha256()
        with z.open("evaluation/generation/raw.jsonl") as stream:
            for line in stream:
                digest.update(line)
                r = json.loads(line)
                correct = verdicts.pop((r["id"], r["draw"]))
                cap += r["length_capped"]
                no_box += last_boxed(r["text"]) is None
                ended = r["finish_reason"] == "stop" and not r["length_capped"] and (r["stopped_on_terminator"] or r["string_stop"])
                normal += bool(ended)
                correct_normal += bool(ended and correct)
                tokens += len(r["token_ids"])
        if verdicts or digest.hexdigest() != scoring["raw_sha256"] or not labels:
            raise ValueError("Unmatched responses or unbound raw output")
    return {"responses": len(labels), "length_cap_count": cap, "no_boxed_answer_count": no_box,
            "normally_ended": normal, "normally_ended_correct": correct_normal,
            "normally_ended_accuracy_pct": 100 * correct_normal / normal if normal else None,
            "mean_output_tokens": tokens / len(labels), "last_64_optimizer_steps_mean_loss": loss}


def inventory():
    result = {reg.key(a, s): (a, s) for a in reg.registered(grid.Arm)
              for s in ((17, 29) if reg.secondary_seed(a) else (17,))}
    for shape in reg.SHAPES.values():
        a = grid.Arm("h3", reg.ANCHOR, "gsm8k", *shape, lr=3e-5)
        result[reg.key(a, 17)] = a, 17
    for shape in reg.EPOCHS:
        a = grid.Arm("t1", reg.ANCHOR, "gsm8k", *shape)
        result[reg.key(a, 17)] = a, 17
    return result


def within(root, record):
    rel = Path(record["archive"])
    if rel.is_absolute() or ".." in rel.parts or re.fullmatch("[0-9a-f]{64}", record["sha256"]) is None:
        raise ValueError("Need a relative evidence file and its full SHA-256")
    return checked(root / rel, record["sha256"])


def load_packets(reports, index, root):
    science = index["science_commit"]
    if re.fullmatch("[0-9a-f]{40}", science) is None:
        raise ValueError("Supply the reviewed science commit")
    cells = inventory()
    old = read(reg.REVIEW / "SOURCES.json")["greedy"]
    entries = {name: {"greedy": ref} for name, ref in old.items()}
    for name, records in index["endpoints"].items():
        if name not in cells or not records or set(records) - {"greedy", "sampled", "nonfinite"}:
            raise ValueError("Unregistered evidence index entry")
        if name in old and "greedy" in records:
            raise ValueError("Historical greedy sources are immutable")
        entries.setdefault(name, {}).update(records)

    scores, diagnostics_by_endpoint, failures = {"greedy": {}, "sampled": {}}, {}, {}
    order = None
    for name, refs in entries.items():
        a, s = cells[name]
        coord = coordinate(a, s)
        if "nonfinite" in refs:
            proof = read(within(root, refs["nonfinite"]))
            if (set(refs) != {"nonfinite"} or a.group != "h4" or a.lr != reg.HIGH or s != 17
                    or proof["run_id"] not in {f"a11_{name}_v{v}" for v in (1, 2)}
                    or proof["code_commit"] != science or proof["status"] != "failed_nonfinite_no_retry"
                    or proof["learning_rate"] != reg.HIGH or proof["loss"] not in {"nan", "inf", "-inf"}
                    or not 1 <= proof["optimizer_step"] <= a.p*a.k*a.e//8):
                raise ValueError("Invalid H4 scientific failure")
            failures[coord] = {"proof_sha256": refs["nonfinite"]["sha256"], **proof}
            continue
        path = within(reports if name in old else root, refs["greedy"])
        base, raw = grid.eval_request(replace(a, p=0), None, reports)
        _, spec = reg.validate_greedy(a, s, path, base, raw, science)
        ids, values = greedy(path)
        if order is not None and ids != order:
            raise ValueError("Frozen GSM8K question order differs")
        order = ids
        with ZipFile(path) as z:
            loss = last_losses(z, a.p*a.k*a.e//8) if a.p else None
        scores["greedy"][coord] = values
        diagnostics_by_endpoint[name] = {"greedy": {**diagnostics(path, loss), "archive_sha256": refs["greedy"]["sha256"],
                                                    "accuracy_pct": 100 * sum(values.values()) / len(ids)}}
        if "sampled" in refs:
            if not reg.samples(a):
                raise ValueError("Unregistered sampled endpoint")
            path = within(root, refs["sampled"])
            with ZipFile(path) as z:
                result = json.loads(z.read("RESULTS.json"))
                gen = json.loads(z.read("evaluation/generation/MANIFEST.json"))
                if (result["arm"] != a.name or gen["code_commit"] != science
                        or result["git"] != {"P012_CODE_COMMIT": science, "git_head": science, "git_status_porcelain": ""}):
                    raise ValueError("Sampled arm or scientific checkout differs")
                if not a.p:
                    model = grid.model_spec(a)
                    proof = gen["checkpoint_verification"]
                    if (proof["repo"], proof["initialization_revision"], proof["files"]) != (model["repo"], model["revision"], model["files"]):
                        raise ValueError("Untuned sampled snapshot verification differs")
            values = sampled(path, spec, ids)
            scores["sampled"][coord] = values
            diagnostics_by_endpoint[name]["sampled"] = {**diagnostics(path, loss), "archive_sha256": refs["sampled"]["sha256"],
                                                       "accuracy_pct": 100 * sum(values.values()) / len(ids)}
    for model, label, seed, rate in set(scores["greedy"]) | set(failures):
        if rate not in (reg.LOW, reg.HIGH):
            continue
        group = "h3" if model == reg.ANCHOR else "h4"
        rates = (1e-6, 3e-6) if group == "h3" else reg.H4_RATES
        counts = {r: sum(scores["greedy"][model, label, 17, r].values()) for r in rates}
        if reg.expansion(group, counts) != rate:
            raise ValueError("Evidence includes an untriggered boundary rate")
    return order, scores, diagnostics_by_endpoint, failures
