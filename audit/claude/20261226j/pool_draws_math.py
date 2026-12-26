"""C1 on MATH, one student: differences averaged over finished draws.   python -B pool_draws_math.py CHECKOUT OUTPUT.json MODEL DRAW [DRAW ...]

Each arm uses its own validated rate in each draw, added rates included (ties go to the lower rate).  For each test question the
paired differences are averaged over draws, then 10,000 resamples of the 5,000 questions.  R* is the best R checkpoint on
validation over all rates and passes (ties: fewer passes, then the lower rate).  Interim until all three draws are in.
"""
import importlib.util, json, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np

spec = importlib.util.spec_from_file_location("first", Path(__file__).resolve().parents[1]/"20261226f/first_draw_math.py")
first = sys.modules["first"] = importlib.util.module_from_spec(spec); spec.loader.exec_module(first)
MODEL, DRAWS, C1, E = sys.argv[3], [int(d) for d in sys.argv[4:]], first.C1, first.FINAL

if __name__ == "__main__":
    note = first.load(C1/f"note1/rows/base_{MODEL}_math.json")["m2_rows"][0]
    import zipfile
    with zipfile.ZipFile(C1/f"note1/evidence/base_{MODEL}_math.zip") as z:
        base = {x["id"]: int(x["correct"]) for x in map(json.loads, z.read("m2/test/answers.jsonl").splitlines())}
    ids, picked, vec = sorted(base), {}, {}
    for d in DRAWS:
        files = sorted((C1/"rows").glob(f"a11_c1_det_{MODEL}_math_{d}_*/*/row.json"))
        with Pool(2) as p: got = p.map(first.describe, files, chunksize=1)
        t = {k: v for k, v, _ in got}; right = {k: r for k, _, r in got}
        choose = {a: min((k for k in t if k[0] == a and k[2] == E[a]), key=lambda k: (-t[k]["val"], k[1])) for a in E}
        choose["R*"] = min((k for k in t if k[0] == "R"), key=lambda k: (-t[k]["val"], k[2], k[1]))
        picked[d] = {a: dict(rate=k[1], passes=k[2], val=t[k]["val"], test=float(t[k]["test"])) for a, k in choose.items()}
        for k in t: vec[d, k] = np.array([right[k][i] for i in ids], float)
        for a, k in choose.items(): vec[d, a] = vec[d, k]
    b = np.array([base[i] for i in ids], float)
    mean = lambda f: first.boot(sum(f(d) for d in DRAWS)/len(DRAWS))
    each = lambda f: [round(float(100*f(d).mean()), 2) for d in DRAWS]
    line = lambda f: dict(pooled=mean(f), each=each(f))
    pairs = (("P", "R"), ("L", "R"), ("P", "L"), ("K8", "R"), ("K8", "L"), ("P", "K8"), ("L", "R*"), ("P", "R*"))
    out = dict(model=MODEL, draws=DRAWS, chosen=picked, own_rate={f"{x}-{y}": line(lambda d: vec[d, x]-vec[d, y]) for x, y in pairs},
               over_untuned={a: line(lambda d: vec[d, a]-b) for a in (*E, "R*")},
               same_rate={f"{x}-{y} at {lr:g}": line(lambda d: vec[d, (x, lr, E[x])]-vec[d, (y, lr, E[y])]) for lr in first.GRID for x, y in (("P", "R"), ("L", "R"), ("K8", "R"))})
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(out, indent=None))
