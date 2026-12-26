"""Recount t3_untuned from its public per-question rows.  python -B review_a11_t3_untuned.py CHECKOUT OUTPUT.json"""
from collections import Counter
from decimal import Decimal as D
import json
from pathlib import Path
import sys

R = Path(sys.argv[1])/"reports/p012_20261111"
cell = R/"amendment11_addendum11_t3_results_v1/t3_untuned"
rows = [json.loads(x) for x in (cell/"OBSERVATIONS.jsonl").read_bytes().splitlines()]
res = json.loads((cell/"RESULT.json").read_bytes())
cards = json.loads((R/"amendment11_addendum11_review_v1/EVALUATION.json").read_bytes())["questions"]
jobs = json.loads((R/"amendment11_addendum11_t3_data_v1/REQUESTS.json").read_bytes())
n = lambda k, g=rows: sum(bool(r[k]) for r in g)
tokens = sum(r["completion_tokens"] for r in rows)
bill = (D(sum(c["prefill"] for c in cards))*D("0.15")+D(tokens)*D("0.50"))/1_000_000
s = res["summary"]
checks = dict(
    roster=[(r["uid"], r["seed"], r["prefill"], r["prefix_sha256"]) for r in rows] == [(c["uid"], c["seed"], c["prefill"], c["prefix_sha256"]) for c in cards],
    request=json.loads((cell/"REQUEST.json").read_bytes()) == jobs["t3_untuned"],
    counts=(s["correct"], s["boxed"], s["finished"], s["body_correct"], s["output_tokens"]) == (n("correct"), n("boxed"), n("finished"), n("body_correct"), tokens),
    cost=D(res["uncached_upper_usd"]) == bill,
    flags=all(r["finished"] == (r["sdk_stop"] and r["terminal"]) and (r["sdk_stop"] or r["completion_tokens"] == 16384) for r in rows))
groups = {}
for name, g in (("stopped_by_itself", [r for r in rows if r["sdk_stop"]]), ("cut_at_16384", [r for r in rows if not r["sdk_stop"]])):
    groups[name] = dict(answers=len(g), ended_with_200006=n("terminal", g), boxed=n("boxed", g), correct=n("correct", g), accuracy=round(100*n("correct", g)/len(g), 1))
out = dict(passed=all(checks.values()), checks=checks, accuracy=100*n("correct")/len(rows), usd=str(bill), groups=groups)
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
