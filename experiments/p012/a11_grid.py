"""Local A11 B1/D/E1/G1/S1/H1 endpoints using the reviewed trainer and scorer."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from . import a11_addendum4_data as add4
from . import a11_addendum6 as add6
from . import a11_addendum7 as add7
from . import a11_addendum8 as add8
from .a11_grid_data import checked, read, REDRAWS
from .a11_logiqa import VERSIONS
from .evaluation import EvalConfig, execution_commit, sha256_file
from .local_b0 import ROOT, SOURCE, launch, save, train, verify_versions
from .scoring import score_generation
from .termination_summary import summarize
from .training_config import CONFIG_CELLS, grid_dose, training_config

REPORT = Path("reports/p012_20261111")
REVIEW = REPORT / "amendment11_grid_review_v1"
MODEL_IDS = {
    **add8.s5.REPOS,
    "qwen_instruct": "Qwen/Qwen2.5-1.5B-Instruct",
    "llama_instruct": "meta-llama/Llama-3.2-1B-Instruct",
    "llama_base": "meta-llama/Llama-3.2-1B",
}
EVAL_VERSIONS = {"vllm": "0.11.0", "transformers": "4.56.2", "torch": "2.8.0", "math-verify": "0.8.0"}
SHAPES = {shape: name for name, shape in reversed(list(CONFIG_CELLS.items()))}


@dataclass(frozen=True)
class Arm:
    group: str
    model: str
    task: str
    p: int = 0
    k: int = 1
    e: int = 2
    redraw: int = 0
    lr: float = 1e-5
    loss_curve: bool = False

    @property
    def name(self):
        name = f"{self.group}_{self.model}_{self.task}_"
        if not self.p:
            return name + "base"
        name += f"p{self.p}_k{self.k}_e{self.e}"
        if self.redraw:
            name += f"_draw{self.redraw}"
        if self.lr != 1e-5:
            name += "_lr" + format(self.lr, ".0e").replace("-", "m")
        return name

    @property
    def family(self):
        return "llama3" if self.model.startswith("llama") else "qwen"

    @property
    def device(self):
        return int(self.group.startswith("d_"))

    @property
    def datafile(self):
        return f"s1_{self.redraw}.jsonl" if self.redraw else f"p{self.p}_k{self.k}.jsonl"


def arms():
    result = []
    for model in ("qwen_instruct", "llama_instruct"):
        result.extend(
            Arm("b1", model, "math", *shape) for shape in ((0, 1, 2), (512, 1, 2), (4096, 1, 2), (512, 1, 16))
        )
    for group, model, task in (
        ("d_g1", "llama_base", "gsm8k"),
        ("d_g2", "qwen_instruct", "gsm8k"),
        ("d_m1", "qwen_instruct", "math"),
        ("d_m2", "llama_instruct", "math"),
    ):
        for n in (512, 4096, 16384, 32768, 65536):
            result.append(Arm(group, model, task, n))
        if task == "gsm8k":
            result.append(Arm(group, model, task, 8192, 2))
    for model, task in (("llama_instruct", "gsm8k"), ("qwen_instruct", "math")):
        for n, e in ((512, 1), (512, 4), (512, 8), (2048, 4), (1024, 8), (512, 16)):
            result.append(Arm("e1", model, task, n, 1, e, loss_curve=(n, e) == (512, 16)))
    result.extend(
        Arm("g1", "llama_base", "gsm8k", p, k) for p, k in ((1024, 2), (1024, 8), (2048, 4), (2048, 8))
    )
    for model in ("llama_base", "qwen_instruct"):
        result.extend(Arm("s1", model, "gsm8k", 512, redraw=s) for s in REDRAWS)
    for lr in (3e-6, 3e-5):
        result.extend(Arm("h1", "llama_instruct", "gsm8k", p, 1, e, lr=lr) for p, e in ((4096, 2), (512, 16)))
    for model, task in add4.SETTINGS:
        result.extend(Arm("p1", model, task, p) for p in (0, *add4.SIZES))
    for p, k, e in ((512, 1, 2), (4096, 1, 2), (512, 8, 2), (512, 1, 16)):
        rates = (3e-6, 1e-5, 3e-5) if (p, e) == (512, 2) else (1e-5,)
        result.extend(Arm("h2", "llama_instruct", "gsm8k", p, k, e, lr=lr) for lr in rates)
    result.extend(add6.registered(Arm))
    result.extend(add7.registered(Arm))
    result.extend(add8.registered(Arm))
    return {a.name: a for a in result}


def provenance():
    commit = execution_commit()
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    changes = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"], text=True)
    if head != commit or changes:
        raise ValueError("Reviewed Git checkout and P012_CODE_COMMIT must agree, with a clean worktree")
    return {"P012_CODE_COMMIT": commit, "git_head": head, "git_status_porcelain": changes}


def dataspec(a, private, d0_sha):
    if a.group in add7.GROUPS | add8.GROUPS:
        return (add7.m1 if a.task == "math" else add7.data).bound_data(private, a)
    if a.group in add6.GROUPS:
        return add6.data.bound_data(private, a.p, a.k)
    if a.group == "b1":
        spec = read(REPORT / "amendment11_b1_v1/MANIFEST.json")["files"][str(a.p)]
        path = private / "b1" / a.datafile
    elif a.group == "p1":
        spec = read(add4.REVIEW / "DATA.json")["prefixes"][a.task]["files"][a.datafile]
        path = add4.REVIEW / "prefixes" / a.task / a.datafile
    elif a.group == "h2" and a.k == 8:
        spec = read(add4.REVIEW / "DATA.json")["h2_k8"]
        path = private / "c6_frozen_v1" / a.task / "K8.jsonl"
    elif a.group.startswith("d_"):
        if not d0_sha:
            raise ValueError("Supply the reviewed D0 STATS.json SHA-256")
        root = private / "d0_v1"
        task = read(checked(root / "STATS.json", d0_sha))["tasks"][a.task]
        if not task["trainable"] or a.p not in {512, 4096, 8192, 16384, task["top"]}:
            raise ValueError("Size is outside the admitted D ladder")
        spec = task["files"][a.datafile]
        path = root / a.task / a.datafile
    else:
        spec = read(REVIEW / "MAIN_DATA.json")["tasks"][a.task][a.datafile]
        path = private / "a11_grid_data" / a.task / a.datafile
    checked(path, spec["sha256"])
    if spec["rows"] != a.p * a.k:
        raise ValueError("Wrong P times K")
    return path, spec


def model_spec(a):
    repo = MODEL_IDS[a.model]
    spec = read(REPORT / "c1" / (repo.replace("/", "__") + "_FILES.json"))
    if a.model in add8.s5.REPOS and (spec["repo"], spec["revision"]) != (repo, add8.s5.REVISIONS[a.model]):
        raise ValueError("S5 model or revision differs")
    return {"repo": repo, "revision": spec["revision"], "family": a.family, "files": spec["files"]}


def lengths_and_encoder(a, model):
    from llamafactory.data.template import get_template_and_fix_tokenizer
    from llamafactory.hparams import DataArguments
    from transformers import AutoTokenizer

    snapshot = ROOT / "assets" / model["repo"].replace("/", "__")
    for item in model["files"]:
        if "tokenizer" in item["path"] or item["path"] in {
            "config.json",
            "vocab.json",
            "merges.txt",
            "special_tokens_map.json",
        }:
            checked(snapshot / item["path"], item["sha256"])
    tok = AutoTokenizer.from_pretrained(snapshot, local_files_only=True)
    template = get_template_and_fix_tokenizer(
        tok, DataArguments(template=a.family, cutoff_len=4096, packing=False, train_on_prompt=False)
    )
    if template.efficient_eos:
        raise ValueError("Unexpected efficient EOS")

    def encode(row):
        source, target = template.encode_oneturn(
            tok,
            [{"role": "user", "content": row["problem"]}, {"role": "assistant", "content": row["solution"]}],
        )
        return len(source) + len(target), len(target)

    return encode


def loss_sets(a, private, train_rows, encode, folder):
    table = read(REVIEW / "MAIN_DATA.json")["tasks"][a.task]
    held = checked(
        private / "a11_grid_data" / a.task / "holdout500_k1.jsonl", table["holdout500_k1.jsonl"]["sha256"]
    )
    held_rows = [json.loads(line) for line in held.open()]
    train_ids = {r["parent_id"] for r in train_rows}
    held_ids = {r["parent_id"] for r in held_rows}
    if len(train_ids) != 512 or len(held_ids) != 500 or train_ids & held_ids:
        raise ValueError("R-prime training and held-out parents must be complete and disjoint")
    folder.mkdir(parents=True, exist_ok=False)
    mapping, weights = {}, {}
    for group, rows in (("train", train_rows), ("held", held_rows)):
        by_length = defaultdict(list)
        for row in rows:
            total, n = encode(row)
            if total > 4096 or not n:
                raise ValueError("NLL inputs must preserve all target tokens")
            by_length[n].append(row)
        for n, bucket in sorted(by_length.items()):
            name = f"{group}_t{n}"
            path = folder / (name + ".jsonl")
            with path.open("x") as out:
                for row in bucket:
                    out.write(
                        json.dumps(
                            {"problem": row["problem"], "solution": row["solution"]}, ensure_ascii=False
                        )
                        + "\n"
                    )
            mapping[name] = {
                "file_name": str(path.resolve()),
                "columns": {"prompt": "problem", "response": "solution"},
            }
            weights[name] = {
                "group": group,
                "rows": len(bucket),
                "target_tokens": len(bucket) * n,
                "sha256": sha256_file(path),
            }
    save(folder / "BUCKETS.json", weights)
    return mapping, weights


def losses(state, weights):
    by_step = defaultdict(dict)
    for item in state["log_history"]:
        step = item["step"]
        for bucket in weights:
            key = "eval_" + bucket + "_loss"
            if key in item:
                if bucket in by_step[step] and item[key] != by_step[step][bucket]:
                    raise ValueError("Conflicting per-bucket losses")
                by_step[step][bucket] = item[key]
    if set(by_step) != set(range(0, 1025, 64)):
        raise ValueError("R-prime must have an evaluation before training and after each of 16 epochs")
    result = []
    for step, values in sorted(by_step.items()):
        if set(values) != set(weights):
            raise ValueError("Incomplete NLL evaluation")
        row = {"epoch": step // 64, "step": step}
        for group in ("train", "held"):
            selected = {k: w["target_tokens"] for k, w in weights.items() if w["group"] == group}
            row[group + "_nll_per_target_token"] = sum(values[k] * n for k, n in selected.items()) / sum(
                selected.values()
            )
        result.append(row)
    return result


def arm_recipe(a, model, seed):
    cell = SHAPES[a.p, a.k, a.e]
    dataset = "trainrows"
    if a.group in add8.GROUPS:
        dataset = add8.recipe_source(a)["dataset_name"]
    elif a.group in add6.GROUPS | add7.GROUPS:
        dataset = (add7 if a.group in add7.GROUPS else add6).recipe_source(a)["dataset_name"]
    config = training_config(
        model["repo"], model["revision"], a.family, dataset, "inputs", "checkpoint", seed, cell
    )
    config["learning_rate"] = a.lr
    return cell, config


def route_device(a, seed, requested):
    """Restrict the alternate route to M1 and registered Addendum 8 numeric runs."""
    if requested is None:
        return a.device
    if requested == 1 and a.group in add8.GROUPS:
        add8.disposition(a, seed)
        return requested
    if requested != 1 or a.group != "m1":
        raise ValueError("Only M1 may use the alternate numeric route")
    add7.disposition(a, seed)  # Reused B0 arms remain check-only under dispatch.
    return requested


def train_arm(a, args, run, git_info):
    path, spec = dataspec(a, args.private, args.d0_stats_sha)
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != spec["sha256"]:
        raise ValueError("Training bytes changed after the data check")
    rows = [json.loads(line) for line in blob.splitlines()]
    if len(rows) != spec["rows"]:
        raise ValueError("Frozen dataset row count differs")
    model = model_spec(a)
    cell, config = arm_recipe(a, model, args.seed)
    encode = lengths_and_encoder(a, model) if a.group == "b1" or a.loss_curve else None
    maximum = max((encode(r)[0] if a.group == "b1" else r["training_tokens"][a.family]) for r in rows)
    if maximum > 4096:
        raise ValueError("Frozen 4096-token limit exceeded")
    mapping = {
        config["dataset"]: {"file_name": "examples.jsonl", "columns": {"prompt": "problem", "response": "solution"}}
    }
    weights = None
    if a.loss_curve:
        extra, weights = loss_sets(a, args.private, rows, encode, args.private / "nll_inputs" / run.name)
        mapping.update(extra)
        config.update(
            do_eval=True,
            eval_strategy="epoch",
            eval_on_start=True,
            eval_dataset=",".join(extra),
            per_device_eval_batch_size=1,
            prediction_loss_only=True,
        )
    request = {
        "config": config,
        "model": model,
        "cell": cell,
        "versions": VERSIONS,
        "dose": grid_dose(cell),
        "length_report": {"maximum_full_tokens": maximum, "over_cutoff_rows": 0},
        "dataset": dict(spec, name=config["dataset"], jsonl=blob.decode("utf-8")),
    }
    train_kwargs = {}
    if a.group == "h4" and a.lr == add6.HIGH:
        train_kwargs["watch_nonfinite"] = True
    device = route_device(a, args.seed, getattr(args, "addendum7_device", None))
    train(run, request, json.dumps(mapping).encode(), device, f"GPU-{device + 1}", spec["sha256"], **train_kwargs)
    save(
        run / "A11_BINDING.json",
        dict(git_info, arm=a.name, dataset_sha256=spec["sha256"], d0_stats_sha256=args.d0_stats_sha),
    )
    if weights is not None:
        save(run / "NLL_BUCKETS.json", weights)
        save(run / "NLL.json", losses(read(run / "checkpoint/trainer_state.json"), weights))


def eval_request(a, run, reference_root):
    specs = read(REVIEW / "EVALUATION_SOURCES.json")
    source_model = "qwen_instruct" if a.group == "s5" else a.model
    ref = specs[source_model + "_" + a.task]
    archive = checked(reference_root / ref["path"], ref["sha256"])
    with zipfile.ZipFile(archive) as z:
        ev = json.loads(z.read("evaluation/REQUEST.json"))
    raw = ev["input_jsonl"].encode()
    if hashlib.sha256(raw).hexdigest() != ev["input_sha256"]:
        raise ValueError("Frozen evaluation input changed")
    for name, digest in ev["source_sha256"].items():
        checked(SOURCE / name, digest)
    model = model_spec(a)
    config = dict(ev["config"])
    if a.group == "b1":
        r1 = specs["B1_R1"]
        config = dict(read(checked(reference_root / r1["path"], r1["sha256"]))["config"])
        config["template_family"] = a.family
        rows = [json.loads(line) for line in raw.split(b"\n") if line]
        if len(rows) != 5000 or len({r["math500_id"] for r in rows if r["math500_id"] is not None}) != 500:
            raise ValueError("B1 needs the full MATH file and the original MATH-500 tags")
        if any(set(row) - {"id", "problem", "gold", "math500_id"} for row in rows):
            raise ValueError("Do not inject another protocol's messages into B1")
    else:
        config["chat_template_file"] = str(SOURCE / "templates" / (a.family + ".jinja"))
    config.update(
        revision=model["revision"], model=model["repo"], training_run_id=None, checkpoint_manifest_sha256=None
    )
    if a.p:
        config.update(
            model=str(run / "checkpoint"),
            training_run_id=run.name,
            checkpoint_manifest_sha256=sha256_file(run / "CHECKPOINT_FILES.json"),
        )
    if a.group in {"p1", "h2", "v1"} | add6.GROUPS | add7.GROUPS | add8.GROUPS:
        count = 1319 if a.task == "gsm8k" else 5000
        ids = [json.loads(row)["id"] for row in raw.split(b"\n") if row]
        if (len(ids) != count or len(set(ids)) != count or config["protocol"] != "omi2"
                or config["template_family"] != a.family or not config["apply_chat_template"]
                or (config["temperature"], config["n"], config["max_tokens"]) != (0, 1, 4096)):
            raise ValueError("Addendum 4 requires the original full main-grid greedy reference")
    EvalConfig(**config).validate()
    return config, raw


def evaluate(a, args, run, git_info):
    device = route_device(a, args.seed, getattr(args, "addendum7_device", None))
    if a.p and a.group in {"m1"} | add8.GROUPS and read(run / "TIMING.json")["device_index"] != device:
        raise ValueError("Training and evaluation must use the same physical device")
    verify_versions(EVAL_VERSIONS)
    if a.p:
        _, spec = dataspec(a, args.private, args.d0_stats_sha)
        bind = read(run / "A11_BINDING.json")
        if (
            bind["arm"] != a.name
            or bind["dataset_sha256"] != spec["sha256"]
            or bind["git_head"] != git_info["git_head"]
        ):
            raise ValueError("Training run differs from the requested arm")
    else:
        from huggingface_hub import snapshot_download

        model = model_spec(a)
        snapshot = Path(
            snapshot_download(
                model["repo"], revision=model["revision"], cache_dir="/p012/hf", local_files_only=True
            )
        )
        for item in model["files"]:
            checked(snapshot / item["path"], item["sha256"])
    config, raw = eval_request(a, run, args.references)
    work = ROOT / "runs" / (run.name + f"_greedy_v{args.eval_attempt}")
    work.mkdir(parents=True, exist_ok=False)
    inp = work / "inputs.jsonl"
    inp.write_bytes(raw)
    save(work / "config.json", config)
    save(work / "REQUEST.json", dict(git_info, arm=a.name, config=config, input_sha256=sha256_file(inp)))
    start = time.monotonic()
    launch(
        work,
        "generation",
        [
            sys.executable,
            "-m",
            "experiments.p012.evaluation",
            "--config",
            str(work / "config.json"),
            "--inputs",
            str(inp),
            "--output",
            str(work / "generation"),
        ],
        device,
        f"GPU-{device + 1}",
    )
    score = score_generation(inp, work / "generation", work / "scores", li_math_verify=a.group == "b1")
    termination = summarize(inp, work / "generation", work / "scores")
    save(work / "TERMINATION.json", termination)
    outcome = {
        "all": termination["all"],
        "math500": termination["math500"],
        "primary_accuracy": score["accuracy"],
    }
    if a.group == "p1":
        outcome["mean_output_tokens"] = score["mean_completion_tokens"]
    if a.group == "b1":
        ids = {r["id"] for r in map(json.loads, inp.open()) if r["math500_id"] is not None}
        labels = [r for r in map(json.loads, (work / "scores/labels.jsonl").open()) if r["id"] in ids]
        correct = sum(r["correct_exact_or_math_verify"] for r in labels)
        if len(labels) != 500:
            raise ValueError("Incorrect MATH-500 label join")
        outcome.update(
            primary_accuracy=score["primary_accuracy"],
            primary_metric=score["primary_metric"],
            full_primary={
                "correct": round(score["primary_accuracy"] * score["questions"]),
                "total": score["questions"],
            },
            math500_primary={"correct": correct, "total": 500, "accuracy": correct / 500},
        )
    save(
        work / "RESULTS.json",
        dict(
            outcome,
            arm=a.name,
            git=git_info,
            evaluation_wall_seconds_including_scoring=time.monotonic() - start,
            train=read(run / "TIMING.json") if a.p else None,
            generation=read(work / "TIMING.json"),
        ),
    )
    write_evidence(work, run if a.p else None)


def write_evidence(work, run=None):
    with zipfile.ZipFile(work / "evidence.zip", "x", zipfile.ZIP_DEFLATED) as z:
        for folder, prefix in [(work, "evaluation")] + ([(run, "training")] if run else []):
            for f in sorted(folder.rglob("*")):
                rel = f.relative_to(folder)
                if not f.is_file() or f == work / "evidence.zip":
                    continue
                if rel.parts[0] == "checkpoint" and f.name not in {
                    "trainer_state.json",
                    "train_results.json",
                    "all_results.json",
                }:
                    continue
                path = (
                    rel
                    if prefix == "evaluation"
                    and rel.parts[0] in {"scores", "RESULTS.json", "TERMINATION.json"}
                    else Path(prefix) / rel
                )
                z.write(f, str(path))


def main():
    from . import a11_v1
    options = arms()
    sampled = {"v1_" + key: spec for key, spec in read(add4.REVIEW / "V1_CHECKPOINTS.json").items()}
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("list", "check", "train", "eval"))
    p.add_argument("arm", nargs="?", choices=(*options, *sampled))
    p.add_argument("--seed", type=int, choices=(17, 29), default=17)
    p.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    p.add_argument("--eval-attempt", type=int, choices=(1, 2), default=1)
    p.add_argument("--private", type=Path, default=ROOT / "private")
    p.add_argument("--references", type=Path, default=REPORT)
    p.add_argument("--d0-stats-sha")
    p.add_argument("--addendum7-device", type=int, choices=(1,), help="Use the second A800 for M1 or Addendum 8")
    p.add_argument("--sampled", action="store_true", help="Use the Addendum 6 sampling scope for eval or check")
    p.add_argument(
        "--e1-one-epoch-updates",
        type=int,
        choices=(64,),
        help="Use only after the owner resolves the A11 single-epoch step discrepancy",
    )
    args = p.parse_args()
    os.umask(0o077)
    if args.addendum7_device is not None:
        if args.phase == "list" or args.arm not in options:
            p.error("An alternate device requires a registered numeric arm")
        try:
            route_device(options[args.arm], args.seed, args.addendum7_device)
        except ValueError as exc:
            p.error(str(exc))
    if args.phase == "list":
        print("\n".join((*options, *sampled)))
        return
    if not args.arm:
        p.error("Choose a listed arm")
    registry = add7 if args.arm in options and options[args.arm].group in add7.GROUPS else add6
    if args.arm in options and options[args.arm].group in add8.GROUPS:
        registry = add8
    if args.sampled and (args.arm not in options or options[args.arm].group not in registry.GROUPS
                         or args.phase not in ("eval", "check") or not registry.samples(options[args.arm])):
        p.error("Sampling is limited to registered sampled cells")
    if args.arm in sampled:
        if args.phase == "train" or args.seed != 17 or args.attempt != 1:
            p.error("V1 evaluates the named retained checkpoint only")
        spec = sampled[args.arm]
        model = "llama_base" if spec["greedy_config"]["template_family"] == "llama3" else "qwen_instruct"
        template = Arm("v1", model, spec["greedy_config"]["task"])
        _, raw = eval_request(template, None, args.references)
        cfg = a11_v1.sampled_config(spec, raw)
        if args.phase == "check":
            print(json.dumps({"arm": args.arm, "config": cfg, "questions": spec["questions"]}))
        else:
            verify_versions(EVAL_VERSIONS)
            work = ROOT / "runs" / f"a11_{args.arm}_sampled_v{args.eval_attempt}"
            a11_v1.evaluate(work, args.arm, cfg, spec, raw, provenance(), launch, write_evidence)
        return
    a = options[args.arm]
    if registry in (add7, add8):
        try:
            registry.disposition(a, args.seed)
        except ValueError as exc:
            p.error(str(exc))
    elif args.seed == 29 and not (a.group == "b1" and a.p or a.group == "d_g1" and a.p in (512, 4096, 16384)
                               or add6.secondary_seed(a)):
        p.error("Seed 29 is limited to the registered secondary training runs")
    if a.group in registry.GROUPS:
        from . import a11_addendum6_run as runner
        if runner.dispatch(a, args, registry):
            return
    if args.phase == "check":
        details = dataspec(a, args.private, args.d0_stats_sha)[1] if a.p else {}
        ref, _ = eval_request(replace(a, p=0), None, args.references)
        print(
            json.dumps(
                dict(
                    arm=a.name,
                    data=details,
                    config=ref,
                    dose=grid_dose(SHAPES[a.p, a.k, a.e]) if a.p else None,
                )
            )
        )
        return
    git_info = provenance()
    run = ROOT / "training" / f"a11_{a.name}_s{args.seed}_v{args.attempt}"
    if args.phase == "train":
        if not a.p:
            p.error("Untrained baselines use eval")
        if a.group == "e1" and a.e == 1 and args.e1_one_epoch_updates != 64:
            p.error("The registered 32 steps conflict with 512 / 8 = 64. Resolve before this arm.")
        train_arm(a, args, run, git_info)
    else:
        evaluate(a, args, run, git_info)


if __name__ == "__main__":
    main()
