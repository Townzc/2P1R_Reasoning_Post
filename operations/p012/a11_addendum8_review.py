"""Replay Addendum 8 numeric checks using released evidence and a native CPU receipt."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from experiments.p012 import a11_addendum8 as reg, a11_grid as grid
from experiments.p012.a11_grid_data import read
from operations.p012.a11_addendum6_review import record
from operations.p012.a11_addendum7_review import recipe_path, write


def native_files(private, models):
    files, validators, checked = {}, {}, {}
    for task, data in (("gsm8k", reg.prev.data), ("math", reg.prev.m1)):
        validators[task] = grid.sha256_file(Path(data.__file__))
        for p, k in ((512, 1), (4096, 1), (512, 8)):
            path = private / data.relative_source(task, p, k)
            files[f"{task}/p{p}_k{k}"] = data.file_spec(path.read_bytes(), task, p, k)
    for key in models:
        spec = grid.model_spec(grid.Arm("e2", key, "gsm8k"))
        folder = grid.ROOT / "assets" / spec["repo"].replace("/", "__")
        for row in spec["files"]:
            grid.checked(folder / row["path"], row["sha256"])
        checked[key] = {"repo": spec["repo"], "revision": spec["revision"], "files_checked": len(spec["files"]),
                        "manifest_sha256": grid.sha256_file(grid.REPORT / "c1" / (folder.name + "_FILES.json"))}
    return {"protocol": reg.PROTOCOL, "cpu_only": True, "files": files, "models": checked, "validators": validators}


def sources(cells, private, native):
    if native["protocol"] != reg.PROTOCOL or not native["cpu_only"]:
        raise ValueError("Wrong host receipt")
    recipes = {}
    for a in cells:
        key = reg.recipe_key(a)
        if key in recipes:
            continue
        source = reg.source_arm(a)
        path = recipe_path(source, grid.REPORT)
        data = reg.prev.data if a.task == "gsm8k" else reg.prev.m1
        with ZipFile(path) as z:
            raw = z.read("training/MANIFEST.json")
            manifest = json.loads(raw)
            blob = z.read("training/inputs/examples.jsonl")
        spec = data.file_spec(blob, a.task, a.p, a.k)
        model = grid.model_spec(source)
        target = grid.model_spec(a)
        identity = native["models"][a.model]
        if (native["validators"][a.task] != grid.sha256_file(Path(data.__file__))
                or spec != native["files"][f"{a.task}/p{a.p}_k{a.k}"]
                or spec["sha256"] != manifest["dataset"]["sha256"]
                or any(model[k] != manifest["model"][k] or target[k] != identity[k] for k in ("repo", "revision"))
                or identity["files_checked"] != len(target["files"])
                or identity["manifest_sha256"] != grid.sha256_file(
                    grid.REPORT / "c1" / (target["repo"].replace("/", "__") + "_FILES.json"))):
            raise ValueError("Native file, model or training archive differs")
        reg.prev.data.previous.write_once(private / data.relative_source(a.task, a.p, a.k), blob)
        recipes[key] = {**record(path, grid.REPORT), "dataset_name": manifest["config"]["dataset"],
                        "training_manifest_sha256": sha256(raw).hexdigest()}
    return {"protocol": reg.PROTOCOL, "training_recipes": recipes}


def check(a, private):
    seed = reg.seed_for(a)
    cmd = [sys.executable, "-B", "-m", "operations.p012.a11_addendum8_exec", "check", a.name,
           "--seed", str(seed), "--private", str(private)]
    raw = subprocess.check_output(cmd)
    if subprocess.check_output(cmd + ["--device", "1"]) != raw:
        raise ValueError("Physical route changed the CPU receipt")
    row = json.loads(raw)
    if (row["arm"], row["seed"], row["questions"]) != (a.name, seed, 5000 if a.task == "math" else 1319):
        raise ValueError("Unexpected cell or test set")
    if ("sampling_configuration" in row) != reg.samples(a):
        raise ValueError("Unexpected sampling scope")
    if a.p:
        train = row["training"]
        if train["dose"]["expected_updates"] != a.p * a.k * a.e // 8:
            raise ValueError("Wrong step count")
        allowed = {"learning_rate", "seed", "data_seed"} if a.group == "m2" else {"learning_rate", "num_train_epochs"}
        if a.group == "s5":
            allowed = {"model_name_or_path", "model_revision", "learning_rate"}
        if set(train["actual_differences"]) - allowed:
            raise ValueError("Unregistered change to recipe")
    return row


def packet_a(private):
    cells = [a for a in reg.registered(grid.Arm) if a.group in {"e2", "m2"}]
    root = reg.REVIEW_A
    write(root, "SOURCES.json", sources(cells, private, read(root / "DATA.json")))
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda a: check(a, private), cells))
    counts = Counter(a.group for a in cells)
    if counts != {"m2": 16, "e2": 10}:
        raise ValueError("Unexpected scope")
    write(root, "CHECKS.json", {"counts": dict(counts), "identical_device_checks": [0, 1], "checks": rows})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    if args.native:
        print(json.dumps(native_files(args.private, ("qwen_instruct", "llama_instruct", "llama_base")), indent=2))
    else:
        packet_a(args.private)
