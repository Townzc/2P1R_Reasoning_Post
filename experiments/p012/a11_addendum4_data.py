"""Rebuild the Addendum 4 bindings from the accepted main-grid and A11 packets."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from .a11_grid_data import REDRAWS, checked, read
from .evaluation import sha256_file

REPORTS = Path("reports/p012_20261111")
REVIEW = REPORTS / "amendment11_addendum4_review_v1"
SIZES = (16, 32, 64, 128, 256)
SETTINGS = (("qwen_instruct", "math"), ("llama_instruct", "math"), ("llama_base", "gsm8k"))


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing frozen file differs: {path}")
    else:
        with path.open("xb") as out:
            out.write(data)


def put_index(path, values):
    put(path, (json.dumps(values, indent=2) + "\n").encode())


def materialize(main, reports, output):
    original = read(reports / "amendment11_grid_review_v1/MAIN_DATA.json")["tasks"]
    prefixes = {}
    for task in ("gsm8k", "math"):
        source = original[task]["p512_k1.jsonl"]
        rows = checked(main / task / "p512_k1.jsonl", source["sha256"]).read_bytes().splitlines(keepends=True)
        if len(rows) != source["rows"] or len({json.loads(r)["parent_id"] for r in rows}) != 512:
            raise ValueError("Expected 512 distinct parents in the frozen row order")
        files = {}
        for n in SIZES:
            name = f"p{n}_k1.jsonl"
            data = b"".join(rows[:n])
            put(output / "prefixes" / task / name, data)
            files[name] = {"rows": n, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        prefixes[task] = {"source": source, "files": files}
    packet = reports / "tier1_llama_instruct_gsm8k_s17_v1/K8_evidence.zip"
    with ZipFile(packet) as z:
        data = z.read("training/inputs/examples.jsonl")
        manifest = json.loads(z.read("training/MANIFEST.json"))
    digest = hashlib.sha256(data).hexdigest()
    records = [json.loads(row)["parent_id"] for row in data.splitlines()]
    if digest != manifest["dataset"]["sha256"] or len(set(records)) != 512 or set(Counter(records).values()) != {8}:
        raise ValueError("Original K8 packet changed")
    put_index(output / "DATA.json", {"prefixes": prefixes, "h2_k8": {
        "original_archive": str(packet.relative_to(reports)), "archive_sha256": sha256_file(packet),
        "member": "training/inputs/examples.jsonl", "rows": len(records), "bytes": len(data), "sha256": digest}})


def greedy_packets(reports):
    b0 = reports / "amendment11_b0_results_v1"
    result = {f"b0_{arm.lower()}": b0 / f"gsm8k_{arm}_evidence.zip" for arm in ("L", "P")}
    for redraw in REDRAWS:
        folder = reports / "amendment11_s1_s17_v1"
        packet, = folder.glob(f"a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw{redraw}_s17_v*_greedy_v*.zip")
        result[f"s1_{redraw}"] = packet
    for seed in (17, 29):
        for n in (512, 4096, 16384):
            name = f"a11_d_g1_llama_base_gsm8k_p{n}_k1_e2_s{seed}_v1_greedy_v1.zip"
            result[f"d_g1_{n}_s{seed}"] = reports / f"amendment11_d_g1_s{seed}_v1" / name
    for n in (512, 65536):
        name = f"a11_d_m1_qwen_instruct_math_p{n}_k1_e2_s17_v1_greedy_v1.zip"
        result[f"d_m1_{n}"] = reports / "amendment11_d_m1_s17_v1" / name
    return result


def freeze_checkpoints(reports, output):
    entries = {}
    for key, packet in greedy_packets(reports).items():
        with ZipFile(packet) as z:
            generation = json.loads(z.read("evaluation/generation/MANIFEST.json"))
            cfg = generation["config"]
            training = json.loads(z.read("training/MANIFEST.json"))
            hashes = {n: hashlib.sha256(z.read(n)).hexdigest() for n in
                      ("training/CHECKPOINT_FILES.json", "training/MANIFEST.json", "evaluation/inputs.jsonl",
                       "scores/labels.jsonl")}
            if (cfg["training_run_id"] != training["run_id"] or cfg["checkpoint_manifest_sha256"] != hashes["training/CHECKPOINT_FILES.json"]
                    or generation["input_sha256"] != hashes["evaluation/inputs.jsonl"] or cfg["protocol"] != "omi2"
                    or cfg["n"] != 1 or cfg["temperature"] != 0 or cfg["max_tokens"] != 4096):
                raise ValueError(f"Invalid greedy evidence for {key}")
            entries[key] = {"archive": str(packet.relative_to(reports)), "archive_sha256": sha256_file(packet),
                            "members_sha256": hashes, "training_run_id": training["run_id"],
                            "checkpoint_manifest_sha256": cfg["checkpoint_manifest_sha256"], "greedy_config": cfg,
                            "template_sha256": generation["chat_template_sha256"],
                            "questions": generation["input_rows"], "draws": 8 if cfg["task"] == "gsm8k" else 4}
    if len(entries) != 13 or len({e["training_run_id"] for e in entries.values()}) != 13:
        raise ValueError("Expected thirteen distinct retained checkpoints")
    put_index(output / "V1_CHECKPOINTS.json", entries)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("main", type=Path, help="Directory containing the two verified p512_k1 sources")
    p.add_argument("--reports", type=Path, default=REPORTS)
    p.add_argument("--output", type=Path, default=REVIEW)
    args = p.parse_args()
    materialize(args.main, args.reports, args.output)
    freeze_checkpoints(args.reports, args.output)
