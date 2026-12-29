"""Projection written before the runs exist: sixteen epochs at 3e-7 on GSM8K, two students, three draws.

    python project_low_rate.py REPOSITORY REVISION OUTPUT.json        (numpy; clock_exponent.py in the same folder)

Progress = sum of rate^a over the updates.  The published run at 1e-6 on the same draw gives training loss against progress; it is read where
the run at 3e-7 will be after epochs 2 and 16, with a = 0.9 (0.8 and 1.0 as range).  Test accuracy: the published checkpoints of the run at 1e-6
(epochs 2, 4, 8, 16), linear in log progress.  The same recipe is first applied to the runs whose outcome is known.
"""
import io, json, sys, zipfile
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clock_exponent as ce

REPO, REV, OUT = sys.argv[1:4]
run = ce.logs(REPO, REV); NAME = dict(llama_instruct="Llama", qwen_instruct="Qwen"); acc = {}
git = lambda *a: ce.subprocess.run(["git", "-C", REPO, *a], check=True, capture_output=True).stdout
for n in git("ls-tree", "-r", "--name-only", REV, ce.C1).decode().split():
    if n.endswith(".zip") and "a11_c1_det_" in n:
        with zipfile.ZipFile(io.BytesIO(git("show", f"{REV}:{n}"))) as z:
            r = json.loads(z.read("row.json")) if "row.json" in z.namelist() else None
            if r and r["arm"] in "LR": acc[r["task"], NAME[r["model"]], r["draw"], r["arm"], r["lr"], r["epoch"]] = 100*float(np.mean(list(r["greedy"].values())))


def project(k, new, a):
    lr, loss = run[k]; x, u = ce.curve((lr, loss), a, 32); slow = lr*new/k[3]; c = np.cumsum(slow**a); y = np.array([(c[i*32]+c[i*32+31])/2 for i in range(32)])
    e = np.exp(np.interp(y, x, np.log(np.maximum(u, 1e-5)))).reshape(16, 2).mean(1); own = np.cumsum(lr**a); p = [2, 4, 8, 16]
    out = dict(share_left=round(float(e[15]/e[1]), 3))
    if all((*k[:3], "R", k[3], q) in acc for q in p): out["test_accuracy"] = round(float(np.interp(np.log(c[-1]), np.log([own[64*q-1] for q in p]), [acc[(*k[:3], "R", k[3], q)] for q in p])), 2)
    return out


res = dict(known=[], frozen=[])
for k, new in [(("math", s, d, 1e-6), 3e-7) for s in ("Llama", "Qwen") for d in (20261203, 20261204, 20261205)]+[((t, "Qwen3.5-4B", 17, 1.635e-5), 4.905e-6) for t in ("math", "gsm8k")]:
    if k in run and (*k[:3], new) in run:
        t = run[(*k[:3], new)][1].reshape(16, 64).mean(1); res["known"].append(dict(run="/".join(map(str, k[:3])), rate=new, share_left=round(float(t[15]/t[1]), 3), test_accuracy=round(acc[(*k[:3], "R", new, 16)], 2) if (*k[:3], "R", new, 16) in acc else None, projected={str(a): project(k, new, a) for a in (.8, .9, 1.0)}))
for s in ("Llama", "Qwen"):
    for d in (20261203, 20261204, 20261205):
        k = ("gsm8k", s, d, 1e-6); assert (*k[:3], 3e-7) not in run; best = acc[("gsm8k", s, d, "L", 3e-6, 2)]
        res["frozen"].append(dict(run="/".join(map(str, k[:3])), rate=3e-7, projected={str(a): project(k, 3e-7, a) for a in (.8, .9, 1.0)}, base_run_at_3e6=round(best, 2)))
Path(OUT).write_text(json.dumps(res, indent=1)+"\n")
for part in res: [print(part, json.dumps(x)) for x in res[part]]
