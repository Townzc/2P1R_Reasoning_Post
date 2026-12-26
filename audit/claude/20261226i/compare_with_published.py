"""Compare the published T3 and T6 analysis with my own recount.  python -B compare_with_published.py CHECKOUT REVIEW_T3_CELLS.json"""
import json
from pathlib import Path
import sys

a = json.loads((Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum12_results_v1/analysis/ANALYSIS.json").read_bytes())
m = json.loads(Path(sys.argv[2]).read_bytes())
cells, d, wrong = m["cells"], m["differences_in_points"], []
near = lambda x, y, tol=1e-9: abs(x-y) < tol
for k, c in cells.items():
    r = a["results"][k]
    ok = r["correct"] == c["correct"] and r["finished"] == c["finished"] and near(r["mean_output_tokens"], c["mean_tokens"], .51)
    ok &= c["accuracy_if_finished"] is None and r["accuracy_given_finished"] is None or near(100*r["accuracy_given_finished"], c["accuracy_if_finished"], .0051)
    if k in a["descriptive"]:
        ok &= a["descriptive"][k]["first_correct"] == c["first_box_correct"] and a["descriptive"][k]["natural"]["stopped"] == c["natural_stop"]
    if not ok:
        wrong.append(k)
gain = {k: d[f"t3 {k} R-L both"][0] for k in ("concise", "long", "thinking")}
between = min(gain["concise"], gain["thinking"]) <= gain["long"] <= max(gain["concise"], gain["thinking"])
checks = dict(cells=len(cells), cells_that_differ=wrong, gains_equal=all(near(gain[k], a["t3"]["mean_gain_pp"][k]) for k in gain),
              P_minus_R_equal=near(d["t3 concise P-R both"][0], a["t3"]["concise_p_minus_r_pp"]), mean_gain_pp=gain,
              T3_e=dict(mine=between, published=a["t3"]["primary_decisions"]["T3-e"]),
              T3_g=dict(mine=d["t3 concise P-R both"][0] >= 3, published=a["t3"]["primary_decisions"]["T3-g"]),
              published_decisions={**a["t3"]["primary_decisions"], **a["t6"]["decisions"]})
print(json.dumps(checks, indent=1))
