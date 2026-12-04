"""CPU-only comparison of the B3 seed-29 candidates with the audited seed-17 runs."""
import argparse
import ast
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
from contextlib import redirect_stderr
from unittest.mock import patch
from zipfile import ZipFile

OLD = "085f5ffcce3604ed25d5574d0760fc6c6021a50d"
NEW = "8c4bce33aa89dd596a53e8dfe4648456285a227a"
ADAM = "0e483b014484e6e1313f68e91f2c3cef46c35347"
ROUTER = "8311d86c3b9d0ffdf51ad8629a9915d04998e828"
SCI_FILE = "experiments/p012/a11_logiqa.py"
ROUTE_FILE = "operations/p012/a11_b3_seed29_transport.py"
MEM_FILE = "operations/p012/a11_b3_adam_transport.py"


def tree(source):
    return {node.name: node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}


def main(science, transport):
    def git(*args):
        return subprocess.check_output(["git", *map(str, args)])

    assert git("-C", science, "rev-parse", "HEAD").decode().strip() == NEW
    assert git("-C", transport, "rev-parse", "HEAD").decode().strip() == ROUTER
    assert git("diff", "--name-only", OLD, NEW).decode().splitlines() == [SCI_FILE]
    assert git("diff", "--name-only", ADAM, ROUTER).decode().splitlines() == [ROUTE_FILE]
    before, after = tree(git("show", OLD + ":" + SCI_FILE)), tree((science / SCI_FILE).read_bytes())
    frozen = ("inputs", "model_spec", "read_examples", "full_lengths", "checked_snapshot", "template_tokenizer",
              "pilot_scorer", "frozen_classifier", "screen", "extension", "tolerant_correct")
    for name in frozen:
        assert ast.dump(before[name]) == ast.dump(after[name])
    for target in ("LLM", "SamplingParams"):
        def call(node):
            match, = [n for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                      and n.func.id == target]
            return ast.dump(match)
        assert call(before["generate"]) == call(after["generate"])
    sys.path.insert(0, str(science))
    from experiments.p012 import a11_logiqa as logiqa
    loader = importlib.util.spec_from_file_location("seed29_route", transport / ROUTE_FILE)
    route = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(route)
    assert route.SCIENCE == NEW
    core = (transport / MEM_FILE).read_bytes()
    assert core == git("show", ADAM + ":" + MEM_FILE) and sha256(core).hexdigest() == route.ADAPTER_SHA
    out = {}
    directory = Path(__file__).resolve().parents[1] / "amendment11_b3_corrected_qwen_s17_v1"
    for arm in ("L", "P", "R"):
        with ZipFile(directory / (arm + ".zip")) as z:
            old = json.loads(z.read("training/MANIFEST.json"))
        cell, dataset = logiqa.ARMS[arm]
        model = old["model"]
        cfg = logiqa.training_config(model["repo"], model["revision"], "qwen", dataset, "inputs", "checkpoint", 29, cell)
        cfg["cutoff_len"] = logiqa.TRAINING_CUTOFF
        changes = sorted(k for k in cfg.keys() | old["config"].keys() if cfg.get(k) != old["config"].get(k))
        assert changes == ["data_seed", "seed"] and all(old["config"][k] == 17 and cfg[k] == 29 for k in changes)
        assert logiqa.grid_dose(cell) == old["dose"] and dataset == old["dataset"]["name"]
        run = logiqa.training_dir("qwen", arm, 29)
        assert run != logiqa.training_dir("qwen", arm) and logiqa.result_dir("qwen", arm, "test", 29) != logiqa.result_dir("qwen", arm, "test")
        effective = dict(cfg, dataset_dir=str(run / "inputs"), output_dir=str(run / "checkpoint"))
        manifest = dict(old, effective_config=effective, code_commit=NEW, run_id=run.name)
        assert route.checked_run(effective, run, manifest) == old["dose"]["expected_updates"]
        for key, value in {"seed": 17, "data_seed": 17, "cutoff_len": 4096, "per_device_train_batch_size": 4}.items():
            incorrect = dict(effective, **{key: value})
            try:
                route.checked_run(incorrect, run, dict(manifest, effective_config=incorrect))
            except ValueError:
                pass
            else:
                raise AssertionError(key)
        out[arm] = {"updates": old["dose"]["expected_updates"], "training_sha256": old["dataset"]["sha256"],
                    "changed_recipe_keys": changes, "run": run.name}
    for family, arm, phase, mode in (("qwen", "S2", "train", "test"), ("qwen", "S4", "train", "test"),
                                    ("llama3", "L", "train", "test"), ("qwen", "base", "screen", "test"),
                                    ("qwen", "L", "infer", "pilot")):
        args = ["b3", phase, family, "--arm", arm, "--mode", mode, "--training-seed", "29", "--private", ".", "--assets", "."]
        with patch.object(sys, "argv", args), redirect_stderr(io.StringIO()):
            try:
                logiqa.main()
            except SystemExit as exc:
                assert exc.code == 2
            else:
                raise AssertionError(args)
    return {"science_commit": NEW, "entry_commit": ROUTER, "base_science": OLD, "base_transport": ADAM,
            "original_adapter_sha256": route.ADAPTER_SHA, "entry_sha256": sha256((transport / ROUTE_FILE).read_bytes()).hexdigest(),
            "frozen_functions": list(frozen), "unchanged_generator_calls": ["LLM", "SamplingParams"],
            "negative_recipe_checks": 12, "rejected_unregistered_cli_routes": 5, "cells": out}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("science", type=Path)
    parser.add_argument("transport", type=Path)
    args = parser.parse_args()
    print(json.dumps(main(args.science.resolve(), args.transport.resolve()), indent=2))
