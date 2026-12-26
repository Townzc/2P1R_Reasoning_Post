"""Fine-tuned minus untuned on the GSM8K test set, untuned with the prompt chosen on validation.  Descriptive.

    python -B net_gain_gsm8k.py CHECKOUT OUTPUT.json   (needs REVIEW_C1_QWEN_GSM8K.json and REVIEW_C1_LLAMA_GSM8K.json beside it)
Three draws averaged within each question, then 10,000 paired question resamples, seed 20261217.
"""
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

C1, HERE = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1", Path(__file__).resolve().parent
out = {}
for m, tag in (("qwen_instruct", "QWEN"), ("llama_instruct", "LLAMA")):
    note = json.loads((C1/f"note1/rows/base_{m}_gsm8k.json").read_bytes())["m2_rows"][0]
    with zipfile.ZipFile(C1/f"note1/evidence/base_{m}_gsm8k.zip") as z:
        names = [n for n in z.namelist() if n == "m2/test/answers.jsonl"]
        if len(names) != 1:
            print(m, z.namelist()); sys.exit()
        base = {x["id"]: float(bool(x["correct"])) for x in map(json.loads, z.read(names[0]).splitlines())}
    assert len(base) == 1319 and sum(base.values()) == note["test_correct"]
    ids = sorted(base)
    chosen = json.loads((HERE/f"REVIEW_C1_{tag}_GSM8K.json").read_bytes())["chosen"]
    rows = {}
    for f in (C1/"rows").glob(f"a11_c1_det_{m}_gsm8k_*/*/row.json"):
        r = json.loads(f.read_bytes())
        rows[r["draw"], r["arm"], r["lr"], r["epoch"]] = r["greedy"]
    b = np.array([base[i] for i in ids])
    out[m] = dict(untuned_test=round(100*b.mean(), 2), prompt=note["selected"])
    for a in ("L", "P", "K8", "R", "R*"):
        x = np.mean([[rows[d, "R" if a == "R*" else a, *chosen[f"{a} {d}"][:2]][i] for i in ids] for d in (20261203, 20261204, 20261205)], 0)-b
        rng = np.random.Generator(np.random.PCG64(20261217))
        q = np.concatenate([x[rng.integers(0, len(x), size=(min(128, 10000-i), len(x)))].mean(1) for i in range(0, 10000, 128)])*100
        out[m][a] = [round(float(v), 2) for v in (100*x.mean(), *np.quantile(q, [.025, .975]))]
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
