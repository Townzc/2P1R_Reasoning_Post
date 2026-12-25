"""Independent checks of the Addendum 9 Tinker request packet, from public files only.

Usage: python review_a11_addendum9_t.py REPORTS OUTPUT.json
REPORTS is reports/p012_20261111 at commit 322530b92 or later. No API or tokenizer is used.
"""
import collections
import hashlib
import json
import math
from pathlib import Path
import sys
import zipfile

R = Path(sys.argv[1])
T = R / "amendment11_addendum9_review_t_v1"
sha = lambda b: hashlib.sha256(b).hexdigest()
load = lambda p: json.loads(Path(p).read_bytes())
lines = lambda b: [json.loads(x) for x in b.splitlines()]
checks, info = {}, {}
req, t0, t12 = (load(T / f"{n}.json") for n in ("T12_REQUESTS", "T0_CHECKS", "T12_CHECKS"))
files = {"long": R / "a6_2_9b_m512_v1/long.jsonl", "concise": R / "a7_1_concise_data_v1/9b/concise.jsonl"}
rows = {k: lines(p.read_bytes()) for k, p in files.items()}
checks["frozen 512-row files match every binding"] = all(
    sha(files[k].read_bytes()) == t0["prefix"][k]["sha256"]
    and all(r["dataset"]["frozen_prefix_512_sha256"] == t0["prefix"][k]["sha256"] for r in req["training"] if r["data_kind"] == k)
    for k in files)
checks["long and concise rows pair up, 512 distinct questions, solution hashes hold"] = all(
    all(a[f] == b[f] for f in ("parent_id", "raw_problem", "gold")) for a, b in zip(rows["long"], rows["concise"], strict=True)
) and all(len(x) == 512 == len({r["parent_id"] for r in x})
          and all(sha(r["solution"].encode()) == r["solution_hash"] for r in x) for x in rows.values())
grid = collections.Counter((r["track"], r["model"], r["data_kind"], r["cell"], r["seed"]) for r in req["training"])
want = {(t, m, k, c, s) for t, m in (("T1", "Qwen/Qwen3.5-4B"), ("T2", "Qwen/Qwen3-8B"))
        for k in files for c in "LPR" for s in (17, 29)}
checks["24 requests equal the protocol grid"] = set(grid) == want and set(grid.values()) == {1}
shape = {"L": (512, 2, 128), "P": (4096, 2, 1024), "R": (512, 16, 1024)}
checks["doses, rank, batch, renderer and greedy evaluation"] = all(
    (r["dose"]["parents"], r["dose"]["epochs"], r["dose"]["expected_updates"]) == shape[r["cell"]]
    and (r["rank"], r["dose"]["effective_batch"], r["enable_thinking"], r["forecast"]["admitted"]) == (32, 8, False, False)
    and (r["post"]["questions"], r["post"]["temperature"], r["post"]["max_tokens"], r["post"]["protocol"]) == (5000, 0.0, 4096, "omi2")
    for r in req["training"])
orders = {}
for cell in "LPR":
    for seed in (17, 29):
        with zipfile.ZipFile(R / f"tinker_lora_qwen3_5_4b_math_{cell.lower()}_s{seed}_v1/evidence.zip") as z:
            old, log = json.loads(z.read("training/REQUEST.json")), lines(z.read("training/train_loss.jsonl"))
        new = next(r for r in req["training"] if (r["track"], r["cell"], r["seed"], r["data_kind"]) == ("T1", cell, seed, "long"))
        n = shape[cell][2]
        orders[cell, seed] = (
            old["learning_rate"] == new["learning_rate"] and old["rank"] == new["rank"] and old["dose"] == new["dose"]
            and len(log) == n and all(math.isclose(x["learning_rate"], old["learning_rate"] * .5 * (1 + math.cos(math.pi * i / n)),
                                                   rel_tol=1e-9, abs_tol=1e-15) for i, x in enumerate(log)))
checks["T1 repeats the recorded 4B recipe (rate, rank, dose, cosine schedule) in all six runs"] = all(orders.values())
with zipfile.ZipFile(R / "a6_2_9b_m512_v1/construction_evidence.zip") as z:
    raw = lines(z.read("raw.jsonl"))
with zipfile.ZipFile(R / "a7_1_concise_data_v1/9b/construction_evidence.zip") as z:
    raw2 = lines(z.read("raw.jsonl"))
checks["sampling seeds continue the recorded rule"] = (
    all(x["sampling_seed"] == 17 + 4 * x["question_number"] + x["attempt"] for x in raw)
    and all(x["sampling_seed"] == 7000 + 4 * x["row_number"] + x["attempt"] for x in raw2)
    and t0["first_new_long"]["sampling_seed"] == 17 + 4 * 571 + 1 and t0["first_new_concise"]["sampling_seed"] == 7000 + 4 * 513 + 1
    and max(x["question_number"] for x in raw) == 570)
spent = sum(len(x["prompt_token_ids"]) for x in raw + raw2) * .3e-6 + sum(len(x["token_ids"]) for x in raw + raw2) * .807e-6
info["projected cost of the new pairs at the recorded prices, USD"] = round(spent * 7, 2)
checks["T0 projection recomputed"] = abs(spent * 7 - float(t0["cost"]["measured_projection_usd"])) < .01
info["expected questions needed for 4,096 long solutions"] = round(4096 / (512 / 570))
b = req["T2-0"]
checks["T2-0 is the untuned 8B on the 500 zero-shot questions"] = (
    b["model"], b["questions"], b["shots"], b["enable_thinking"], b["sampler_path"], b["seed"]) == ("Qwen/Qwen3-8B", 500, 0, False, None, 17)
info["4B untuned MATH-500 correct"] = t12["4b_untuned_math500"]["correct"]
info["requests that need no new data"] = sorted(r["run_id"] for r in req["training"] if r["dataset"]["status"] == "frozen_prefix")
checks = {k: bool(v) for k, v in checks.items()}
Path(sys.argv[2]).write_text(json.dumps({"passed": sum(checks.values()), "total": len(checks), "checks": checks, "info": info},
                                        indent=1, ensure_ascii=False) + "\n")
print(sum(checks.values()), "of", len(checks), "checks passed")
sys.exit(0 if all(checks.values()) else 1)
