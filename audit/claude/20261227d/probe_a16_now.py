"""The merged version on the real state of 27 December, 02:33: all four stage 1 runs public, both added rates due.

  python -B probe_a16_now.py WORLD RELEASE OUTPUT.json      (WORLD built by probe_a16.py from the checkout with the four results, OLD_AUDIT = the current audit tip; then from WORLD/work)

Checks the public records, the training rule and the ledger of the real runs, and starts both added runs side by side in the stand-in service.
"""
import json, sqlite3, sys, time
from decimal import Decimal as D
from pathlib import Path
from probe_a16 import DB, GIT, GM, GP, GR, LONG, MF, MM, MP, MR, OUT, accept, fill, finish, launch, late, ledger, money

world, release, output = Path(sys.argv[1]).resolve(), *sys.argv[2:]; log = {}
say = lambda x: x.get("error") or ("ok" if x["exit"] == 0 else f"exit {x['exit']}")
def note(k, v): log[k] = v; Path(output).write_text(json.dumps(log, indent=1)+"\n"); print(k, json.dumps(v)[:400], flush=True)
sys.path[:0] = [str(world/"work")]; fill(world); db = sqlite3.connect(world/"work"/DB); quote = db.execute("SELECT price_record FROM jobs WHERE id=?", (GP,)).fetchone()[0]
for n in (MR, MP):
    a, (h,) = json.loads((OUT/n/"RESULT.json").read_text())["accounting"], json.loads((OUT/n/"RECOVERY.json").read_text())["attempts"]; m = h["ledger"]; stamp = h["committed"]
    for key, paid in ((m["discard"], m["discarded_usd"]), (m["job"], a["upper_usd"])): db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)", (key, stamp, a["forecast_usd"], a["reserved_usd"], a["prior_paid_usd"], a["prior_reserved_usd"], quote, stamp, paid))
db.commit(); note("ledger", money(world)); accept(world, release); GIT("fetch", "-q", "origin", cwd=world/"work")
note("public", {n: say(launch(world, "public", release, n)) for n in (GR, MR, GP, MP)}); note("MATH at 1.635e-6", say(launch(world, "run", release, MF))); note("seed 29", say(launch(world, "run", release, late("math", "r")))); note("long run", say(launch(world, "run", release, LONG)))
jobs = {}
for n in (GM, MM):
    jobs[n] = launch(world, "run", release, n, wait=False)
    while n not in ledger(world) and jobs[n].poll() is None: time.sleep(.3)
note("ledger with both running", money(world)); note("both added runs", {n: say(finish(x)) for n, x in jobs.items()}); note("ledger after them", dict(money(world), rows=ledger(world)))
