"""The T8 recovery patch, from the three broken runs to the analysis, against a stand-in service that dies where it is told to.

  python -B probe_a15_recovery.py build WORLD CHECKOUT REPOSITORY PATCH AUDIT_TIP VERDICT.json
  python -B probe_a15_recovery.py fill  WORLD                            (this and the next from WORLD/work, pinned T4 environment + perfetto 0.60.0)
  python -B probe_a15_recovery.py all   WORLD PATCH OUTPUT.json [RUN]    (RUN: resume at this run of stages 2 and 3)

WORLD is built as in 20261226k/probe_a15.py: a local origin and a working copy, one process per launch, the packet's own reviews,
fetches, SQLite ledger, trainer, evaluator, scorer, replay and analysis.  The public T6 results, the published GSM8K P run and the
settled amounts are the real ones.  Replaced: the paid service with its session search, checkpoints and Perfetto exports, tokenizer
and renderer, the private rows (same counts and token totals) and the clock (it can be moved forward to pass the 20 quiet minutes).

A stand-in model is a hash chain over its seed and every (batch, learning rate), so a fit that is restored from the wrong place or
repeated with another order, rate or seed ends in another chain.  An evaluation that is going to break answers everything wrong, so a
row that leaks from a broken panel changes the accuracy.
"""
import datetime as dt, fcntl, hashlib, json, math, os, random, shutil, subprocess, sys, threading, time, uuid
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(1, str(HERE.parent.parent/"20261226k"))
import probe_a15 as p                                                                                              # noqa: E402
from probe_a15 import AUDIT, GIT, IM1, OUT, PRIV, Dump, Renderer, Tokenizer, finish, publish                        # noqa: E402

BASE = "dae1966348eded0da90ebbe424825b29b53349a9"; M4 = "Qwen/Qwen3.5-4B"
SETTLED = D("247.252683961")                                                       # everything paid when stage 1 broke, T6 and GSM8K P included
RUNS = PRIV/"a11/addendum11/runs"; DB = PRIV/"a11/addendum11/admissions.sqlite"
sha = lambda b: hashlib.sha256(b).hexdigest()
name = lambda t, k, tail: f"a11_15_t8_4b_{t}_{k}_{tail}"
GR, MR, GP, MP = (name(t, k, "low_s17") for t, k in (("gsm8k", "r"), ("math", "r"), ("gsm8k", "p"), ("math", "p")))


# ---------------------------------------------------------------- what the provider keeps
class Cloud:
    def __init__(self, world):
        self.root = world/"cloud"; self.lock = threading.Lock()
        for k in ("sessions", "spans", "saved"): (self.root/k).mkdir(parents=True, exist_ok=True)
    def session(self, label):
        sid = str(uuid.uuid4()); self.put("sessions", sid, dict(label=label, created=time.time(), models=[])); return sid
    def path(self, kind, key): return self.root/kind/(key.replace(":", "_")+".json")
    def put(self, kind, key, x): self.path(kind, key).write_text(json.dumps(x))
    def get(self, kind, key): return json.loads(self.path(kind, key).read_text())
    def span(self, sid, label, begin, end, **args):
        line = (json.dumps([begin, end, label, dict(args, request_id=str(uuid.uuid4()))])+"\n").encode()
        with self.lock, (self.root/"spans"/sid).open("ab", buffering=0) as f: f.write(line)
    def spans(self, sid): f = self.root/"spans"/sid; return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


class Done:
    def __init__(self, f): self.f = f
    def result(self, timeout=None): return self.f()


def service(world, fault):
    import tinker
    from tinker import types as T
    cloud = Cloud(world); kind, *where = fault.split(":") if fault else [""]
    def die():
        if kind.startswith("hang"): time.sleep(36000)
        os._exit(9)

    class Trainer:
        def __init__(self, sid, run, chain, n=0, lrs=()):
            s = cloud.get("sessions", sid); self.id = f"{sid}:train:{len(s['models'])}"; s["models"].append(self.id); cloud.put("sessions", sid, s)
            self.sid, self.run, self.chain, self.n, self.lrs, self.t, self.pending = sid, run, chain, n, list(lrs), 100, None
        def log(self, label, **kw): self.t += 20; cloud.span(self.sid, label, self.t, self.t+9, model_id=self.id, base_model=M4, **kw)
        def get_info(self):
            return T.GetInfoResponse(type="get_info", model_data=T.ModelData(arch="stand-in", model_name=M4, tokenizer_id=M4), model_id=self.id, is_lora=True, lora_rank=32, model_name=M4)
        def forward_backward(self, batch, loss_fn):
            assert loss_fn == "cross_entropy" and len(batch) == 8 and self.pending is None
            w = [list(b.loss_fn_inputs["weights"].data) for b in batch]; assert abs(sum(map(sum, w))-1) < 1e-4
            i = self.n+1; self.pending = sha(json.dumps([[b.model_input.to_ints(), [round(x, 9) for x in v]] for b, v in zip(batch, w)]).encode())
            if kind.endswith("unsent") and i == int(where[0]): die()
            self.log("FwdBwdRequest", token_count=sum(b.model_input.length for b in batch))
            if kind.endswith("forward") and i == int(where[0]): die()
            v = (2 if i < 900 else .16 if "gsm8k" in self.run else .11)+.05*math.sin(i)
            out = Dump(metrics={}, loss_fn_outputs=[dict(logprobs=tinker.TensorData(data=[-v]*b.model_input.length, dtype="float32", shape=[b.model_input.length])) for b in batch])
            return Done(lambda: out)
        def optim_step(self, q):
            assert (q.beta1, q.beta2, q.eps, q.weight_decay, q.grad_clip_norm) == (.9, .999, 1e-8, 0, 1.0) and self.pending
            self.chain = sha((self.chain+self.pending+repr(q.learning_rate)).encode()); self.pending = None; self.n += 1; self.lrs.append(q.learning_rate); self.log("OptimStepRequest")
            if self.n in (512, 1017, 1018, 1024): cloud.put("saved", f"{self.id}_step{self.n}", dict(chain=self.chain))
            if kind.endswith("step") and self.n == int(where[0]): die()                                             # the reply to this pair is lost
            return Done(lambda: Dump(metrics={}))
        def save(self, part, label):
            uri = f"tinker://{self.id}/{part}/{label}"; self.log("SaveWeightsRequest" if part == "weights" else "SaveWeightsForSamplerRequest")
            cloud.put("saved", self.id+"_"+part, dict(uri=uri, created=time.time(), run=self.run, chain=self.chain, updates=self.n, lrs=self.lrs)); return uri
        def save_state(self, label, ttl_seconds):
            uri = self.save("weights", label)
            if kind.endswith("state"): die()
            return Done(lambda: T.SaveWeightsResponse(path=uri))
        def save_weights_for_sampler(self, label, ttl_seconds):
            assert ttl_seconds == 60*86400
            if kind.endswith("restoring"): die()
            uri = self.save("sampler_weights", label)
            if kind.endswith("sampler"): die()
            return Done(lambda: T.SaveWeightsForSamplerResponse(path=uri))

    class Sampler:
        def __init__(self, sid, uri, label):
            from operations.p012 import a11_addendum15_registry as r
            model, part, _ = uri.removeprefix("tinker://").split("/"); s = cloud.get("saved", model+"_"+part); assert part == "sampler_weights" and s["uri"] == uri and s["updates"] == r.template(r.job(s["run"]))["dose"]["expected_updates"]
            self.model_path, self.sid, self.j, self.n, self.lock = uri, sid, r.job(s["run"]), 0, threading.Lock(); split = "holdout" if label.endswith("_holdout500") else "test"
            size = 500 if split == "holdout" else r.N[self.j["task"]]; order = list(range(size)); random.Random(s["chain"][:0]+s["run"]+split).shuffle(order)
            right = set(order[:p.plant(self.j, s["lrs"][0], split)]); self.tok = Tokenizer(); self.breaks = kind.endswith("eval") and label.endswith(where[0])
            self.q = {x["problem"]: (i, x["gold"], i in right and not self.breaks) for i, x in enumerate(p.questions(self.j["task"], split, size))}
        def sample(self, prompt, num_samples, sampling_params):
            q = sampling_params; assert (num_samples, q.max_tokens, q.temperature, q.top_p, q.top_k, q.stop) == (1, 4096, 0, 1, -1, [IM1])
            with self.lock: self.n += 1; n = self.n
            if self.breaks and n > int(where[1]):                                  # the line is dead: one call in three still reaches the provider
                if n % 3 == 0: cloud.span(self.sid, "sample 4b", 100+20*n, 109+20*n, prompt_length=prompt.length, max_tokens=4096)
                if n > int(where[1])+20: die()
                return Done(lambda: time.sleep(36000))
            begin = 100+20*n; body = self.tok.decode(prompt.to_ints()).split("\\boxed{}.\n\n")[1].split("<|im_end|>")[0]; i, gold, right = self.q[body]; assert q.seed == self.j["seed"]+i
            rng = random.Random(f"{self.j['run_id']}{body}"); size = rng.randint(100, 220) if self.j["task"] == "gsm8k" else rng.randint(900, 1700) if self.j["kind"] == "long" else rng.randint(250, 650)
            ids = self.tok.encode(("so "*size)[:size]+r"\boxed{"+(gold if right else "0")+"}")+[IM1]
            cloud.span(self.sid, "sample 4b", begin, begin+15, prompt_length=prompt.length, max_tokens=4096)
            return Done(lambda: Dump(prompt_cache_hit_tokens=0, sequences=[Dump(tokens=ids, stop_reason="stop", sequence_id="s")]))

    class Client:
        def __init__(self, display_name): self.label = display_name; self.sid = cloud.session(display_name)
        def create_lora_training_client(self, **k):
            assert (k["base_model"], k["rank"], k["train_mlp"], k["train_attn"], k["train_unembed"]) == (M4, 32, True, True, True)
            t = Trainer(self.sid, self.label, f"seed {k['seed']}"); t.log("CreateModelRequest"); return Done(lambda: t)
        def create_training_client_from_state_with_optimizer(self, path):
            model, part, _ = path.removeprefix("tinker://").split("/"); s = cloud.get("saved", model+"_"+part); assert part == "weights" and s["uri"] == path
            t = Trainer(self.sid, s["run"], s["chain"], s["updates"], s["lrs"]); t.log("LoadWeightsRequest"); return Done(lambda: t)
        def create_sampling_client(self, model_path):
            if kind.endswith("client") and self.label.endswith(where[0]): die()
            return Done(lambda: Sampler(self.sid, model_path, self.label))
        def close(self, status): return Done(lambda: None)

    stamp = lambda x: dt.datetime.fromtimestamp(x, dt.timezone.utc)
    class Rest:                                                                    # answers in the SDK's own types
        def get_session(self, sid): return Done(lambda: T.GetSessionResponse(training_run_ids=cloud.get("sessions", sid)["models"], sampler_ids=[]))
        def get_training_run(self, model):
            last = (cloud.root/"spans"/model.split(":")[0]).stat().st_mtime
            return Done(lambda: T.TrainingRun(training_run_id=model, base_model=M4, model_owner="stand-in", is_lora=True, lora_rank=32, last_request_time=stamp(last)))
        def list_checkpoints(self, model):
            out = []
            for part, k in (("weights", "training"), ("sampler_weights", "sampler")):
                if cloud.path("saved", model+"_"+part).is_file():
                    s = cloud.get("saved", model+"_"+part); out.append(T.Checkpoint(checkpoint_id=part+"/final", checkpoint_type=k, time=stamp(s["created"]), tinker_path=s["uri"], size_bytes=875017958))
            return Done(lambda: T.CheckpointsListResponse(checkpoints=out))
        def get_weights_info_by_tinker_path(self, uri): return Done(lambda: T.WeightsInfoResponse(base_model=M4, is_lora=True, lora_rank=32, train_unembed=True, train_mlp=True, train_attn=True))
        def search_sessions(self, q):
            hits = [(f.stem, json.loads(f.read_text())) for f in (cloud.root/"sessions").glob("*.json")]
            hits = sorted(((s, x) for s, x in hits if q.display_name.lower() in x["label"].lower()), key=lambda y: -y[1]["created"])[:q.limit]
            return Done(lambda: T.SessionSearchResponse(sessions=[T.SessionSummary(session_id=s, created_at=stamp(x["created"]), owner="o", project_id="p", checkpoints_count=0, display_name=x["label"]) for s, x in hits]))
        def export_session_trace(self, sid): return Done(lambda: "https://stand-in.googleapis.com/"+sid)

    def export(url):
        from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace
        out = Trace(); events = []
        for n, (begin, end, label, args) in enumerate(cloud.spans(url.rsplit("/", 1)[1])):
            for copy in range(2 if label.startswith("sample") and n % 5 == 0 else 1): events += [(begin, 1, 2*n+copy+1, label, args), (end, 2, 2*n+copy+1, label, {})]
        for t, k, track, label, args in sorted(events, key=lambda e: (e[0], e[1])):
            q = out.packet.add(); q.timestamp = t; q.track_event.type = k; q.track_event.track_uuid = track
            if k == 1:
                q.track_event.name = label
                for key, v in args.items():
                    x = q.track_event.debug_annotations.add(); x.name = key
                    if isinstance(v, int): x.int_value = v
                    else: x.string_value = v
        return out.SerializeToString()

    class Opener:
        def __init__(self, *handlers): pass
        def open(self, url, timeout):
            import io; return io.BytesIO(export(url))
    return Client, Rest, Opener


# ---------------------------------------------------------------- one launch
class Near(float):
    """The published GSM8K P was trained on another platform, whose cosine differs in the last bit at 38 of 1,024 steps."""
    def __eq__(self, other): return math.isclose(float(self), float(other), rel_tol=1e-13)
    def __ne__(self, other): return not self == other
    __hash__ = float.__hash__


def patched(world, start, fault, offset):
    from contextlib import ExitStack
    from unittest.mock import patch
    import tinker
    from experiments.p012 import evaluation
    from operations.p012 import a11_addendum11_ledger as L, a11_addendum15_receipts as rec
    from operations.p012.a11_addendum15_registry import a
    names = json.loads((world/"names.json").read_text()); real = evaluation.sha256_file; clock = L.now
    def load(request):
        if request["learning_rate"] != a.ORIGINAL[a.M4]: raise ValueError("Cookbook learning rate changed")
        tok = Tokenizer(); return tok, Renderer(tok)
    client, rest, opener = service(world, fault); s = ExitStack()
    for m in (a, a.old, a.scoring, a.t): s.enter_context(patch.object(m, "sha256_file", lambda q: names.get(real(q), real(q))))
    s.enter_context(patch.object(a.old, "load_renderer", load)); s.enter_context(patch.object(tinker, "ServiceClient", client)); s.enter_context(patch.object(tinker, "RestClient", rest))
    s.enter_context(patch.object(rec.urllib.request, "build_opener", opener)); s.enter_context(patch.object(L, "t0", lambda: (D(start), D(0))))
    s.enter_context(patch.object(L, "now", lambda: clock()+dt.timedelta(seconds=offset)))
    if (world/"diag").is_dir(): s.enter_context(patch.object(rec, "DIAG", world/"diag"))
    rate = a.old.cosine_lr; s.enter_context(patch.object(a.old, "cosine_lr", lambda *q: Near(rate(*q))))
    return s


def launch(world, action, release, run=None, start=None, fault="", offset=1300, wait=True, module="recovery"):
    q = subprocess.Popen([sys.executable, "-W", "ignore", "-B", str(HERE), "one", str(world), action, release, run or "-", str(start if start is not None else (world/"t0").read_text()), fault or "-", str(offset), module],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=world/"work")
    return finish(q) if wait else q


def fill(world):
    """The private rows of probe_a15, the ledger as it stood (real amounts for T6 and GSM8K P), and price pages for two days."""
    from operations.p012 import a11_addendum11_ledger as L, a11_addendum13 as t6
    from operations.p012.a11_addendum15 import r
    real = {n: json.loads((t6.OUT/n/"RESULT.json").read_text())["uncached_upper_usd"] for n in t6.NAMES}; keep = {n: (t6.OUT/n/"RESULT.json").read_bytes() for n in t6.NAMES}
    for n in t6.NAMES: shutil.move(t6.OUT/n, world/n)                                                            # the old fill writes its own T6 stand-ins; put the real ones back afterwards
    p.fill(world)
    for n in t6.NAMES: shutil.rmtree(t6.OUT/n); shutil.move(world/n, t6.OUT/n); assert (t6.OUT/n/"RESULT.json").read_bytes() == keep[n]
    page = next(L.ROOT.glob("tinker-prices-*.html")).read_bytes()
    for k in (0, 1, 2): (L.ROOT/f"tinker-prices-{L.now()+dt.timedelta(days=k):%Y%m%d}.html").write_bytes(page)
    gp = json.loads((r.OUT/GP/"RESULT.json").read_text())["accounting"]
    import sqlite3
    db = sqlite3.connect(L.ROOT/"admissions.sqlite")
    for n in t6.NAMES: db.execute("UPDATE jobs SET paid=? WHERE id=?", (real[n], t6.key(n)))
    quote = db.execute("SELECT price_record,opened,closed FROM jobs").fetchone()
    db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)", (GP, quote[1], gp["forecast_usd"], gp["reserved_usd"], gp["prior_paid_usd"], gp["prior_reserved_usd"], quote[0], quote[2], gp["upper_usd"])); db.commit()
    (world/"t0").write_text(str(SETTLED-sum(map(D, real.values()))-D(gp["upper_usd"])))


def accept(world, patch):
    """Puts the verdict on the stand-in audit branch, alone in its commit, in a folder of its own."""
    o = world/"origin.git"; env = dict(os.environ, GIT_INDEX_FILE=str(world/"index"), **{f"GIT_{k}_{f}": v for k in ("AUTHOR", "COMMITTER") for f, v in (("NAME", "s"), ("EMAIL", "s@example.org"))})
    v = json.loads((world/"VERDICT.json").read_text()); v["target_commit"] = patch; (world/"VERDICT.json").write_text(json.dumps(v))
    tip = GIT("rev-parse", AUDIT, cwd=o); GIT("read-tree", tip, cwd=o, env=env); blob = GIT("hash-object", "-w", world/"VERDICT.json", cwd=o)
    GIT("update-index", "--add", "--cacheinfo", f"100644,{blob},audit/claude/20261227a/VERDICT_ADDENDUM15.json", cwd=o, env=env)
    new = GIT("commit-tree", GIT("write-tree", cwd=o, env=env), "-p", tip, "-m", "verdict", cwd=o, env=env); GIT("update-ref", "refs/heads/"+AUDIT, new, cwd=o)


def ledger(world):
    import sqlite3
    db = sqlite3.connect(f"file:{world/'work'/DB}?mode=ro", uri=True); return {k: dict(held=h, paid=q, prior_paid=b, prior_held=c) for k, h, q, b, c in db.execute("SELECT id,held,paid,prior_paid,prior_reserved FROM jobs ORDER BY rowid")}


def totals(world, start=None):
    rows = ledger(world).values(); base = D(str(start if start is not None else (world/"t0").read_text()))
    return dict(paid=str(base+sum(D(x["paid"]) for x in rows if x["paid"] is not None)), held=str(sum(D(x["held"]) for x in rows if x["paid"] is None)))


def copy(world, tag):
    new = p.copy(world, tag); shutil.copy(world/"t0", new/"t0")
    if (world/"diag").is_dir(): shutil.copytree(world/"diag", new/"diag")
    runs = new/"work"/RUNS
    if runs.is_symlink() or runs.exists(): shutil.rmtree(runs)
    if (world/"work"/RUNS).exists(): shutil.copytree(world/"work"/RUNS, runs)
    return new


def diagnose(world):
    """The registered incident record, for the stand-in's own broken logs."""
    cloud = Cloud(world); rows = []; (world/"diag").mkdir(exist_ok=True)
    for n in (GR, MR, MP):
        raw = (world/"work"/RUNS/n/"training/train_loss.jsonl").read_bytes(); rows.append(dict(run_id=n, local_updates=len(raw.splitlines()), local_train_sha256=sha(raw)))
    (world/"diag/T8_STAGE1_20261226.json").write_text(json.dumps(dict(details=rows)))
    model = json.loads((world/"work"/RUNS/GR/"training/SERVER_MODEL_INFO.json").read_text())["model_id"]
    (world/"diag/RECOVERY_COST_CASES.json").write_text(json.dumps(dict(gsm8k_r_checkpoint=dict(path_digest=sha(cloud.get("saved", model+"_weights")["uri"].encode()), size=875017958))))


def model(world, n, i): return json.loads((world/"work"/RUNS/(n+(f"_recovery{i}" if i else ""))/"training/SERVER_MODEL_INFO.json").read_text())["model_id"]


def everything(world, patch, output, resume=None):
    """RESUME: start at this run of stages 2 and 3 (its earlier attempts are forgotten) and keep the log so far."""
    from operations.p012 import a11_addendum15_registry as r
    order = list(r.plan()); long, rest = order[4], order[5:]; log = json.loads(Path(output).read_text()) if resume else {}; t = time.time(); cloud = Cloud(world)
    def note(k, v): log[k] = v; Path(output).write_text(json.dumps(log, indent=1)+"\n"); print(f"{time.time()-t:6.0f} s", k, json.dumps(v)[:300], flush=True); return v
    say = lambda x: x.get("error") or ("ok" if x["exit"] == 0 else f"exit {x['exit']}")
    if resume: forget(world, resume)
    else: first_stage(world, patch, note, say, order, cloud, log)
    # ---- stages 2 and 3 with 30 USD less spent, so that everything fits under 280
    if not resume: (world/"t0").write_text(str(D((world/"t0").read_text())-30))
    faults = {long: ["step:700"], rest[0]: ["eval:greedy:1234"], rest[1]: [], rest[2]: ["sampler"], rest[3]: ["state"], rest[4]: ["step:3", "step:9"], rest[5]: ["eval:greedy:100", "eval:greedy:900"]}
    for n in [long, *rest][[long, *rest].index(resume) if resume else 0:]:
        note(n, [say(launch(world, "run" if not k else "recover", patch, n, fault=f)) for k, f in enumerate([*faults[n], ""])]); assert (world/"work"/OUT/n).is_dir(), n; publish(world, OUT/n)
    note("ledger at the end", dict(totals(world), rows=ledger(world))); note("replays", {n: say(launch(world, "replay", patch, n)) for n in (GR, MP, long, rest[0], rest[5])})
    note("analysis", launch(world, "analyze", patch)); note("again", say(launch(world, "analyze", patch)))


def forget(world, n):
    import sqlite3
    db = sqlite3.connect(world/"work"/DB); db.execute("DELETE FROM jobs WHERE id LIKE ?", (n+"%",)); db.execute("DELETE FROM t8_attempts WHERE name=?", (n,)); db.commit()
    for f in (world/"work"/RUNS).glob(n+"*"): shutil.rmtree(f)


def first_stage(world, patch, note, say, order, cloud, log):
    long, rest = order[4], order[5:]
    # ---- the three originals break where the real ones did
    broken = {GR: "state", MR: "step:1019", MP: "step:1018"}; jobs = {}
    for n in broken:
        jobs[n] = launch(world, "run", BASE, n, fault=broken[n], offset=0, wait=False, module="original")
        while n not in ledger(world) and jobs[n].poll() is None: time.sleep(.3)
    note("originals", {n: finish(q)["exit"] for n, q in jobs.items()}); diagnose(world)
    note("rows kept", {n: len((world/"work"/RUNS/n/"training/train_loss.jsonl").read_text().splitlines()) for n in broken}); note("ledger when broken", totals(world))
    # ---- refusals
    note("no review of the patch", say(launch(world, "recover", patch, GR))); accept(world, patch)
    note("before 20 quiet minutes", say(launch(world, "recover", patch, GR, offset=600)))
    with (world/"work"/PRIV/"a11/addendum11/a15"/(GR+".lock")).open("a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); note("old client still holds its lock", say(launch(world, "recover", patch, GR)))
    note("recover the finished GSM8K P", say(launch(world, "recover", patch, GP))); note("fresh start of a broken run", say(launch(world, "run", patch, MR)))
    note("long run before stage 1", say(launch(world, "run", patch, long))); assert totals(world) == log["ledger when broken"]
    x = copy(world, "tampered"); f = x/"work"/RUNS/MR/"training/train_loss.jsonl"; f.write_bytes(b"".join(f.read_bytes().splitlines(True)[:-1]))
    note("one local row removed", say(launch(x, "recover", patch, MR))); full = D((world/"t0").read_text())+17                   # 278.54 of 280 in use, the abandoned fit adds 2.58
    note("no room for the new hold", say(launch(x, "recover", patch, MP, start=full))); note("nothing charged by that refusal", totals(x) == totals(world) and not (x/"work"/RUNS/(MP+"_recovery1")).exists())
    # ---- other places to break, each in a copy
    x = copy(world, "breaks")
    note("GSM8K R breaks again while its state is restored", say(launch(x, "recover", patch, GR, fault="restoring"))); note("GSM8K R after that", say(launch(x, "recover", patch, GR)))
    note("MATH R breaks again after a lone forward pass", say(launch(x, "recover", patch, MR, fault="forward:40"))); note("... second recovery breaks in training", say(launch(x, "recover", patch, MR, fault="unsent:77")))
    note("MATH P breaks again before the first call of an evaluation", say(launch(x, "recover", patch, MP, fault="client:greedy"))); note("MATH P after that", say(launch(x, "recover", patch, MP)))
    note("... a third is refused", say(launch(x, "recover", patch, MR))); note("its ledger rows", {k: v for k, v in ledger(x).items() if k.startswith(MR)})
    # ---- the three recoveries, together; MATH P loses its second panel once more
    jobs = {n: launch(world, "recover", patch, n, fault="eval:holdout500:150" if n == MP else "", wait=False) for n in broken}
    note("recoveries", {n: say(finish(q)) for n, q in jobs.items()}); note("ledger with one panel broken", totals(world))
    note("MATH P, its second panel again", say(launch(world, "recover", patch, MP))); note("ledger after stage 1", dict(totals(world), rows=ledger(world)))
    saved = lambda n, i, what: cloud.get("saved", model(world, n, i)+"_"+what)["chain"]
    note("chains", dict(GSM8K_R_sampler_equals_its_final_state=len({s["chain"] for f in (cloud.root/"saved").glob("*_sampler_weights.json") if (s := json.loads(f.read_text()))["run"] == GR} | {saved(GR, 0, "weights")}) == 1,
        MATH_R_repeat_matches_at_1018=saved(MR, 0, "step1018") == saved(MR, 1, "step1018"), MATH_P_repeat_matches_at_1017=saved(MP, 0, "step1017") == saved(MP, 1, "step1017")))
    publish(world, *(OUT/n for n in broken)); note("public", {n: say(launch(world, "public", patch, n)) for n in order[:4]}); note("choice", launch(world, "select", patch))
    # ---- stage 2 at the real balance
    note("long run at the real balance", say(launch(world, "run", patch, long))); note("stage 3 while stage 2 waits", say(launch(world, "run", patch, rest[0]))); note("any exclusion written", (world/"work"/OUT/"exclusions").exists())
    base = D((world/"t0").read_text()); x = copy(world, "cancel"); note("long run cancelled above 286", launch(x, "run", patch, long, start=base+D("3"))); publish(x, OUT/"exclusions"); note("... then stage 3 is open", say(launch(x, "public", patch, long, start=base+D("3"))))


if __name__ == "__main__":
    do, world, *rest = sys.argv[1:]; world = Path(world).resolve()
    if do == "build": p.build(world, *rest)
    else:
        sys.path[:0] = [os.getcwd()]
        if do == "fill": fill(world)
        if do == "all": everything(world, *rest)
        if do == "one":
            action, release, run, start, fault, offset, module = rest; os.umask(0o077)
            from operations.p012 import a11_addendum15 as original, a11_addendum15_recovery as recovery
            with patched(world, start, "" if fault == "-" else fault, float(offset)):
                print("\n"+json.dumps(dict(original=original, recovery=recovery)[module].main(action, release, None if run == "-" else run)), flush=True)
