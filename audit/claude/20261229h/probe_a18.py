"""Addendum 18: random breaks against a stand-in service.

    python -B probe_a18.py CHECKOUT OUTPUT.json {FIRST LAST | corners}        (pairs FIRST..LAST-1; pinned T4 environment + perfetto 0.60.0, no network)

The stand-in service, the killed processes and the checks of weights and bills are those of ../20261229b/probe_a17_v2.py.  New here: the ledger with
the three settled jobs of Addendum 17, the credit rule for recoveries, a portal that shows the charges of the broken attempt at once, in part or not
at all, and an analysis of three sets of problems written separately.  Checked besides: no run costs more than the balance read before it started.
"""
import sys
from pathlib import Path

source = Path(__file__).resolve().parent.parent/"20261229b/probe_a17_v2.py"; text = source.read_text(); text = text[:text.index("def world(folder)")]
for a, b in (("a11_addendum17_v2 as cli, a11_addendum17_v2_analysis as an, a11_addendum17_v2_ledger as book", "a11_addendum18 as cli, a11_addendum18_analysis as an, a11_addendum18_ledger as book"),
             ("a11_addendum17_v2_plan as p, a11_addendum17_v2_runtime as rt, a11_addendum17_v2_transport as sdk", "a11_addendum18_plan as p, a11_addendum17_v2_runtime as rt, a11_addendum18_transport as sdk")):
    assert text.count(a) == 1; text = text.replace(a, b)
exec(compile(text, str(source), "exec"))
BALANCE = 3.39


def world(folder):
    """The jobs table as it stands after Addendum 17, and the sealed journal digests of its two runs."""
    db = sqlite3.connect(":memory:", check_same_thread=False); db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, opened TEXT, forecast TEXT, held TEXT, prior_paid TEXT, prior_reserved TEXT, price_record TEXT, closed TEXT, paid TEXT)")
    prev = p.opening(); rest = dict(prev["charges_usd"], **{p.old.MATH: "2.186505068"}); rows = {"earlier": str(p.START-20-sum(map(D, rest.values()))), **rest}
    for k, v in rows.items(): db.execute("INSERT INTO jobs VALUES (?,'','0','0','0','0','{}','x',?)", (k, v))
    db.execute("CREATE TABLE a17v2(name TEXT PRIMARY KEY, header TEXT NOT NULL, seq INTEGER NOT NULL, tip TEXT NOT NULL, result TEXT)")
    for k, v in prev["prior_results"].items(): db.execute("INSERT INTO a17v2 VALUES (?,'{}',1,'x',?)", (k, v))
    db.commit(); page = folder/"tinker-prices-20261229.html"; page.write_text("stand-in"); quote = dict(rates={p.a.M4: p.PRICES}, day="20261229", url=p.ledger.URL, sha256=hashlib.sha256(b"stand-in").hexdigest()); book.schema(db, ":memory:"); return db, quote


def setup(stack, folder):
    stack.enter_context(patch.object(p.ledger, "t0", lambda: (D(20), D(0)))); stack.enter_context(patch.object(p.ledger, "ROOT", folder)); stack.enter_context(patch.object(p, "HERE", folder/"private")); stack.enter_context(patch.object(p, "OUT", folder/"out"))
    stack.enter_context(patch.object(p.t6.account, "totals", lambda db: (D(20)+sum(D(x) for (x,) in db.execute("SELECT paid FROM jobs WHERE paid IS NOT NULL")), D(sum(D(x) for (x,) in db.execute("SELECT held FROM jobs WHERE paid IS NULL"))))))


def one_run(db, quote, n, rng, right, prior, breaks, balance=BALANCE, aims=(), double=False):
    layout = p.layout(n); data = Data(layout); cloud = Cloud(n, rng, right, double); gate = p.gate(layout.req, REV, PROOF); before = D(sum(D(x) for (x,) in db.execute("SELECT paid FROM jobs WHERE id LIKE 'a11_18%' AND paid IS NOT NULL")))
    out = dict(run=n[-22:-14], breaks=[], refused=None); replies = lambda: [len(e["tokens"]) for (raw,) in db.execute("SELECT data FROM local.log WHERE name=?", (n,)) for e in [json.loads(raw)["event"]] if e["kind"] == "answer"]
    for attempt in range(6):
        spent = p.a.cost(dict(train=sum(w for _, w in cloud.sent), prefill=sum(layout.prompts[i] for i in cloud.asked), sample=sum(replies())), p.PRICES); shown = rng.choice((D(0), D("0.5"), D(1), D(1))) if attempt else D(1)
        cash = D(str(balance))-before-spent*shown; tries = len(book.Journal(db, layout, gate).state.tries) if out.get("admitted") else 0; reading = dict(source="portal", run_id=n, release=REV, attempt=tries, as_of=cloud.now.isoformat(), balance_usd=str(cash))
        if not attempt: first = cash
        size = (layout.total-len({s for s, _ in cloud.sent}))*2+layout.total//8+p.N; cloud.stop_at = cloud.calls+(rng.randint(1, 40) if rng.random() < .15 else rng.randint(1, max(2, size))) if attempt < breaks else None
        cloud.aim = list(aims[attempt]) if attempt < len(aims) else None
        with patch.object(tinker, "ServiceClient", cloud.service), patch.object(tinker, "RestClient", lambda: cloud), patch.object(p.t8.windows, "export", cloud.trace), patch.object(p.ledger, "now", lambda: cloud.now):
            try:
                cli.admit(db, layout.req, gate, p.opening(), prior, reading, "recover" if out.get("admitted") else "run", cloud.now, quote); out["admitted"] = True
                j = cloud.journal = book.Journal(db, layout, gate); cli.trace_replay(db, layout); j.enable(reading, cloud.now); rt.execute(j, sdk.Transport(layout, data)); break
            except (Kill, ConnectionError, TimeoutError, RequestFailedError, p.Stop) as e:
                if isinstance(e, p.Stop) and not cloud.dead: out["refused"] = f"attempt {attempt}: {e}"; break
                cloud.dead = False; cloud.now += dt.timedelta(seconds=1300)
    out["breaks"] = cloud.broken; j = book.Journal(db, layout, gate); s = j.state
    if out["refused"]: out["at_step"], out["held"], out["cost"] = s.step, str(j.cover), str(s.cost()); return out, None, cloud
    assert s.complete and cloud.served == straight(layout), "different weights"
    got = {}
    for (raw,) in db.execute("SELECT data FROM local.log WHERE name=? ORDER BY i", (n,)):
        e = json.loads(raw)["event"]
        if e["kind"] == "answer": got[e["index"]] = len(e["tokens"])
    asked = Counter(cloud.asked); lost = sum(asked.values())-len(got); bill = (sum(w for _, w in cloud.sent)*D("0.737")+sum(layout.prompts[i]*c for i, c in asked.items())*D("0.10")+(sum(got.values())+4096*lost)*D("0.50"))/10**6
    assert sorted(got) == list(range(p.N)) and bill == s.cost(), (bill, s.cost()); assert cloud.most <= 3 and sum("/weights/" in u for u in cloud.states) == 2; assert bill <= first and p.START+before+bill <= 288, "spent more than allowed"
    with patch.object(p.ledger, "now", lambda: cloud.now): files, result = cli.finish(db, layout, gate, data, write=True)
    again = cli.finish(db, layout, gate, data); assert again == (files, result) and result["evaluations"]["greedy"]["correct"] == len(right)
    out.update(cost=str(bill), waste=str(bill-p.a.cost(dict(train=layout.req["forecast_tokens"]["train"], prefill=sum(layout.prompts), sample=sum(got.values())), p.PRICES)), repeated=sum(x["count"] for x in s.overlap(True))); return out, result, cloud


def second_opinion(root, z):
    """The published numbers for three sets of problems, computed from the row files alone.  Returns the number of differences and the pooled label."""
    base = ROOT/"reports/p012_20261111"; rows = lambda f: np.array([json.loads(x)["correct"] for x in f.read_text().splitlines()], int)
    T4, T8, S2 = (base/f"amendment11_addendum{k}" for k in ("11_results_v1", "15_results_v1", "17_results_v2")); n = 1319
    pairs = [(T4/"a11_11_t4_4b_gsm8k_l_lr1635em7_s17", T8/"a11_16_t8_4b_gsm8k_r_lr4905em9_s17"), (T8/"a11_15_t8_4b_gsm8k_l_selected_s29", T8/"a11_15_t8_4b_gsm8k_r_selected_s29"),
             (S2/"a11_17_t8_4b_gsm8k_l_d20261203_s17", S2/"a11_17_t8_4b_gsm8k_r_d20261203_s17"), (root/L, root/R)]
    a, b, c, d = (rows(l/"greedy.jsonl")-rows(r/"greedy.jsonl") for l, r in pairs); idx = np.random.Generator(np.random.PCG64(20261217)).integers(0, n, (10000, n)); bad = 0; label = {}
    signs = {int(np.sign(v.sum())) for v in (a+b, c, d)}; same = len(signs) == 1 and 0 not in signs
    for key, v, scale in (("first", a+b, 2), ("second", c, 1), ("third", d, 1), ("combined", a+b+2*c+2*d, 6)):
        lo, hi = np.quantile(v[idx].sum(1)*100/(scale*n), [.025, .975]); q = z["panels"][key]; m = 100*v.sum()/(scale*n); bad += sum(abs(x-y) > 1e-9 for x, y in ((m, q["delta_pp"]), (lo, q["lower95_pp"]), (hi, q["upper95_pp"])))
        if key in ("third", "combined"):
            label[key] = "equivalent" if lo > -3 and hi < 3 else "clear" if abs(m) >= 3-1e-12 and lo*hi > 0 and same else "indeterminate"; bad += label[key] != q["classification"]
        if key == "combined": low = lo
    t = [json.loads(x) for x in (root/R/"TRAIN.jsonl").read_text().splitlines()]; e = lambda k: sum(x["loss"]*x["target_tokens"] for x in t[64*k-64:64*k])/sum(x["target_tokens"] for x in t[64*k-64:64*k]); bad += abs(e(16)/e(2)-z["loss"]["ratio"]) > 1e-9
    acc = {k: [100*rows(pairs[i][j]/"greedy.jsonl").mean() for i in range(4)] for j, k in enumerate("LR")}
    bad += sum(abs(z["percentages"][k]["combined"]-((v[0]+v[1])/2+v[2]+v[3])/3) > 1e-9 for k, v in acc.items())
    return int(bad+(z["decisions"] != {"G-a": e(16) >= e(2)/2, "G-b": abs(100*d.sum()/n) < 3, "G-c": label["third"] == "equivalent", "G-d": label["combined"] == "equivalent", "G-e": bool(low > 0)})), label


def pair(seed, balance=BALANCE):
    rng = random.Random(seed); log = dict(seed=seed)
    with ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); k = rng.randint(1150, 1240); d = rng.choice((0, 5, 20, 39, 40, 60, -5, -20, -40)); questions = list(range(p.N))
        right = set(rng.sample(questions, k)); other = set(right)
        for _ in range(rng.randint(5, 40)): other.discard(rng.choice(sorted(other))); other.add(rng.choice([q for q in questions if q not in other]))
        while len(other) < min(k+d, p.N): other.add(rng.choice([q for q in questions if q not in other]))
        while len(other) > k+d: other.discard(rng.choice(sorted(other)))
        log["R"], first, _ = one_run(db, quote, R, rng, right, None, rng.randint(0, 4), balance)
        if first is None: return log
        log["L"], last, _ = one_run(db, quote, L, rng, other, first, rng.randint(0, 4), balance)
        if last is None: return log
        z = an.compare(p.OUT, {R: first, L: last}); an.document(z); log["analysis_differences"], log["label"] = second_opinion(p.OUT, z); log["decisions"] = z["decisions"]; paid, held = p.t6.account.totals(db)
        assert held == 0 and paid == p.START+D(log["R"]["cost"])+D(log["L"]["cost"]); log["ledger"] = str(paid)
    return log


def corners():
    log = {}; right = set(range(1180)); day = lambda *x: dt.datetime(*x, tzinfo=p.ledger.PST)
    def case(name, act="run", n=R, sql=None, **change):
        with ExitStack() as stack:
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); layout = p.layout(n); gate = p.gate(layout.req, REV, PROOF)
            if sql: db.execute(*sql); db.commit()
            k = dict(balance="3.39", age=60, attempt=0, now=day(2026, 12, 29, 9), source="portal", release=REV); k.update(change); quote = dict(quote, day=k["now"].strftime("%Y%m%d")); snap = lambda: (db.execute("SELECT * FROM jobs ORDER BY id").fetchall(), db.execute("SELECT * FROM a18").fetchall()); old = snap()
            reading = dict(source=k["source"], run_id=n, release=k["release"], attempt=k["attempt"], as_of=(k["now"]-dt.timedelta(seconds=k["age"])).isoformat(), balance_usd=k["balance"])
            try: cli.admit(db, layout.req, gate, p.opening(), None, reading, act, k["now"], quote); log[name] = "started"
            except p.Stop as e: log[name] = f"refused: {e}"+("" if snap() == old else "  LEDGER CHANGED")
    case("R, balance 3.39"); case("L before R", n=L); case("recover before any run", "recover"); case("balance read 16 minutes ago", age=960); case("balance from the future", age=-60); case("balance not from the portal", source="estimate"); case("reading for another release", release="d"*40)
    case("balance 2.007897964", balance="2.007897964"); case("balance 2.007897965", balance="2.007897965"); case("R on January 3 at noon", now=day(2027, 1, 3, 12)); case("R one second later", now=day(2027, 1, 3, 12, 0, 1)); case("R on January 4", now=day(2027, 1, 4))
    case("another job still open", sql=("INSERT INTO jobs VALUES ('x','','0','0.1','0','0','{}',NULL,NULL)",)); case("another settled job", sql=("INSERT INTO jobs VALUES ('x','','0','0','0','0','{}','x','0.1')",)); case("second set with another charge", sql=("UPDATE jobs SET paid='0.33' WHERE id=?", (p.old.ORDER[1],)))
    case("second set with another result", sql=("UPDATE a17v2 SET result='0' WHERE name=?", (p.old.ORDER[0],))); case("MATH row missing", sql=("DELETE FROM jobs WHERE id=?", (p.old.MATH,)))
    seen = {}
    for what, nth in (("create", 1), ("save weights", 1), ("save weights", 16), ("read a checkpoint", 1), ("delete an old state", 1), ("save sampler_weights", 1), ("open sampler", 1), ("load", 1)):
        for how in ("before", "after", "killed before", "killed after"):
            with ExitStack() as stack:
                folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); aims = [["forward", 90, "after"]]*(what == "load")+[[what, nth, how]]
                x, _, _ = one_run(db, quote, R, random.Random(7), right, None, 0, aims=aims); assert x["breaks"][-1] == f"{how}: {what}"; seen[f"{what} no. {nth}, {how}"] = x["refused"] or f"finished, {x['waste']} USD wasted"
    log["breaks at saving, reading, deleting and loading"] = seen
    for cash, breaks, seeds in ((3.39, 1, range(950, 966)), (3.39, 2, range(950, 966)), (3.39, 4, range(970, 982)), (2.5, 2, range(990, 1000)), (2.1, 2, range(1000, 1010))):
        seen = []
        for s in seeds:
            with ExitStack() as stack: folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); x, _, _ = one_run(db, quote, R, random.Random(s), right, None, breaks, cash); seen.append(dict(breaks=x["breaks"], refused=x["refused"], at_step=x.get("at_step"), cost=x.get("cost")))
        log[f"balance {cash} at the start, up to {breaks} breaks"] = dict(runs=len(seen), refused=sum(bool(x["refused"]) for x in seen), detail=seen)
    return log


if __name__ == "__main__":
    if sys.argv[3] == "corners": x = corners(); Path(sys.argv[2]).write_text(json.dumps(x, indent=1)+"\n"); print(json.dumps(x, indent=1)); sys.exit()
    done = []
    for s in range(int(sys.argv[3]), int(sys.argv[4])):
        try: x = pair(s)
        except AssertionError as e: x = dict(seed=s, FAILED=str(e)[:300])
        done.append(x); print(json.dumps(x), flush=True); Path(sys.argv[2]).write_text(json.dumps(done, indent=1)+"\n")
