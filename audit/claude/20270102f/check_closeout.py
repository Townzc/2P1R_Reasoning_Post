"""Counts the C1 closeout again from the published archives and receipts.

    python -B check_closeout.py CHECKOUT OUTPUT.json
Runs, checkpoints, answers and retired bytes; one first loss per student and data file; hashes of every archive; the protected weights and
generation streams against the record of the January move; GPU seconds of the third Qwen MATH draw, which is all that ran since then.
"""
import hashlib, json, re, sys, zipfile
from pathlib import Path

R = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1"; load = lambda p: json.loads(Path(p).read_bytes()); sha = lambda b: hashlib.sha256(b).hexdigest(); bad = []
c, first = load(R/"CLOSEOUT.json"), load(R/"note1/FIRST_LOSSES.json"); answers, blocks, runs, loss, seconds, retired = 0, {}, {}, {}, 0., 0
for f in sorted((R/"evidence").glob("*.zip")):
    raw = f.read_bytes(); b = load(R/"bindings"/(f.stem+".json"))
    if sha(raw) != b["zip_sha256"]: bad.append(f"{f.stem}: hash")
    with zipfile.ZipFile(f) as z:
        answers += sum(z.read(n).count(b"\n") for n in z.namelist() if n.endswith("scores/labels.jsonl")); q = json.loads(z.read("REQUEST.json"))
        if not q["epoch"]: blocks["untuned"] = blocks.get("untuned", 0)+1; continue
        blocks[q["task"]+" "+q["model"]] = blocks.get(q["task"]+" "+q["model"], 0)+1; run = re.sub(r"(_step\d+)?(_retry)?$", "", f.stem); m = json.loads(z.read("training/MANIFEST.json")); l = json.loads(z.read("training/checkpoint/trainer_state.json"))["log_history"][0]["loss"]
        if runs.setdefault(run, (m["dataset"]["sha256"], l)) != (m["dataset"]["sha256"], l): bad.append(run+": snapshots differ")
        loss.setdefault((q["model"], m["dataset"]["sha256"]), set()).add(l)
        if (q["task"], q["model"], q["draw"]) == ("math", "qwen_instruct", 20261205):
            seconds += json.loads(z.read("TIMING.json"))["wall_seconds"]+(json.loads(z.read("training/TIMING.json"))["wall_seconds"] if "_step" not in f.stem else 0)
            with zipfile.ZipFile(R/"note1/evidence"/f.name) as y: seconds += sum(json.loads(y.read("timing.json")).values())
    receipt = load(R/"retirements"/(f.stem+".json")); retired += receipt["retired_bytes"]
    if receipt["zip_sha256"] != b["zip_sha256"] or receipt["retired_bytes"] != sum(x["bytes"] for x in receipt["shards"]): bad.append(f"{f.stem}: receipt")
if any(len(v) != 1 for v in loss.values()): bad.append("first losses differ on the same data")
mine = {(g["model"], g["data_sha256"]): float(g["first_loss"]) for g in first["groups"]}
if mine != {k: next(iter(v)) for k, v in loss.items()} or first["fits"] != len(runs) or first["comparisons"] != len(runs)-len(loss): bad.append("first-loss record")
p, kept = c["replay"], load(R/"verification/RELOCATION_20270102/RETAINED.json")["matched"]
got = dict(endpoints=sum(blocks.values()), trained_snapshots=sum(v for k, v in blocks.items() if k != "untuned"), training_runs=len(runs), responses=answers, retired_bytes=retired, baselines=blocks["untuned"]); same = {k: p[k] == v for k, v in got.items()}
same["protected files unchanged since the move"] = c["host"]["protected"] == kept
out = dict(counted=got, by_block=blocks, first_losses=dict(groups=len(loss), fits=len(runs)), same_as_closeout=same, gpu_hours_of_the_third_Qwen_MATH_draw=round(seconds/3600, 3), problems=bad, passed=all(same.values()) and not bad)
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
