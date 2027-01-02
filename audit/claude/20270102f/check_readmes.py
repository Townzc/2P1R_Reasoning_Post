"""Checks the numbers that the C1 summaries state beyond my block reviews.

    python -B check_readmes.py CHECKOUT QWEN_BLOCK.json NOTE1.json OUTPUT.json
Qwen MATH against the untuned student with its chosen prompt (paired intervals), early checkpoints, hours per block, and every row of the
tables in the block, combined and Note 1 summaries.
"""
import json, re, sys, zipfile
from pathlib import Path
import numpy as np

R = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1"; load = lambda p: json.loads(Path(p).read_bytes()); B, N = load(sys.argv[2]), load(sys.argv[3]); A = (20261203, 20261204, 20261205); bad = []
num = lambda s: float(s.replace("−", "-").replace("+", "").replace("%", "").replace("*", "").replace(",", "")); cells = lambda s: [x.strip() for x in s.strip().strip("|").split("|")]
table = lambda text: {re.sub(r"[\\*]", "", c[0])+("*" if "\\*" in c[0] else ""): c[1:] for c in (cells(x) for x in text.splitlines() if x.startswith("|") and not x.startswith("|---"))}; part = lambda t, h: t.split("## "+h)[1].split("\n## ")[0]
ci = lambda s: [num(x) for x in re.findall(r"[−+]?\d+\.\d+", s)]; near = lambda a, b, what: [bad.append(f"{what}: {x} against {y:.3f}") for x, y in zip(a, b) if abs(x-y) > .00501] if len(a) == len(b) else bad.append(what+": number of values")


def boot(x):
    g = np.random.Generator(np.random.PCG64(20261217)); q = np.concatenate([x[g.integers(0, len(x), size=(min(128, 10000-i), len(x)))].mean(1) for i in range(0, 10000, 128)])*100
    return [float(100*x.mean()), *map(float, np.quantile(q, [.025, .975]))]


with zipfile.ZipFile(R/"note1/evidence/base_qwen_instruct_math.zip") as z: base = {x["id"]: int(x["correct"]) for x in (json.loads(l) for l in z.read("m2/test/answers.jsonl").splitlines())}
ids = sorted(base); tag = lambda v: f"{v:.0e}".replace("e-", "em"); row = lambda d, a, lr, e: load(R/f"rows/a11_c1_det_qwen_instruct_math_{d}_{a.lower()}_lr{tag(lr)}_s17_v1/{e}/row.json")["greedy"]
vec = {a: sum(np.array([g[i]-base[i] for i in ids], float) for d in A for g in [row(d, a, *B["chosen"][f"{a} {d}"][:2])])/3 for a in ("L", "P", "K8", "R")}; gain = {a: boot(v) for a, v in vec.items()}
t = (R/"analysis/math_qwen_instruct/README.md").read_text(); acc = table(part(t, "Validation choices")); early = {"R@2": [100*np.mean(list(row(d, "R", *B["chosen"][f"R@2 {d}"][:2]).values())) for d in A]}
for a in ("L", "P", "K8", "R", "R*", "R@2"):
    v = acc[a]; mine = B["accuracy"].get(a) or early[a]; near([num(x.split(",")[2]) for x in v[:3]]+[num(v[3])], [*mine, float(np.mean(mine))], "accuracy "+a)
    for d, x in zip(A, v): lr, e = B["chosen"][f"{a} {d}"][:2]; (float(x.split(",")[0]), int(x.split(",")[1])) == (lr, e) or bad.append(f"choice {a} {d}")
for k, v in table(part(t, "Paired differences")).items():
    if k != "Contrast": c = B["own_rate"][k.replace(" − ", "_minus_")]; near(ci(v[0]), c["pooled"], k); v[1] == c["kind"] or bad.append(k+": class")
for a, v in table(part(t, "Descriptive comparisons")).items():
    if a in gain:
        near(ci(v[0]), gain[a], a+" against untuned")
        for x, lr in zip(v[1:], ("3e-07", "1e-06", "3e-06")):
            if a != "R": near(ci(x), B["same_rate"][f"{a}-R at {lr}"]["pooled"], f"{a} - R at {lr}")
hours = dict(C1=0., note1=0.)
for f in (R/"evidence").glob("*qwen_instruct_math*.zip"):
    with zipfile.ZipFile(f) as z: hours["C1"] += json.loads(z.read("TIMING.json"))["wall_seconds"]+(json.loads(z.read("training/TIMING.json"))["wall_seconds"] if "training/TIMING.json" in z.namelist() and "_step" not in f.stem else 0)
for f in (R/"note1/evidence").glob("*qwen_instruct_math*.zip"):
    with zipfile.ZipFile(f) as z: hours["note1"] += sum(json.loads(z.read("timing.json")).values())
hours = {k: v/3600 for k, v in hours.items()}; stated = [num(x) for x in re.findall(r"(\d+\.\d+) (?:C1|Note 1) GPU hours", t)]
t = (R/"note1/README.md").read_text(); names = {"GSM8K · Llama Instruct": "gsm8k llama_instruct", "GSM8K · Qwen Instruct": "gsm8k qwen_instruct", "MATH · Llama Instruct": "math llama_instruct", "MATH · Qwen Instruct": "math qwen_instruct"}
for k, n in names.items():
    near([num(x) for x in table(part(t, "M1"))[k]], [N["token_accuracy_at_3e6"][n][q] for q in ("L_train", "R_pass_8_train", "L_held", "R_pass_16_held")], "tokens "+k); v, u = table(part(t, "M2"))[k], N["untuned"][n]
    near([num(v[0]), num(v[1]), num(v[2]), num(re.search(r"\((.*)%\)", v[4])[1]), num(v[5])], [u["validation"]["omi2"], u["validation"]["li_release_math"], u["validation"]["custom"], u["test"], u["L minus untuned"]], "prompts "+k); v[3] == u["selected"] or bad.append("prompt "+k)
for k, m in (("Llama Instruct", "llama_instruct"), ("Qwen Instruct", "qwen_instruct")):
    v = table(part(t, "M3"))[k]; s = N["sampled_MATH_at_3e6"]; near([num(x) for x in v[:4]], [s["mean"][m][a] for a in ("L", "P", "K8", "R")], "sampled "+k); near(ci(v[4]), s["differences"][m]["L-R"], "sampled L-R "+k); near(ci(v[5]), s["differences"][m]["P-L"], "sampled P-L "+k)
t = table(part((R/"analysis/combined/README.md").read_text(), "Accuracy after")); L = load(Path(__file__).resolve().parent.parent/"20261226l/REVIEW_C1_LLAMA_MATH.json")
for k, x in (("MATH · Llama Instruct", L), ("MATH · Qwen Instruct", B)): near([num(v) for v in t[k][:4]], [x["mean_accuracy"][a] for a in ("L", "P", "K8", "R")], k); near(ci(t[k][4]), x["own_rate"]["P_minus_R"]["pooled"], k+" P-R"); near(ci(t[k][5]), x["own_rate"]["L_minus_R"]["pooled"], k+" L-R")
h = load(R/"analysis/combined/HOURS.json"); out = dict(minus_untuned=gain, early_checkpoint=early, hours_Qwen_MATH=hours, hours_stated=stated, hours_file=h, problems=bad); Path(sys.argv[4]).write_text(json.dumps(out, indent=1, default=float)+"\n"); print(json.dumps(out, indent=1, default=float)[:5000])
