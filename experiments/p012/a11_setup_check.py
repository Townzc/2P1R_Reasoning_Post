"""Produce hash and runtime receipts for the shared A11 A800 host."""
import argparse
import hashlib
import importlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

from .evaluation import sha256_file
from .training_config import LI_COMMIT

SOURCE = Path(__file__).resolve().parent
REPORT = Path("reports/p012_20261111")
MODELS = ("Qwen__Qwen2.5-1.5B", "Qwen__Qwen2.5-1.5B-Instruct",
          "meta-llama__Llama-3.2-1B", "meta-llama__Llama-3.2-1B-Instruct")


def read(path):
    return json.loads(path.read_text())


def check_file(path, expected):
    if sha256_file(path) != expected:
        raise ValueError("Frozen digest mismatch: " + path.name)
    return {"bytes": path.stat().st_size, "sha256": expected}


def assets(root, private, make_snapshots):
    result = {"models": {}, "data": {}}
    for slug in (*MODELS, "UWNSL__MATH_training_split_short_cot"):
        spec = read(REPORT / "c1" / (slug + "_FILES.json"))
        files = {}
        for entry in spec["files"]:
            rel = Path(entry["path"])
            source = root / "assets" / slug / rel
            files[str(rel)] = check_file(source, entry["sha256"])
            if files[str(rel)]["bytes"] != entry["bytes"]:
                raise ValueError("Wrong asset size")
        if slug in MODELS and make_snapshots:
            snapshot = root / "hf" / ("models--" + spec["repo"].replace("/", "--")) / "snapshots" / spec["revision"]
            for rel, info in files.items():
                link = snapshot / rel
                link.parent.mkdir(exist_ok=True, parents=True)
                if not link.exists():
                    link.symlink_to((root / "assets" / slug / rel).resolve())
                elif link.resolve() != (root / "assets" / slug / rel).resolve():
                    check_file(link, info["sha256"])
        result["models" if slug in MODELS else "data"][spec["repo"]] = {"revision": spec["revision"], "files": files}
    c6 = private / "c6_frozen_v1"
    check_file(c6 / "MANIFEST.json", "c9e9916f23164e6977959c0686ca51389863ac651ed10e22eabc55533ab9e8a9")
    for task, frozen in read(c6 / "MANIFEST.json")["tasks"].items():
        entries = {f: check_file(c6 / task / f, info["sha256"]) for f, info in frozen["files"].items()}
        for f, field in [("PARENT_ORDER.json", "parent_order_sha256"), ("FOUR_SHOT_MESSAGES.json", "four_shot_messages_sha256")]:
            entries[f] = check_file(c6 / task / f, frozen[field])
        result["data"]["C6_" + task] = entries
    a10 = REPORT / "amendment10_training_review_v1"
    files = {}
    for manifest in sorted((a10 / "data").glob("p*_identities.json")):
        name = manifest.name.replace("_identities.json", ".jsonl")
        data = private / "training_data" / name
        identities = read(manifest)
        with data.open("rb") as stream:
            for line, row in zip(stream, identities, strict=True):
                if hashlib.sha256(line).hexdigest() != row["line_sha256"]:
                    raise ValueError("Private LogiQA training file differs from the accepted row hashes")
        files[name] = {"rows": len(identities), "sha256": sha256_file(data)}
    if len(files) != 5:
        raise ValueError("Missing LogiQA identity manifests")
    files["evaluation1572.jsonl"] = check_file(private / "evaluation1572.jsonl",
                                        read(a10 / "EVALUATION_MANIFEST.json")["private_input_sha256"])
    pilot = "a9_t0_logiqa_9b_train_n8_v1.json"
    files[pilot] = check_file(private / pilot, read(REPORT / "amendment9_logiqa_v1/requests" / pilot)["input_sha256"])
    result["data"]["LogiQA"] = files
    return result


def runtime(phase):
    if sys.version_info[:2] != (3, 11):
        raise ValueError("The main grid used Python 3.11")
    lock = SOURCE / ("requirements-" + phase + ".lock")
    versions = {}
    for name, expected in re.findall(r"^([A-Za-z0-9_.-]+)==([^\s;]+)", lock.read_text(), re.M):
        actual = metadata.version(name)
        if actual != expected:
            raise ValueError(f"{name}: expected {expected}, found {actual}")
        versions[name] = actual
    vcs_name = "llamafactory" if phase == "train" else "lm-eval"
    installed = metadata.distribution(vcs_name)
    if json.loads(installed.read_text("direct_url.json"))["vcs_info"]["commit_id"] != LI_COMMIT:
        raise ValueError("Pinned Git dependency mismatch")
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
    modules = ("torch", "transformers", "llamafactory.data.template", "flash_attn") if phase == "train" else (
               "torch", "transformers", "vllm", "math_verify", "lm_eval")
    for name in modules:
        importlib.import_module(name)
    gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=index,name,memory.total,driver_version",
                                   "--format=csv,noheader"], text=True).strip().splitlines()
    if len(gpu) != 2 or any("A800" not in line or "80GB" not in line for line in gpu):
        raise ValueError("Expected the confirmed dual-A800 host")
    return {"phase": phase, "python": platform.python_version(), "hardware": gpu, "lock_sha256": sha256_file(lock),
            "locked_packages": versions, "vcs_package": vcs_name, "vcs_version": installed.version, "vcs_revision": LI_COMMIT}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("assets", "train", "eval"))
    parser.add_argument("--root", type=Path, default=Path("/p012"))
    parser.add_argument("--private", type=Path, default=Path("/p012/private"))
    parser.add_argument("--make-snapshots", action="store_true")
    parser.add_argument("--receipt", type=Path, required=True)
    a = parser.parse_args()
    os.umask(0o077)
    proof = assets(a.root, a.private, a.make_snapshots) if a.phase == "assets" else runtime(a.phase)
    with a.receipt.open("x") as out:
        json.dump(proof, out, indent=2)
        out.write("\n")
