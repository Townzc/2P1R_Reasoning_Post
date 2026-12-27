"""How low must the rate be before 16 passes stop memorizing?   python -B loss_by_rate_4b.py CHECKOUT OUTPUT.json

Qwen3.5-4B, R = 512 problems x 16 passes.  Training loss of every pass, from the published logs.  Two neighbouring rates are laid on
one curve with progress = sum(rate^a); the fitted a grows as the rate falls.  The projection to lower rates starts from the lowest rate
that has run and uses a from 0.5 to 0.7.  Accuracy enters only the table of finished runs, never the projection.
"""
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; T4, T8 = ROOT/"amendment11_addendum11_results_v1", ROOT/"amendment11_addendum15_results_v1"
rows = lambda f: [json.loads(x) for x in f.read_text().splitlines()]
RATES = {1.635e-4: "lr1635em7", 4.905e-5: "lr4905em8", 1.635e-5: None}
folder = lambda task, lr: T8/f"a11_15_t8_4b_{task}_r_low_s17" if RATES[lr] is None else T4/f"a11_11_t4_4b_{task}_r_{RATES[lr]}_s17"


def passes(f):
    t = rows(f/"TRAIN.jsonl"); return np.array([x["learning_rate"] for x in t]), np.array([sum(x["loss"]*x["target_tokens"] for x in t[i:i+64])/sum(x["target_tokens"] for x in t[i:i+64]) for i in range(0, 1024, 64)])


def middle(lr, a): c = np.cumsum(lr**a); return np.array([(c[i]+c[i+63])/2 for i in range(0, 1024, 64)])


out = {}
for task in ("gsm8k", "math"):
    runs = {lr: passes(folder(task, lr)) for lr in RATES if (folder(task, lr)/"TRAIN.jsonl").is_file()}; got = sorted(runs, reverse=True); o = out[task] = dict(finished={}, exponent={}, projected_last_pass_loss={})
    for lr in got:
        z = json.loads((folder(task, lr)/"RESULT.json").read_text())["evaluations"]; loss = runs[lr][1]
        o["finished"][f"{lr:g}"] = dict(loss_by_pass=[round(float(x), 3) for x in loss], first_pass_under_0_1=int(np.argmax(loss < .1))+1 if (loss < .1).any() else None, test=round(100*z["greedy"]["accuracy"], 2), validation=z["holdout500"]["correct"])
    for hi, lo in zip(got, got[1:]):
        best = []
        for a in np.arange(.05, 1.21, .01):
            x, y = middle(runs[hi][0], a), middle(runs[lo][0], a); use = (runs[lo][1] > .02) & (y >= x[0]) & (y <= x[-1])
            if use.sum() >= 4: best.append((float(np.sqrt(np.mean((np.interp(y[use], x, np.log(runs[hi][1]))-np.log(runs[lo][1][use]))**2))), round(float(a), 2)))
        o["exponent"][f"{hi:g} to {lo:g}"] = dict(a=min(best)[1], rms_log_error=round(min(best)[0], 3))
    lr, loss = runs[got[-1]]
    for peak in (1.635e-5, 4.905e-6, 1.635e-6):
        if peak >= got[-1]: continue
        new = peak*(1+np.cos(np.pi*np.arange(1024)/1024))/2
        o["projected_last_pass_loss"][f"{peak:g}"] = {f"a={a}": round(float(np.exp(np.interp(middle(new, a)[-1], middle(lr, a), np.log(loss)))), 3) for a in (.5, .6, .7)}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
