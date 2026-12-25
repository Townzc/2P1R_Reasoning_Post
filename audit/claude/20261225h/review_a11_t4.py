"""Check the twelve T4 fits (Qwen3.5-4B, two lower rates) and score T4-a, T4-b and T4-c.

    python -B review_a11_t4.py --out REVIEW_T4.json     (tree of 335dcf265 or later; numpy)
The per-file checks are those of ../20261225g/review_a11_t1_t5.py.
"""
import argparse
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("base", HERE.parent/"20261225g/review_a11_t1_t5.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
RATES = ("lr1635em7", "lr4905em8")


def main(out):
    doc, cost = {}, 0
    pick = {}
    for t in ("math", "gsm8k"):
        C = {f"{a}@{r}": base.cell(f"a11_11_t4_4b_{t}_{a}_{r}_s17") for a in "lpr" for r in RATES}
        old = {a: base.cell(f"a11_11_t4_4b_{t}_{a}_prior_s17") for a in "lpr"}
        cost += sum(float(c["cost"]) for c in (*C.values(), *old.values()))
        doc[t] = {}
        for r in RATES:
            f = lambda x, y: base.contrast(C, [f"{x}@{r}"], [f"{y}@{r}"])
            doc[t][r] = dict(accuracy={a.upper(): round(100*C[f"{a}@{r}"]["greedy"]["correct"].mean(), 2) for a in "lpr"},
                             L_minus_R=f("l", "r"), P_minus_R=f("p", "r"), P_minus_L=f("p", "l"))
        val = {a: {r: int(C[f"{a}@{r}"]["holdout500"]["correct"].sum()) for r in RATES} | dict(
            prior=int(old[a]["holdout500"]["correct"].sum())) for a in "lpr"}
        doc[t]["validation_correct_of_500"] = val
        best = {a: max(RATES, key=lambda r: (val[a][r], r == "lr4905em8")) for a in "lpr"}
        assert all(val[a][best[a]] > val[a]["prior"] for a in "lpr"), "The original rate would be chosen"
        g = lambda x, y: base.contrast(C, [f"{x}@{best[x]}"], [f"{y}@{best[y]}"])
        doc[t]["rate_chosen_on_validation"] = dict(rates=best, accuracy={a.upper(): round(100*C[f"{a}@{best[a]}"]["greedy"]["correct"].mean(), 2)
                                                   for a in "lpr"}, L_minus_R=g("l", "r"), P_minus_R=g("p", "r"), P_minus_L=g("p", "l"))
    ok = lambda t, k, test: all(test(doc[t][r][k]["points"]) for r in RATES)
    doc["predictions"] = {"T4-a": ok("math", "L_minus_R", lambda x: x >= 3), "T4-b": ok("gsm8k", "L_minus_R", lambda x: x >= 3),
                          "T4-c": ok("math", "P_minus_L", lambda x: x <= 3)}
    doc["cost_usd"] = round(cost, 2)
    out.write_text(json.dumps(doc, indent=1)+"\n")
    for t in ("math", "gsm8k"):
        print(t, json.dumps(doc[t]["rate_chosen_on_validation"]))
    print(doc["predictions"], doc["cost_usd"])


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, required=True)
    main(a.parse_args().out)
