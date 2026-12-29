"""How often does the credit rule of revision 2 refuse a recovery when 3.39 USD are left at the start?

python -B probe_credit_rule.py CHECKOUT OUT.json        (environment as for ../20261229b/probe_a17_v2.py, run from the checkout)
"""
import sys, json, random, tempfile, runpy
from contextlib import ExitStack
from pathlib import Path
out = sys.argv[2]; root = sys.argv[1]
here = Path(__file__).resolve().parent.parent/"20261229b/probe_a17_v2.py"; src = here.read_text(); cut = src.index("def pair(seed)")
g = {"__name__": "probe", "__file__": str(here)}; sys.argv = ["probe", root, "unused.json", "0", "0"]
exec(compile(src[:cut], "probe", "exec"), g)
right = set(range(1180)); log = {}
for cash, breaks in ((3.39, 1), (3.39, 2)):
    seen = []
    for s in range(950, 966):
        with ExitStack() as stack:
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); g["setup"](stack, folder); db, quote = g["world"](folder)
            x, _, _ = g["one_run"](db, quote, g["R"], random.Random(s), right, None, breaks, False, cash); seen.append(dict(breaks=x["breaks"], refused=x["refused"], at_step=x.get("at_step")))
        print(cash, breaks, s, seen[-1], flush=True)
    log[f"{cash} USD, up to {breaks}"] = seen
Path(out).write_text(json.dumps(log, indent=1))
