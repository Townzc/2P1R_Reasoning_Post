r"""How much does an update count?  Training progress = sum of rate^a over the updates; a = 1 is the summed-rate clock, a = 0 counts updates.

    python clock_exponent.py REPOSITORY REVISION OUTPUT_FOLDER        (needs numpy; training logs only, no accuracy)

Runs with sixteen epochs on the same 512 problems, two neighbouring rates at a time.  a (grid 0 to 1.6, step 0.01) puts the lower rate's training
loss on the higher rate's curve: blocks of 32 updates, log loss, root mean square error, blocks with loss above 0.02 whose progress both runs reach.
Writes tab_exponent.tex and exponent.csv.  --test first recovers known exponents from made-up runs.
"""
import csv, io, json, subprocess, sys, zipfile
from pathlib import Path
import numpy as np

B = "reports/p012_20261111/"; C1, T4, T8 = B+"amendment11_addendum9_results_v1/evidence", B+"amendment11_addendum11_results_v1/", B+"amendment11_addendum15_results_v1/"
GRID = np.round(np.arange(0, 1.601, .01), 2)
sci = lambda v: (lambda e: rf"\lr{{{v/10**e:.1f}}}{{{-e}}}".replace(".0}", "}"))(int(np.floor(np.log10(v)+1e-9)))


def curve(run, a, block):
    lr, loss = run; c = np.cumsum(lr**a); n = len(loss)//block
    return np.array([(c[i*block]+c[(i+1)*block-1])/2 for i in range(n)]), loss.reshape(n, block).mean(1)


def fit(hi, lo, block=32, floor=.02):
    e = {}
    for a in GRID:
        x, u = curve(hi, a, block); y, v = curve(lo, a, block); use = (v > floor) & (y >= x[0]) & (y <= x[-1])
        if use.sum() >= 4: e[a] = float(np.sqrt(np.mean((np.interp(y[use], x, np.log(np.maximum(u, 1e-5)))-np.log(v[use]))**2)))
    a = min(e, key=e.get); return float(a), e[a], e.get(1.0, float("nan"))


def test():
    g = np.random.Generator(np.random.PCG64(7)); s = (1+np.cos(np.pi*np.arange(1024)/1024))/2
    for a in (.3, .6, .9, 1.0):
        make = lambda peak: (lambda lr: (lr, .5*np.exp(-np.cumsum(lr**a)/(300*1e-6**a))*np.exp(g.normal(0, .25, 1024))))(peak*s+1e-12)
        print("true", a, "found", [fit(make(1e-6), make(3e-7))[0] for _ in range(5)])


def logs(repo, rev):
    git = lambda *a: subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True).stdout; show = lambda p: git("show", f"{rev}:{p}"); out = {}
    pair = lambda rows: (np.array([x["learning_rate"] for x in rows if "loss" in x]), np.array([x["loss"] for x in rows if "loss" in x])); text = lambda b: [json.loads(x) for x in b.decode().splitlines()]
    for n in git("ls-tree", "-r", "--name-only", rev, C1).decode().split():
        if n.endswith(".zip") and "a11_c1_det_" in n:
            with zipfile.ZipFile(io.BytesIO(show(n))) as z:
                r = json.loads(z.read("row.json")) if "row.json" in z.namelist() else None
                if r and r["arm"] == "R" and r["epoch"] == 16: out[r["task"], dict(llama_instruct="Llama", qwen_instruct="Qwen")[r["model"]], r["draw"], r["lr"]] = pair(json.loads(z.read("training/checkpoint/trainer_state.json"))["log_history"])
    for t in ("math", "gsm8k"):
        with zipfile.ZipFile(io.BytesIO(show(B+f"tinker_lora_qwen3_5_4b_{t}_r_s17_v1/evidence.zip"))) as z: out[t, "Qwen3.5-4B", 17, 4.905e-4] = pair(text(z.read("training/train_loss.jsonl")))
        for rate, f in ((1.635e-4, T4+f"a11_11_t4_4b_{t}_r_lr1635em7_s17"), (4.905e-5, T4+f"a11_11_t4_4b_{t}_r_lr4905em8_s17"), (1.635e-5, T8+f"a11_15_t8_4b_{t}_r_low_s17"), (4.905e-6, T8+f"a11_16_t8_4b_{t}_r_lr4905em9_s17")):
            out[t, "Qwen3.5-4B", 17, rate] = pair(text(show(f+"/TRAIN.jsonl")))
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--test": test(); sys.exit()
    run, folder = logs(*sys.argv[1:3]), Path(sys.argv[3]); share = {k: float(v[1][-64:].mean()/v[1][64:128].mean()) for k, v in run.items()}; res = {}
    for k in run:
        lower = [q for q in run if q[:3] == k[:3] and q[3] < k[3]]
        if lower: q = max(lower, key=lambda q: q[3]); res.setdefault((k[0], k[1], k[3], q[3]), []).append((k[2], *fit(run[k], run[q]), fit(run[k], run[q], 64)[0], fit(run[k], run[q], 32, .05)[0], share[k], share[q]))
    with open(folder/"exponent.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow("task student higher_rate lower_rate repeat exponent error error_at_1 exponent_blocks_of_64 exponent_loss_above_0.05 share_left_higher share_left_lower".split())
        for k, v in sorted(res.items()): [w.writerow((*k, *(round(z, 4) if isinstance(z, float) else z for z in x))) for x in v]
    rows = []
    for t in ("math", "gsm8k"):
        rows.append(("\\addlinespace[3pt]\n" if rows else "")+rf"\multicolumn{{6}}{{@{{}}l}}{{\textit{{{t.upper()}}}}} \\")
        for s in ("Llama", "Qwen", "Qwen3.5-4B"):
            for i, k in enumerate(sorted((k for k in res if k[:2] == (t, s)), key=lambda k: k[3])):
                v = res[k]; a = [x[1] for x in v]; m = lambda j: float(np.mean([x[j] for x in v])); pct = lambda z: f"{100*z:.0f}" if z >= .0095 else "$<$1"
                rows.append(" & ".join([s if i == 0 else "", rf"{sci(k[3])} and {sci(k[2])}", pct(m(7)), " / ".join(f"{x:.2f}" for x in a), f"{m(2):.2f}", f"{m(3):.2f}"])+r" \\")
    (folder/"tab_exponent.tex").write_text("\\begin{tabular}{@{}llrlrr@{}}\n\\toprule\n & & Loss left at & Exponent & \\multicolumn{2}{c}{Error in log loss} \\\\ \\cmidrule(l){5-6}\nStudent & Rates compared & lower rate (\\%) & in each repeat & at best & at $a=1$ \\\\\n\\midrule\n"+"\n".join(rows)+"\n\\bottomrule\n\\end{tabular}\n")
    print((folder/"tab_exponent.tex").read_text()); print((folder/"exponent.csv").read_text())
