"""CPU check and admission for the Addendum 6 grid entry point."""

from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from . import a11_addendum6 as reg, a11_grid as grid, a11_v1 as v1
from .a11_grid_data import checked, read
from .evaluation import sha256_file


def public_config(cfg):
    cfg = dict(cfg)
    cfg["chat_template_file"] = "templates/" + Path(cfg["chat_template_file"]).name
    if cfg["training_run_id"]:
        cfg["model"] = "checkpoint:" + cfg["training_run_id"]
    return cfg


@lru_cache(None)
def original_recipe(references, name, digest, manifest_sha):
    path = checked(references / name, digest)
    with ZipFile(path) as z:
        raw = z.read("training/MANIFEST.json")
    if sha256(raw).hexdigest() != manifest_sha:
        raise ValueError("Original training manifest differs")
    return json.loads(raw)


def describe(a, seed, private, references, reg=reg):
    cfg, raw = grid.eval_request(replace(a, p=0), None, references)
    row = {"arm": a.name, "seed": seed, "disposition": reg.disposition(a, seed), "training": None,
           "input_sha256": sha256(raw).hexdigest(), "questions": len(raw.splitlines()),
           "model": cfg["model"], "revision": cfg["revision"]}
    if a.p:
        _, file = grid.dataspec(a, private, None)
        cell, recipe = grid.arm_recipe(a, grid.model_spec(a), seed)
        dose = grid.grid_dose(cell)
        source = reg.recipe_source(a)
        t = original_recipe(references, source["archive"], source["sha256"], source["training_manifest_sha256"])
        old = dict(t["config"])
        physical_output = old["output_dir"] == str(grid.ROOT / "training" / t["run_id"] / "checkpoint")
        if physical_output:
            old["output_dir"] = "checkpoint"
        source_dose = dose
        permitted = {"learning_rate", "seed", "data_seed"}
        if a.group == "e2":
            source_dose = grid.grid_dose(grid.SHAPES[512, 1, 2])
            permitted.add("num_train_epochs")
        if a.group == "s5":
            permitted.update(("model_name_or_path", "model_revision"))
        if (set(old) != set(recipe) or file["sha256"] != t["dataset"]["sha256"] or
                any(source_dose[k] != t["dose"][k] for k in ("parents", "paths_per_parent", "epochs", "expected_updates"))):
            raise ValueError("Dose, data, or training keys differ from reference")
        diff = {k: {"reference": old[k], "requested": v} for k, v in recipe.items() if old[k] != v}
        if set(diff) - permitted:
            raise ValueError(f"Unregistered training differences: {sorted(diff)}")
        row["training"] = {"source": source["archive"], "source_sha256": source["sha256"], "data": file,
                           "dose": dose, "config": recipe, "actual_differences": diff,
                           "reference_output_dir_was_absolute_checkpoint": physical_output}
    old = reg.historical(a, seed)
    if old:
        packet = checked(references / old["archive"], old["sha256"])
        _, spec = reg.validate_greedy(a, seed, packet, cfg, raw, None)
    else:
        # A digest of zeroes is a check-only placeholder. Runtime requires the scored greedy archive.
        greedy = dict(cfg)
        if a.p:
            ident = f"a11_{reg.key(a, seed)}_v1"
            greedy.update(model=str(grid.ROOT / "training" / ident / "checkpoint"), training_run_id=ident,
                          checkpoint_manifest_sha256="0" * 64)
        spec = {"greedy_config": greedy, "questions": row["questions"], "draws": 1 if a.task == "math" else 8,
                "members_sha256": {"evaluation/inputs.jsonl": row["input_sha256"]},
                "training_run_id": greedy["training_run_id"], "checkpoint_manifest_sha256": greedy["checkpoint_manifest_sha256"],
                "template_sha256": sha256_file(grid.SOURCE / "templates" / (a.family + ".jinja"))}
    row["greedy_configuration"] = public_config(spec["greedy_config"])
    row["model_identity"] = "retained" if old else ("pinned_hub" if not a.p else "preflight_placeholder")
    if reg.samples(a):
        row["sampling_configuration"] = public_config(v1.sampled_config(spec, raw))
    return row


def check_attempt(a, args, root, mode):
    prefix = "a11_" + reg.key(a, args.seed)
    if args.attempt == 2:
        if mode not in ("train", "conditional"):
            raise ValueError("A retained or untuned endpoint has no second training attempt")
        if args.phase == "train":
            prior = root / "training" / (prefix + "_v1")
            status = prior / "STATUS.json"
            if not prior.is_dir() or status.exists() and read(status)["success"]:
                raise ValueError("Training retry needs a preserved unsuccessful first attempt")
    if args.phase == "eval" and args.eval_attempt == 2:
        kind = "sampled" if args.sampled else "greedy"
        prior = root / "runs" / f"{prefix}_v{args.attempt}_{kind}_v1"
        if not prior.is_dir() or (prior / "RESULTS.json").exists() or (prior / "evidence.zip").exists():
            raise ValueError("Evaluation retry needs a preserved unsuccessful first attempt")


def dispatch(a, args, reg=reg):
    mode = reg.disposition(a, args.seed)
    if args.phase == "check":
        print(json.dumps(describe(a, args.seed, args.private, args.references, reg)))
        return True
    if args.phase == "train" and mode not in ("train", "conditional"):
        raise ValueError(f"This endpoint is {mode} and has no new training")
    if args.phase == "eval" and not args.sampled and mode in ("retained_h1_h2", "reuse_b0"):
        raise ValueError("Use the reviewed greedy archive for this retained endpoint")
    git = grid.provenance()
    cfg, raw = grid.eval_request(replace(a, p=0), None, args.references)
    root = grid.ROOT
    check_attempt(a, args, root, mode)
    science = git["git_head"]
    reg.check_condition(a, args.references, root / "runs", cfg, raw, science)
    storage = None
    if args.phase == "train":
        if a.group == "h4" and a.lr == reg.HIGH:
            if any((root / "training").glob(f"a11_{reg.key(a, args.seed)}_v*/NONFINITE_LOSS.json")):
                raise ValueError("H4 upper-bound loss failed scientifically; retry forbidden")
        storage = reg.check_space(a.model, root / "training", root / "runs")
    device = grid.route_device(a, args.seed, getattr(args, "addendum7_device", None))
    print(json.dumps({"arm": a.name, "seed": args.seed, "phase": "sampled" if args.sampled else args.phase,
                      "attempt": args.attempt, "eval_attempt": args.eval_attempt, "scientific_head": science,
                      "registered_device": device, "disposition": mode, "storage": storage}), file=sys.stderr, flush=True)
    if not args.sampled:
        return False
    grid.verify_versions(grid.EVAL_VERSIONS)
    packet = reg.greedy_packet(a, args.seed, args.references, root / "runs", attempt=args.attempt)
    _, spec = reg.validate_greedy(a, args.seed, packet, cfg, raw, science)
    if a.p and mode != "retained_h1_h2" and spec["training_run_id"] != f"a11_{reg.key(a, args.seed)}_v{args.attempt}":
        raise ValueError("Scored greedy archive names a different training attempt")
    work = root / "runs" / f"a11_{reg.key(a, args.seed)}_v{args.attempt}_sampled_v{args.eval_attempt}"
    launcher = grid.launch
    if a.group == "s5":
        training = root / "training" / spec["training_run_id"]
        launcher = reg.s5.sample_launcher(device, training, packet.parent, launcher)
    v1.evaluate(work, a.name, v1.sampled_config(spec, raw), spec, raw, git, launcher, grid.write_evidence)
    return True
