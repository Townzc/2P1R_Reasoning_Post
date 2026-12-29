"""Addendum 17, revision 2: random breaks against a stand-in service.

    python -B probe_a17_v2.py CHECKOUT OUTPUT.json {FIRST LAST | corners}        (pairs FIRST..LAST-1; pinned T4 environment + perfetto 0.60.0, no network)

Real: the packet's admission, journal, run loop, SDK client, trace check, release, settlement and analysis; the registered widths, order, rates, prices.
Stand-ins: the paid service (weights are a hash chain over batch, rate and Adam state; the loss depends on the chain), tokens of the registered lengths,
scorer, clock, price page, and the older ledger rows with the open hold of the interrupted MATH run.
Every attempt but the last breaks at a random call, before or after the service acted, with an error or as a killed process.  Checked from the
stand-in's own records: the final weights equal those of a run that never broke; every batch sent and every lost answer is charged exactly once;
never more than three optimizer states; the MATH run is settled once; the published files replay; the analysis equals a separate computation.
"""
import datetime as dt, hashlib, json, os, random, sqlite3, sys, tempfile, threading
from collections import Counter
from contextlib import ExitStack
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as O
from unittest.mock import patch

ROOT = Path(sys.argv[1]).resolve(); os.chdir(ROOT); sys.path.insert(0, str(ROOT))
import numpy as np, tinker                                                                                         # noqa: E402,E401
from operations.p012 import a11_addendum17_v2 as cli, a11_addendum17_v2_analysis as an, a11_addendum17_v2_ledger as book  # noqa: E402
from operations.p012 import a11_addendum17_v2_plan as p, a11_addendum17_v2_runtime as rt, a11_addendum17_v2_transport as sdk  # noqa: E402

R, L = p.ORDER; REV, PROOF = "c"*40, dict(revision="a"*40, audit_file="stand-in", sha256="a"*64)
sha = lambda *x: hashlib.sha256(json.dumps(x).encode()).hexdigest(); Done = lambda f: O(result=lambda timeout=None: f())


class Kill(BaseException): pass
class RequestFailedError(Exception): category = "server"


class Cloud:
    """The provider: sessions with their spans, checkpoints, and what was really asked of it."""
    def __init__(self, name, rng, right, double_start=False):
        self.name, self.rng, self.right, self.double = name, rng, right, double_start; self.now = dt.datetime(2026, 12, 29, 9, tzinfo=p.ledger.PST); self.sessions, self.states, self.last = {}, {}, {}
        self.lock = threading.Lock(); self.calls = 0; self.stop_at = None; self.journal = None; self.dead = False; self.aim = None; self.sent, self.asked, self.broken, self.most, self.markers = [], [], [], 0, 0
    def step(self, act, what):                                                     # one call; breaks before or after the service acts
        with self.lock:
            self.calls += 1; hit = self.stop_at is not None and self.calls == self.stop_at; how = self.rng.choice(("before", "after", "killed before", "killed after")) if hit else ""
            if self.aim and what == self.aim[0]:
                self.aim[1] -= 1
                if not self.aim[1]: hit, how, self.aim = True, self.aim[2], None
            if hit: self.broken.append(f"{how}: {what}")
        if hit and "before" in how: self.fail(how)
        out = act()
        if hit: self.fail(how)
        return out
    def fail(self, how):
        if how.startswith("killed"): self.journal.valid = False; self.dead = True; raise Kill()
        raise self.rng.choice((ConnectionError("network down"), TimeoutError("timed out"), RequestFailedError("Session expired: private words")))
    def span(self, sid, label, **k):
        with self.lock: self.now += dt.timedelta(milliseconds=20); self.sessions[sid]["spans"].append((label, dict(request_id=f"{sid}-{len(self.sessions[sid]['spans'])}", **k))); s = self.sessions[sid]["spans"]
        if label == "FwdBwdRequest" and self.rng.random() < .004: s.append((label+" [IN-FLIGHT]", dict(s[-1][1]))); self.markers += 1
        if label.startswith("sample") and self.rng.random() < .01: s.append((label, dict(s[-1][1])))      # a second span of the same sampling request
    # RestClient
    def get_session(self, sid): return Done(lambda: O(training_run_ids=list(self.sessions[sid]["models"])))
    def get_training_run(self, model): return Done(lambda: O(training_run_id=model, corrupted=False, base_model=p.a.M4, is_lora=True, lora_rank=32, last_request_time=self.last[model]))
    def get_weights_info_by_tinker_path(self, uri):
        from tinker.types.optimizer import AdamOptimizerConfig
        s = self.states[uri]; return Done(lambda: self.step(lambda: O(base_model=p.a.M4, is_lora=True, lora_rank=32, train_attn=True, train_mlp=True, train_unembed=True, optimizer_config=AdamOptimizerConfig() if s["adam"] else None), "read a checkpoint"))
    def list_checkpoints(self, model): return Done(lambda: O(checkpoints=[O(tinker_path=u, checkpoint_type="training" if "/weights/" in u else "sampler", size_bytes=9, public=False) for u in self.states if u.startswith(f"tinker://{model}/")]))
    def delete_checkpoint_from_tinker_path(self, uri): assert "/weights/step_" in uri; return Done(lambda: self.step(lambda: self.states.pop(uri), "delete an old state"))
    def trace(self, _, sid):
        from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace
        t = Trace(); clock = 0
        for label, args in self.sessions[sid]["spans"]:
            for kind in (1, 2):
                clock += 5; k = t.packet.add(); k.timestamp = clock; e = k.track_event; e.type = kind; e.track_uuid = 7
                if kind == 1:
                    e.name = label
                    for a, v in args.items(): z = e.debug_annotations.add(); z.name = a; setattr(z, "string_value" if isinstance(v, str) else "uint_value", v)
        return t.SerializeToString()
    def service(self, display_name):
        assert display_name.startswith(self.name+"_a"); sid = f"s{len(self.sessions)}-{self.rng.random():.6f}".replace(".", ""); self.sessions[sid] = dict(models=[], spans=[]); return Session(self, sid)


class Session:
    def __init__(self, cloud, sid): self.c, self.sid, self.holder = cloud, sid, O(get_session_id=lambda: sid)
    def start(self, chain, adam, n, first):
        self.model = f"{self.sid}:train:{len(self.c.sessions[self.sid]['models'])}"; self.c.sessions[self.sid]["models"].append(self.model); self.chain, self.adam, self.n, self.pending = chain, adam, n, None
        for k in first: self.log(k)
        return self
    def log(self, label, **k): self.c.last[self.model] = self.c.now; self.c.span(self.sid, label, model_id=self.model, base_model=p.a.M4, **k)
    def create_lora_training_client(self, base_model, rank, seed, train_mlp, train_attn, train_unembed):
        assert (base_model, rank, seed, train_mlp, train_attn, train_unembed) == (p.a.M4, 32, 17, True, True, True); return Done(lambda: self.c.step(lambda: self.start("seed 17", "", 0, ["CreateModelRequest"]), "create"))
    def create_training_client_from_state_with_optimizer(self, uri):
        s = self.c.states[uri]; assert "/weights/" in uri; return Done(lambda: self.c.step(lambda: self.start(s["chain"], s["adam"], s["n"], ["CreateModelRequest"]*self.c.double+["LoadWeightsRequest"]), "load"))
    def get_info(self): return O(model_dump=lambda mode: dict(model_id=self.model, is_lora=True, lora_rank=32, model_data=dict(model_name=p.a.M4), optimizer_config=dict(type="adamw")))
    def forward_backward(self, batch, loss_fn):
        assert loss_fn == "cross_entropy" and len(batch) == 8 and self.pending is None; ids = [d.model_input.to_ints()[0] for d in batch]; w = sum(sum(d.loss_fn_inputs["weights"].data) for d in batch); assert abs(w-1) < 1e-4
        width = sum(d.model_input.length for d in batch); self.c.sent.append((self.n+1, width))
        def act(): self.log("FwdBwdRequest", token_count=width); return None
        self.c.step(act, "forward"); self.pending = ids; v = .2+int(sha(self.chain, self.adam, ids)[:6], 16)/16**6/10
        out = O(loss_fn_outputs=[dict(logprobs=tinker.TensorData(data=[-v]*d.model_input.length, dtype="float32", shape=[d.model_input.length])) for d in batch]); return Done(lambda: out)
    def optim_step(self, k):
        assert (k.beta1, k.beta2, k.eps, k.weight_decay, k.grad_clip_norm) == (.9, .999, 1e-8, 0, 1.0) and self.pending
        def act(): self.log("OptimStepRequest"); self.adam = sha(self.adam, self.pending); self.chain = sha(self.chain, self.pending, repr(k.learning_rate), self.adam); self.n += 1; self.pending = None
        self.c.step(act, "optimizer"); return Done(lambda: None)
    def save(self, part, name, ttl):
        def act():
            uri = f"tinker://{self.model}/{part}/{name}"; assert uri not in self.c.states and ttl == (60 if name == "final" else 7)*86400
            self.c.states[uri] = dict(chain=self.chain, adam=self.adam if part == "weights" else "", n=self.n); self.log("SaveWeightsRequest" if part == "weights" else "SaveWeightsForSamplerRequest")
            self.c.most = max(self.c.most, sum("/weights/" in u for u in self.c.states)); return O(path=uri)
        return Done(lambda: self.c.step(act, "save "+part))
    def save_state(self, name, ttl_seconds): return self.save("weights", name, ttl_seconds)
    def save_weights_for_sampler(self, name, ttl_seconds): return self.save("sampler_weights", name, ttl_seconds)
    def create_sampling_client(self, model_path): s = self.c.states[model_path]; assert "/sampler_weights/final" in model_path; self.c.served = s["chain"]; return Done(lambda: self.c.step(lambda: self, "open sampler"))
    def sample(self, prompt, num_samples, sampling_params):
        k, i = sampling_params, prompt.index; assert (num_samples, k.max_tokens, k.temperature, k.top_p, k.top_k, k.seed, list(k.stop)) == (1, 4096, 0, 1, -1, 17+i, [p.STOP])
        with self.c.lock: self.c.asked.append(i)
        self.c.step(lambda: self.c.span(self.sid, "sample 4b", prompt_length=prompt.length, max_tokens=4096), "sample")
        return Done(lambda: O(sequences=[O(tokens=[int(i in self.c.right)]+[5]*(90+i % 170)+[p.STOP], stop_reason="stop")]))
    def close(self, status): return Done(lambda: None)


class Data:
    def __init__(self, layout):
        w = json.loads((p.PACKET/"WIDTHS.json").read_text())["training"]
        self.datums = [tinker.Datum(model_input=tinker.ModelInput.from_ints([i]*n), loss_fn_inputs=dict(weights=tinker.TensorData(data=[0.]*(n-t)+[1.]*t, dtype="float32", shape=[n]))) for i, (n, _, t) in enumerate(w)]
        self.prompts = [O(length=n, index=i) for i, n in enumerate(layout.prompts)]
    def score(self, i, ids): return dict(correct=ids[0] == 1, answer="x", needs_judge=False)


def straight(layout):
    chain, adam = "seed 17", ""
    for i, (ids, _, _) in enumerate(layout.batches): adam = sha(adam, ids); chain = sha(chain, ids, repr(layout.lr(i+1)), adam)
    return chain


def world(folder):
    """A ledger with the real opening total and the open hold of the interrupted MATH run."""
    db = sqlite3.connect(":memory:", check_same_thread=False); db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, opened TEXT, forecast TEXT, held TEXT, prior_paid TEXT, prior_reserved TEXT, price_record TEXT, closed TEXT, paid TEXT)")
    db.execute("INSERT INTO jobs VALUES ('earlier','','0','0','0','0','{}','x',?)", (str(p.g.OPENING-20),)); db.execute("INSERT INTO jobs VALUES (?,'','0','4.9939893660','0','0','{}',NULL,NULL)", (p.MATH,)); db.commit()
    page = folder/"tinker-prices-20261229.html"; page.write_text("stand-in"); quote = dict(rates={p.a.M4: p.PRICES}, day="20261229", url=p.ledger.URL, sha256=hashlib.sha256(b"stand-in").hexdigest()); book.schema(db, ":memory:"); return db, quote


def one_run(db, quote, n, rng, right, prior, breaks, double=False, balance=5.37, aims=()):
    layout = p.layout(n); data = Data(layout); cloud = Cloud(n, rng, right, double); gate = p.gate(layout.req, REV, PROOF); before = D(sum(D(x) for (x,) in db.execute("SELECT paid FROM jobs WHERE id LIKE 'a11_17%' AND paid IS NOT NULL"))) if prior else p.INTERRUPTED
    out = dict(run=n[-22:-14], breaks=[], refused=None)
    for attempt in range(6):
        used = p.a.cost(dict(train=sum(w for _, w in cloud.sent), prefill=0, sample=0), p.PRICES)             # what the portal shows by now
        cash = D(str(balance))-(before-p.INTERRUPTED)-used; tries = len(book.Journal(db, layout, gate).state.tries) if out.get("admitted") else 0; reading = dict(source="portal", run_id=n, release=REV, attempt=tries, as_of=cloud.now.isoformat(), balance_usd=str(cash))
        size = (layout.total-len({s for s, _ in cloud.sent}))*2+layout.total//8+p.N; cloud.stop_at = cloud.calls+(rng.randint(1, 40) if rng.random() < .15 else rng.randint(1, max(2, size))) if attempt < breaks else None
        cloud.aim = list(aims[attempt]) if attempt < len(aims) else None
        with patch.object(tinker, "ServiceClient", cloud.service), patch.object(tinker, "RestClient", lambda: cloud), patch.object(p.t8.windows, "export", cloud.trace), patch.object(p.ledger, "now", lambda: cloud.now):
            try:
                cli.admit(db, layout.req, gate, object(), prior, reading, "recover" if out.get("admitted") else "run", cloud.now, quote); out["admitted"] = True
                j = cloud.journal = book.Journal(db, layout, gate); cli.trace_replay(db, layout); j.enable(reading, cloud.now); rt.execute(j, sdk.Transport(layout, data)); break
            except (Kill, ConnectionError, TimeoutError, RequestFailedError, p.Stop) as e:      # after a kill the other threads of the wave can still trip over the closed journal
                if isinstance(e, p.Stop) and not cloud.dead: out["refused"] = f"attempt {attempt}: {e}"; break
                cloud.dead = False; cloud.now += dt.timedelta(seconds=1300)
    out["breaks"] = cloud.broken; out["markers"] = cloud.markers; j = book.Journal(db, layout, gate); s = j.state
    if out["refused"]: out["at_step"], out["held"] = s.step, str(j.cover); return out, None, cloud
    assert s.complete and cloud.served == straight(layout), "different weights"
    replies = {}                                                                                           # my own bill: every batch sent, every question asked, 4,096 tokens for each answer that never arrived
    for (raw,) in db.execute("SELECT data FROM local.log WHERE name=? ORDER BY i", (n,)):
        e = json.loads(raw)["event"]
        if e["kind"] == "answer": replies[e["index"]] = len(e["tokens"])
    asked = Counter(cloud.asked); lost = sum(asked.values())-len(replies); bill = (sum(w for _, w in cloud.sent)*D("0.737")+sum(layout.prompts[i]*c for i, c in asked.items())*D("0.10")+(sum(replies.values())+4096*lost)*D("0.50"))/10**6
    assert sorted(replies) == list(range(p.N)) and bill == s.cost(), (bill, s.cost()); assert cloud.most <= 3 and sum("/weights/" in u for u in cloud.states) == 2
    with patch.object(p.ledger, "now", lambda: cloud.now): files, result = cli.finish(db, layout, gate, data, write=True)
    again = cli.finish(db, layout, gate, data); assert again == (files, result) and result["evaluations"]["greedy"]["correct"] == len(right)
    out.update(cost=str(bill), waste=str(bill-p.a.cost(dict(train=layout.req["forecast_tokens"]["train"], prefill=sum(layout.prompts), sample=sum(replies.values())), p.PRICES)), recoveries=len(s.tries)-1, repeated=sum(x["count"] for x in s.overlap(True))); return out, result, cloud


def second_opinion(root, z):
    """The published numbers of the new pair and of the pooled estimate, computed from the row files alone."""
    rows = lambda f: np.array([json.loads(x)["correct"] for x in f.read_text().splitlines()], int); ref = lambda arm, seed: rows(p.g.reference("gsm8k", arm, seed)/"greedy.jsonl")
    new = rows(root/L/"greedy.jsonl")-rows(root/R/"greedy.jsonl"); a, b = ref("L", 17)-ref("R", 17), ref("L", 29)-ref("R", 29); n = len(new); g = np.random.Generator(np.random.PCG64(20261217)); idx = g.integers(0, n, (10000, n)); bad = 0
    for key, v, scale in (("first", a+b, 2), ("second", new, 1), ("combined", a+b+2*new, 4)):
        lo, hi = np.quantile(v[idx].sum(1)*100/(scale*n), [.025, .975]); q = z["panels"][key]; d = 100*v.sum()/(scale*n); bad += sum(abs(x-y) > 1e-9 for x, y in ((d, q["delta_pp"]), (lo, q["lower95_pp"]), (hi, q["upper95_pp"])))
        if key != "first": word = "equivalent" if lo > -3 and hi < 3 else "clear" if abs(d) >= 3-1e-12 and lo*hi > 0 and np.sign((a+b).sum())*np.sign(new.sum()) > 0 else "indeterminate"; bad += word != q["classification"]
    t = [json.loads(x) for x in (root/R/"TRAIN.jsonl").read_text().splitlines()]; e = lambda k: sum(x["loss"]*x["target_tokens"] for x in t[64*k-64:64*k])/sum(x["target_tokens"] for x in t[64*k-64:64*k]); bad += abs(e(16)/e(2)-z["loss"]["ratio"]) > 1e-9
    d = 100*new.sum()/n; return bad+(z["decisions"] != {"D-a": e(16) >= e(2)/2, "D-b": abs(d) < 3, "F-e": z["panels"]["second"]["classification"] == "equivalent"}), z["panels"]["second"]["classification"]


def setup(stack, folder):
    stack.enter_context(patch.object(p.ledger, "t0", lambda: (D(20), D(0)))); stack.enter_context(patch.object(p.ledger, "ROOT", folder)); stack.enter_context(patch.object(p, "HERE", folder/"private")); stack.enter_context(patch.object(p, "OUT", folder/"out"))
    stack.enter_context(patch.object(p.t6.account, "totals", lambda db: (D(20)+sum(D(x) for (x,) in db.execute("SELECT paid FROM jobs WHERE paid IS NOT NULL")), D(sum(D(x) for (x,) in db.execute("SELECT held FROM jobs WHERE paid IS NULL"))))))
    stack.enter_context(patch.object(p.t8.funds, "verify_binding", lambda *a: None)); stack.enter_context(patch.object(p.t8.funds, "prove_row", lambda *a, **k: None))


def pair(seed):
    rng = random.Random(seed); log = dict(seed=seed)
    with ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); k = rng.randint(1150, 1240); d = rng.choice((0, 5, 20, 39, 40, 60, -5, -20, -40)); questions = list(range(p.N))
        pick = lambda m: set(rng.sample(questions, m)); right = pick(k); other = set(right)
        for _ in range(rng.randint(5, 40)): other.discard(rng.choice(sorted(other))); other.add(rng.choice([q for q in questions if q not in other]))
        while len(other) < min(k+d, p.N): other.add(rng.choice([q for q in questions if q not in other]))
        while len(other) > k+d: other.discard(rng.choice(sorted(other)))
        log["R"], first, _ = one_run(db, quote, R, rng, right, None, rng.randint(0, 4))
        if first is None: return log
        log["L"], last, _ = one_run(db, quote, L, rng, other, first, rng.randint(0, 4))
        if last is None: return log
        z = an.compare(p.OUT, {R: first, L: last}); an.document(z); log["analysis_differences"], log["label"] = (lambda x: (int(x[0]), x[1]))(second_opinion(p.OUT, z)); paid, held = p.t6.account.totals(db)
        assert held == 0 and paid == p.START+D(log["R"]["cost"])+D(log["L"]["cost"]); assert db.execute("SELECT paid FROM jobs WHERE id=?", (p.MATH,)).fetchone()[0] == "2.186505068"; log["ledger"] = str(paid)
    return log


def corners():
    """Things that must be refused, and three situations that random breaks hardly reach."""
    log = {}; right = set(range(1180))
    def case(name, act, n=R, **change):
        with ExitStack() as stack:
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); layout = p.layout(n); gate = p.gate(layout.req, REV, PROOF); now = dt.datetime(2026, 12, 29, 9, tzinfo=p.ledger.PST)
            k = dict(balance="5.37", age=60, attempt=0, now=now, source="portal", release=REV, paid=None); k.update(change); old = db.execute("SELECT id,held,paid FROM jobs ORDER BY id").fetchall()
            if k["paid"]: db.execute("UPDATE jobs SET held=? WHERE id=?", (k["paid"], p.MATH)); db.commit(); old = db.execute("SELECT id,held,paid FROM jobs ORDER BY id").fetchall()
            reading = dict(source=k["source"], run_id=n, release=k["release"], attempt=k["attempt"], as_of=(k["now"]-dt.timedelta(seconds=k["age"])).isoformat(), balance_usd=k["balance"])
            try: cli.admit(db, layout.req, gate, object(), None, reading, act, k["now"], quote); log[name] = "started"
            except p.Stop as e: log[name] = f"refused: {e}"
            if log[name] != "started": log[name] += "" if db.execute("SELECT id,held,paid FROM jobs ORDER BY id").fetchall() == old else "  LEDGER CHANGED"
    case("R, real balance 5.37", "run"); case("L before R", "run", L); case("recover before any run", "recover"); case("balance read 16 minutes ago", "run", age=960); case("balance from the future", "run", age=-60); case("balance not from the portal", "run", source="estimate")
    case("reading for another release", "run", release="d"*40); case("balance 2.034217708", "run", balance="2.034217708"); case("balance 2.0343", "run", balance="2.0343"); case("after the window", "run", now=dt.datetime(2027, 1, 4, tzinfo=p.ledger.PST)); case("another open hold on the MATH row", "run", paid="4.9")
    seen = {}
    for what, nth in (("create", 1), ("save weights", 1), ("save weights", 3), ("save weights", 16), ("read a checkpoint", 1), ("delete an old state", 1), ("save sampler_weights", 1), ("open sampler", 1), ("load", 1)):
        for how in ("before", "after", "killed before", "killed after"):
            with ExitStack() as stack:
                folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); aims = [["forward", 90, "after"]]*(what == "load")+[[what, nth, how]]
                x, _, _ = one_run(db, quote, R, random.Random(7), right, None, 0, aims=aims); assert x["breaks"][-1] == f"{how}: {what}"; seen[f"{what} no. {nth}, {how}"] = x["refused"] or f"finished, {x['waste']} USD wasted"
    log["breaks at saving, reading, deleting and loading"] = seen
    for name, double, cash, breaks, seeds in (("two breaks while training, resumed trace starts with create + load", True, 5.37, 2, range(900, 906)), ("balance 4.45 at the start, four breaks", False, 4.45, 4, range(910, 920)), ("balance 3.85 at the start, two breaks", False, 3.85, 2, range(920, 930)),
                                                ("balance 3.20 at the start, two breaks", False, 3.2, 2, range(930, 940)), ("balance 2.40 at the start, two breaks", False, 2.4, 2, range(940, 946))):
        seen = []
        for s in seeds:
            with ExitStack() as stack: folder = Path(stack.enter_context(tempfile.TemporaryDirectory())); setup(stack, folder); db, quote = world(folder); x, _, _ = one_run(db, quote, R, random.Random(s), right, None, breaks, double, cash); seen.append(dict(breaks=x["breaks"], refused=x["refused"], at_step=x.get("at_step"), cost=x.get("cost")))
        log[name] = seen
    return log


if __name__ == "__main__":
    if sys.argv[3] == "corners": x = corners(); Path(sys.argv[2]).write_text(json.dumps(x, indent=1)+"\n"); print(json.dumps(x, indent=1)); sys.exit()
    done = []
    for s in range(int(sys.argv[3]), int(sys.argv[4])):
        try: x = pair(s)
        except AssertionError as e: x = dict(seed=s, FAILED=str(e)[:300])
        done.append(x); print(json.dumps(x), flush=True); Path(sys.argv[2]).write_text(json.dumps(done, indent=1)+"\n")
