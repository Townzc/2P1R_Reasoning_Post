"""Independent CPU checks of Addendum 9 packets A and B and the first 14 C1 endpoints.

Usage: python review_a11_addendum9_ab.py REPORTS OUTPUT.json
REPORTS is reports/p012_20261111 at commit a7b4ce8e2 of codex/icml-acl-2027.
The scorer and the evidence checks here are written separately from the packet's code.
"""
import collections
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

import numpy as np

R = Path(sys.argv[1])
A = R / "amendment11_addendum9_results_v1"
SCIENCE = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
ENV = {"CUBLAS_WORKSPACE_CONFIG": ":4096:8", "FLASH_ATTENTION_DETERMINISTIC": "1", "PYTHONHASHSEED": "17"}
DRAWS = (20261203, 20261204, 20261205)
sha = lambda b: hashlib.sha256(b).hexdigest()
load = lambda p: json.loads(Path(p).read_bytes())
lines = lambda b: [json.loads(x) for x in b.splitlines()]
checks, info = {}, {}


def boxed(text):
    i = text.rfind("\\boxed{")
    if i < 0:
        return None
    depth = 0
    for j in range(i + 6, len(text)):
        depth += (text[j] == "{") - (text[j] == "}")
        if depth == 0:
            return text[i + 7:j]


def number(s):
    if s is None:
        return None
    for x in ("\\$", "$", ",", "\\%", "%", "\\!"):
        s = s.replace(x, "")
    s = re.sub(r"\\text\{.*?\}|\\mathrm\{.*?\}|\\,|\\ ", "", s).strip()
    return float(s) if re.fullmatch(r"-?\d+(?:\.\d+)?|-?\.\d+", s) else s


# ---- packet A
data = load(R / "amendment11_addendum9_review_a_v1/DATA.json")
frozen = load(R / "amendment11_grid_review_v1/MAIN_DATA.json")["tasks"]["gsm8k"]
with zipfile.ZipFile(R / "tier1_qwen_instruct_gsm8k_s17_v1/P_evidence.zip") as z:
    main = {r["parent_id"]: r for r in lines(z.read("training/inputs/examples.jsonl"))}
held = None
s1_ok, first_ok, shared = [], [], {}
train_ids = set(main)
for d in DRAWS:
    path = sorted((R / "amendment11_s1_s17_v1").glob(f"a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw{d}_s17_v*_greedy_v1.zip"))[-1]
    with zipfile.ZipFile(path) as z:
        raw = z.read("training/inputs/examples.jsonl")
        gold = {x["id"]: x["gold"] for x in lines(z.read("evaluation/inputs.jsonl"))}
        s1_eval = json.loads(z.read("evaluation/generation/MANIFEST.json"))["config"]
        s1_train = json.loads(z.read("training/MANIFEST.json"))["config"]
    rows = lines(raw)
    train_ids |= {r["parent_id"] for r in rows}
    spec = data["tasks"]["gsm8k"]["draws"][str(d)]["files"]["p512_k1.jsonl"]
    s1_ok.append(sha(raw) == spec["sha256"] == frozen[f"s1_{d}.jsonl"]["sha256"])
    both = [r for r in rows if r["parent_id"] in main]
    shared[d] = len(both)
    first_ok.append(all(r["solution"] == main[r["parent_id"]]["solution"] for r in both))
checks["A: three GSM8K short files equal the S1 bytes"] = all(s1_ok)
checks["A: first solutions equal the main grid on shared questions"] = all(first_ok)
info["A: questions shared with the main 4,096"] = shared
checks["A: all 18 files report no validation overlap, L inside P, L first in K8, at most 4,096 tokens"] = all(
    f["holdout_overlap"] == 0 and max(f["training_tokens"][k]["max"] for k in ("qwen", "llama3")) <= 4096
    and x["L_equals_P_prefix"] and x["L_equals_first_K8_solutions"]
    for t in data["tasks"].values() for x in t["draws"].values() for f in x["files"].values())
checks["A: eligible questions match the protocol"] = (
    data["tasks"]["gsm8k"]["eligible_excluding_holdout"], data["tasks"]["math"]["eligible_excluding_holdout"]) == (6897, 6123)

# ---- packet B: registered grid
grid = {c["run_id"]: c for c in load(R / "amendment11_addendum9_review_b_v2/CHECKS.json")}
want = {(m, t, d, a, lr) for m in ("qwen_instruct", "llama_instruct")
        for t, g in (("gsm8k", (1e-6, 3e-6, 1e-5)), ("math", (3e-7, 1e-6, 3e-6)))
        for d in DRAWS for a in ("L", "P", "K8", "R") for lr in g}
got = {(c["model"], c["task"], c["draw"], c["cell"], c["lr"]) for c in grid.values() if c["disposition"] == "train"}
checks["B: 144 registered fits equal the protocol"] = want == got and len(grid) == 240
checks["B: only the learning rate differs from the original recipe"] = all(set(c["actual_differences"]) <= {"learning_rate"} for c in grid.values())
checks["B: updates, epochs, seeds and snapshots"] = all(
    (c["dose"]["expected_updates"], c["dose"]["epochs"]) == {"L": (128, 2), "R": (1024, 16)}.get(c["cell"], (1024, 2))
    and (c["seed"], c["config"]["data_seed"]) == (17, 17)
    and c["intermediate_steps"] == ([128, 256, 512] if c["cell"] == "R" else []) for c in grid.values())

# ---- packet B: the two controls
v = A / "verification"
o, det = (load(v / f"CONTROL_{k}.json")["comparison"] for k in ("ORIGINAL", "DETERMINISTIC"))
a0, a1, d0, d1 = (np.array(x) for x in (o["reference_losses"], o["saved_losses"], det["reference_losses"], det["saved_losses"]))
gap = abs(a0 - a1)
checks["B: original control fails from step 2, before any snapshot"] = bool(
    len(a0) == len(a1) == 128 and gap[0] == 0 and gap[1] > .0002 and (gap > .0002 + 1e-12).sum() == 102 and gap.argmax() == 81)
checks["B: deterministic control identical at 128 logged losses"] = bool(len(d0) == 128 and (d0 == d1).all())
rms = lambda x: round(float(np.sqrt((x ** 2).mean())), 5)
info["B: loss differences, root mean square"] = {
    "original pair": rms(a0 - a1), "deterministic minus original no-save": rms(d0 - a0), "deterministic minus original save": rms(d0 - a1)}

# ---- the first 14 endpoints
note = load(R / "amendment11_addendum9_review_b_v3/BEFORE_NOTE.json")["pre_note_endpoints"]
bad, states, scores, disagreements, responses, validation_ids = [], {}, {}, [], 0, set()
for name in sorted(note):
    blob = (A / f"evidence/{name}.zip").read_bytes()
    bind, gone = load(A / f"bindings/{name}.json"), load(A / f"retirements/{name}.json")
    with zipfile.ZipFile(A / f"evidence/{name}.zip") as z:
        mem = {i.filename: z.read(i) for i in z.infolist()}
    man = json.loads(mem["training/MANIFEST.json"])
    src = man.get("source_run", man["run_id"])
    spec, row = grid[src], json.loads(mem["row.json"])
    files = {f["path"]: f["sha256"] for f in json.loads(mem["training/CHECKPOINT_FILES.json"])}
    shards = {f["path"]: f["sha256"] for f in gone["shards"]}
    ok = {
        "members": {k: sha(x) for k, x in mem.items()} == bind["members_sha256"],
        "archive": gone["zip_sha256"] == sha(blob),
        "commit": man["code_commit"] == SCIENCE,
        "deterministic": man["deterministic_torch"] and man["deterministic_env"] == ENV,
        "config": man["config"] == spec["config"],
        "recipe": {k for k, x in man["config"].items() if s1_train.get(k) != x} <= {"learning_rate", "num_train_epochs", "dataset"},
        "data": man["dataset"]["sha256"] == data["tasks"][spec["task"]]["draws"][str(spec["draw"])]["files"][spec["data"]["file"]]["sha256"],
        "shards": all(files[k] == x for k, x in shards.items()) and note[name]["original_shards"] == shards,
        "row": row == load(A / f"rows/{src}/{row['epoch']}/row.json"),
    }
    states[name] = [r["loss"] for r in json.loads(mem["training/checkpoint/trainer_state.json"])["log_history"] if "loss" in r]
    res = {}
    for stage in bind["endpoints"]:
        n, k = (500 if stage == "validation" else 1319), (8 if stage == "sampled" else 1)
        gen, lab = lines(mem[f"{stage}/generation/raw.jsonl"]), lines(mem[f"{stage}/scores/labels.jsonl"])
        cfg = json.loads(mem[f"{stage}/generation/MANIFEST.json"])["config"]
        drift = {q for q, x in cfg.items() if s1_eval.get(q) != x} - {"model", "training_run_id", "checkpoint_manifest_sha256", "chat_template_file"}
        ok[stage + " config"] = drift <= ({"temperature", "n"} if stage == "sampled" else set())
        key = {(x["id"], x["draw"]): x["correct"] for x in lab}
        ok[stage + " coverage"] = len(gen) == len(key) == n * k and {(x["id"], x["draw"]) for x in gen} == set(key)
        count = collections.Counter()
        for (q, _), c in key.items():
            count[q] += int(c)
        ok[stage + " score"] = (row["val_correct"] == sum(count.values())) if stage == "validation" else (
            {q: int(x) for q, x in row[stage].items()} == dict((q, count[q]) for q, _ in key))
        res[stage] = round(100 * sum(count.values()) / (n * k), 2)
        if stage == "validation":
            validation_ids |= {q for q, _ in key}
        else:
            responses += len(gen)
            disagreements += [(name, stage, x["id"], x["draw"]) for x in gen
                              if (number(boxed(x["text"])) == number(gold[x["id"]])) != bool(key[x["id"], x["draw"]])]
    scores[name] = res
    bad += [(name, k) for k, x in ok.items() if not x]
checks["C1: 14 endpoints, every archive, configuration, hash and score"] = not bad and len(scores) == 14
info["C1: failures"] = bad
info["C1: rescored test responses"] = responses
info["C1: labels that differ from the simpler rescoring"] = len(disagreements)
checks["C1: validation and training questions are disjoint (GSM8K public rows)"] = len(validation_ids) == 500 and not validation_ids & train_ids
curves = collections.defaultdict(set)
for name, x in states.items():
    curves[name.split("_step")[0]].add(tuple(x))
checks["C1: snapshots carry the trajectory of their own fit"] = all(len(x) == 1 for x in curves.values())
prefix = "a11_c1_det_qwen_instruct_gsm8k_20261203_"
checks["C1: the published fit reproduces the control"] = states[prefix + "r_lr1em05_s17_v1"][:128] == d0.tolist()
checks["C1: same file, same first loss"] = all(
    len({states[f"{prefix}{a}_lr{r}_s17_v1"][0] for a in g for r in ("1em05", "3em06")}) == 1 for g in (("l", "r"), ("p",), ("k8",)))
info["C1: accuracy"] = scores
checks = {k: bool(x) for k, x in checks.items()}
Path(sys.argv[2]).write_text(json.dumps({"passed": sum(checks.values()), "total": len(checks), "checks": checks, "info": info},
                                        indent=1, ensure_ascii=False) + "\n")
print(sum(checks.values()), "of", len(checks), "checks passed")
sys.exit(0 if all(checks.values()) else 1)
