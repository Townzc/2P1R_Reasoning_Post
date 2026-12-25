"""Independent check of the Tinker runs T1 (L and R), T5 and the finished T4 cells.

    python -B review_a11_t1_t5.py --out REVIEW_T1_T5.json      (from an unpacked tree of the published commit; numpy)
"""
import argparse
from decimal import Decimal as D
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

R = Path("reports/p012_20261111/amendment11_addendum11_results_v1")
PRICE = {"Qwen/Qwen3.5-4B": ("0.10", "0.50", "0.737"), "Qwen/Qwen3.5-9B": ("0.30", "0.807", "1.463")}
SIZE = {"L": (512, 2), "P": (4096, 2), "R": (512, 16)}


def cell(name):
    d = R/name
    q, r = (json.loads((d/f).read_bytes()) for f in ("REQUEST.json", "RESULT.json"))
    out = dict(request=q, result=r)
    for f, h in r["files_sha256"].items():
        assert sha256((d/f).read_bytes()).hexdigest() == h, (name, f)
    if (d/"TRAIN.jsonl").is_file():
        steps = [json.loads(x) for x in (d/"TRAIN.jsonl").read_bytes().splitlines()]
        n, e = SIZE[q["cell"]]
        assert len(steps) == n*e//8 and q["seed"] in (17, 29) and q["rank"] == 32
        for i, s in enumerate(steps):
            assert s["step"] == i+1 and len(s["row_indices"]) == 8
            assert math.isclose(s["learning_rate"], q["learning_rate"]*.5*(1+math.cos(math.pi*i/len(steps))), rel_tol=1e-6, abs_tol=1e-15)
        order = [k for s in steps for k in s["row_indices"]]
        assert all(sorted(order[k*n:(k+1)*n]) == list(range(n)) for k in range(e)), name
        out["order"] = order
    for f in ("greedy", "holdout500"):
        if (d/(f+".jsonl")).is_file():
            rows = [json.loads(x) for x in (d/(f+".jsonl")).read_bytes().splitlines()]
            ev = r["evaluations"][f]
            assert (len(rows), sum(x["correct"] for x in rows), sum(x["boxed"] for x in rows), sum(x["normal"] for x in rows)) == (
                ev["questions"], ev["correct"], ev["boxed"], ev["normal"])
            assert not any(x["correct"] and not x["boxed"] for x in rows)
            out[f] = {k: np.array([x[k] for x in rows], float) for k in ("correct", "normal", "output_tokens")}
    p, s, t = map(D, PRICE[q["model"]])
    u = r["usage"]
    cost = (p*u["prefill"]+s*u["sample"]+t*u["train"])/1_000_000
    assert abs(cost-D(r["accounting"]["upper_usd"])) < D("1e-9"), (name, cost)
    out["cost"] = cost
    return out


def contrast(C, a, b):
    each = [C[x]["greedy"]["correct"]-C[y]["greedy"]["correct"] for x, y in zip(a, b)]
    m = np.mean(each, 0)
    rng = np.random.default_rng(20261217)
    n = len(m)
    boot = np.concatenate([m[rng.integers(0, n, (500, n))].mean(1) for _ in range(20)])*100
    lo, hi = np.percentile(boot, [2.5, 97.5])
    est, parts = 100*m.mean(), [100*x.mean() for x in each]
    same = len({np.sign(x) for x in parts}) == 1
    kind = "clear" if abs(est) >= 3 and lo*hi > 0 and same else "equivalent" if -3 < lo and hi < 3 else "undecided"
    return dict(points=round(float(est), 2), ci95=[round(float(lo), 2), round(float(hi), 2)], by_seed=[round(float(x), 2) for x in parts], class_=kind)


def main(out):
    C = {d.name: cell(d.name) for d in sorted(R.glob("a11_*"))}
    t1 = lambda k, a: [f"a11_9_t1_{k}_{a}_s{s}" for s in (17, 29)]
    t5 = lambda m, a: [f"a11_11_t5_{m}_gsm8k_{a}_s29"]
    t4 = lambda a: [f"a11_11_t4_4b_math_{a}_lr1635em7_s17"]
    for a in "lr":
        for x, y in zip(t1("long", a), t1("concise", a)):
            assert C[x]["order"] == C[y]["order"], "Long and concise runs use different question orders"
    acc = {n: dict(accuracy=round(100*c["greedy"]["correct"].mean(), 2), finished=round(100*c["greedy"]["normal"].mean(), 2),
                   accuracy_if_finished=round(100*(c["greedy"]["correct"]*c["greedy"]["normal"]).sum()/c["greedy"]["normal"].sum(), 2),
                   mean_tokens=round(c["greedy"]["output_tokens"].mean())) for n, c in C.items() if "greedy" in c}
    k = {"T1 long L-R": contrast(C, t1("long", "l"), t1("long", "r")),
         "T1 concise L-R": contrast(C, t1("concise", "l"), t1("concise", "r")),
         "T1 long-concise at L": contrast(C, t1("long", "l"), t1("concise", "l")),
         "T1 long-concise at R": contrast(C, t1("long", "r"), t1("concise", "r"))}
    for m in ("4b", "9b"):
        k[f"T5 {m} L-R"] = contrast(C, t5(m, "l"), t5(m, "r"))
        k[f"T5 {m} P-L"] = contrast(C, t5(m, "p"), t5(m, "l"))
        k[f"T5 {m} P-R"] = contrast(C, t5(m, "p"), t5(m, "r"))
    k["T4 MATH 1.635e-4 L-R"] = contrast(C, t4("l"), t4("r"))
    k["T4 MATH 1.635e-4 P-L"] = contrast(C, t4("p"), t4("l"))
    less = k["T1 concise L-R"]["points"]-k["T1 long L-R"]["points"]
    pred = {"T1-a": k["T1 long L-R"]["class_"] == "clear", "T1-b": less >= 5, "T1-e": k["T1 concise L-R"]["class_"] == "clear",
            "T5-a": min(k["T5 4b L-R"]["points"], k["T5 9b L-R"]["points"]) >= 3}
    doc = dict(cells=len(C), cost_usd=str(sum(c["cost"] for c in C.values())), accuracy=acc, contrasts=k,
               repeat_cost_reduction_points=round(less, 2), predictions=pred)
    out.write_text(json.dumps(doc, indent=1)+"\n")
    print(json.dumps(dict(cells=len(C), cost=doc["cost_usd"], less=less, pred=pred, k=k), indent=1))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, required=True)
    main(a.parse_args().out)
