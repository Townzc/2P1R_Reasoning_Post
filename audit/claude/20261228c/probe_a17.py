"""Addendum 17 from admission to analysis, against a stand-in service that dies where it is told to.

  python -B probe_a17.py build WORLD CHECKOUT REPOSITORY RELEASE AUDIT_TIP VERDICT.json
  python -B probe_a17.py fill  WORLD                        (this and the next from WORLD/work, pinned T4 environment + perfetto 0.60.0)
  python -B probe_a17.py all   WORLD RELEASE OUTPUT.json {refusals|ordinary}      (one new WORLD for each)

WORLD is built as in 20261226k/probe_a15.py and 20261227a/probe_a15_recovery.py: a local origin and a working copy, one process per launch,
the packet's own reviews, fetches, SQLite ledger, trainer, evaluator, scorer, replay and analysis.  Real: every published T8 result and the
settled total of 281.313119047 USD.  Replaced: the paid service with its session search, checkpoints and trace exports, tokenizer and renderer,
the private rows (registered counts, token totals and overlaps) and the clock.  Planted: losses and right answers on or next to the thresholds.
"""
import fcntl, json, os, random, subprocess, sys, threading, time
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path[1:1] = [str(HERE.parent.parent/"20261227a"), str(HERE.parent.parent/"20261226k")]
import probe_a15 as p                                                                                              # noqa: E402
import probe_a15_recovery as q                                                                                     # noqa: E402
from probe_a15 import AUDIT, GIT, IM1, PRIV, Dump, Tokenizer, finish, publish                                      # noqa: E402
from probe_a15_recovery import DB, M4, RUNS, Cloud, Done, ledger, sha                                              # noqa: E402

OUT = p.R/"amendment11_addendum17_results_v1"; OPENING = D("281.313119047")
run = lambda t, k: f"a11_17_t8_4b_{t}_{k}_d20261203_s17"
MR, GR, ML, GL = run("math", "r"), run("gsm8k", "r"), run("math", "l"), run("gsm8k", "l")
RIGHT = {MR: 1650, GR: 1181, ML: 1725, GL: 1220}                                   # L minus R: MATH exactly +3.00 of 2,500, GSM8K 39 of 1,319 = +2.957
TASK = {MR: "math", GR: "gsm8k", ML: "math", GL: "gsm8k"}


def level(name, i):                                                                # pass 16 is exactly half of pass 2 on GSM8K, a little less on MATH
    return 2 if i <= 64 else .5 if i <= 128 else .4 if i <= 960 else .25 if name == GR else .24


def service(world, fault):
    """The service of 20261227d with the four new runs and the odd MATH questions."""
    import tinker
    from tinker import types as T
    cloud = Cloud(world); kind, *where = fault.split(":") if fault else [""]; die = lambda: os._exit(9)

    class Trainer:
        def __init__(self, sid, name, chain, n=0, lrs=()):
            s = cloud.get("sessions", sid); self.id = f"{sid}:train:{len(s['models'])}"; s["models"].append(self.id); cloud.put("sessions", sid, s)
            self.sid, self.name, self.chain, self.n, self.lrs, self.t, self.pending = sid, name, chain, n, list(lrs), 100, None
        def log(self, label, **kw): self.t += 20; cloud.span(self.sid, label, self.t, self.t+9, model_id=self.id, base_model=M4, **kw)
        def get_info(self): return T.GetInfoResponse(type="get_info", model_data=T.ModelData(arch="stand-in", model_name=M4, tokenizer_id=M4), model_id=self.id, is_lora=True, lora_rank=32, model_name=M4)
        def forward_backward(self, batch, loss_fn):
            assert loss_fn == "cross_entropy" and len(batch) == 8 and self.pending is None
            w = [list(b.loss_fn_inputs["weights"].data) for b in batch]; assert abs(sum(map(sum, w))-1) < 1e-4
            i = self.n+1; self.pending = sha(json.dumps([[b.model_input.to_ints(), [round(x, 9) for x in v]] for b, v in zip(batch, w)]).encode())
            if kind == "unsent" and i == int(where[0]): die()
            self.log("FwdBwdRequest", token_count=sum(b.model_input.length for b in batch))
            if kind == "forward" and i == int(where[0]): die()
            v = level(self.name, i)
            out = Dump(metrics={}, loss_fn_outputs=[dict(logprobs=tinker.TensorData(data=[-v]*b.model_input.length, dtype="float32", shape=[b.model_input.length])) for b in batch]); return Done(lambda: out)
        def optim_step(self, k):
            assert (k.beta1, k.beta2, k.eps, k.weight_decay, k.grad_clip_norm) == (.9, .999, 1e-8, 0, 1.0) and self.pending
            self.chain = sha((self.chain+self.pending+repr(k.learning_rate)).encode()); self.pending = None; self.n += 1; self.lrs.append(k.learning_rate); self.log("OptimStepRequest")
            if self.n in (20, 128, 1024): cloud.put("saved", f"{self.id}_step{self.n}", dict(chain=self.chain))
            if kind == "step" and self.n == int(where[0]): die()
            return Done(lambda: Dump(metrics={}))
        def save(self, part, label):
            uri = f"tinker://{self.id}/{part}/{label}"; self.log("SaveWeightsRequest" if part == "weights" else "SaveWeightsForSamplerRequest")
            cloud.put("saved", self.id+"_"+part, dict(uri=uri, created=time.time(), run=self.name, chain=self.chain, updates=self.n, lrs=self.lrs)); return uri
        def save_state(self, label, ttl_seconds):
            uri = self.save("weights", label)
            if kind == "state": die()
            return Done(lambda: T.SaveWeightsResponse(path=uri))
        def save_weights_for_sampler(self, label, ttl_seconds):
            assert ttl_seconds == 60*86400
            if kind == "restoring": die()
            uri = self.save("sampler_weights", label)
            if kind == "sampler": die()
            return Done(lambda: T.SaveWeightsForSamplerResponse(path=uri))

    class Sampler:
        def __init__(self, sid, uri, label):
            model, part, _ = uri.removeprefix("tinker://").split("/"); s = cloud.get("saved", model+"_"+part); n = s["run"]; self.name, self.task = n, TASK[n]
            assert part == "sampler_weights" and s["uri"] == uri and s["updates"] == (1024 if n in (MR, GR) else 128) and abs(s["lrs"][0]/(4.905e-6 if n in (MR, GR) else 1.635e-4)-1) < 1e-9 and label == n+"_greedy"
            self.model_path, self.sid, self.n, self.lock = uri, sid, 0, threading.Lock(); asked = tests(self.task); order = list(range(len(asked))); random.Random(n).shuffle(order); right = set(order[:RIGHT[n]])
            self.tok = Tokenizer(); self.breaks = kind == "eval"; self.q = {x["problem"]: (i, x["gold"], i in right and not self.breaks) for i, x in enumerate(asked)}
        def sample(self, prompt, num_samples, sampling_params):
            k = sampling_params; assert (num_samples, k.max_tokens, k.temperature, k.top_p, k.top_k, k.stop) == (1, 4096, 0, 1, -1, [IM1])
            with self.lock: self.n += 1; n = self.n
            if self.breaks and n > int(where[1]):                                  # the line is dead: one call in three still reaches the provider
                if n % 3 == 0: cloud.span(self.sid, "sample 4b", 100+20*n, 109+20*n, prompt_length=prompt.length, max_tokens=4096)
                if n > int(where[1])+20: die()
                return Done(lambda: time.sleep(36000))
            begin = 100+20*n; body = self.tok.decode(prompt.to_ints()).split("\\boxed{}.\n\n")[1].split("<|im_end|>")[0]; i, gold, right = self.q[body]; assert k.seed == 17+i      # even positions are not in q
            rng = random.Random(f"{self.name}{body}"); size = rng.randint(100, 220) if self.task == "gsm8k" else rng.randint(250, 650)
            ids = self.tok.encode(("so "*size)[:size]+r"\boxed{"+(gold if right else "0")+"}")+[IM1]
            cloud.span(self.sid, "sample 4b", begin, begin+15, prompt_length=prompt.length, max_tokens=4096)
            return Done(lambda: Dump(prompt_cache_hit_tokens=0, sequences=[Dump(tokens=ids, stop_reason="stop", sequence_id="s")]))

    class Client:
        def __init__(self, display_name): self.label = display_name; self.sid = cloud.session(display_name)
        def create_lora_training_client(self, **k):
            assert (k["base_model"], k["rank"], k["seed"], k["train_mlp"], k["train_attn"], k["train_unembed"]) == (M4, 32, 17, True, True, True)
            t = Trainer(self.sid, self.label, f"seed {k['seed']}"); t.log("CreateModelRequest"); return Done(lambda: t)
        def create_training_client_from_state_with_optimizer(self, path):
            model, part, _ = path.removeprefix("tinker://").split("/"); s = cloud.get("saved", model+"_"+part); assert part == "weights" and s["uri"] == path
            t = Trainer(self.sid, s["run"], s["chain"], s["updates"], s["lrs"]); t.log("LoadWeightsRequest")
            if kind == "load": die()
            return Done(lambda: t)
        def create_sampling_client(self, model_path):
            if kind == "client": die()
            return Done(lambda: Sampler(self.sid, model_path, self.label))
        def close(self, status): return Done(lambda: None)
    return (Client, *REST(world, "")[1:])


REST = q.service; q.service = service                                              # sessions, checkpoints and exports as before; q.patched installs this service
tests = lambda task: p.questions(task, "test", 5000)[::2] if task == "math" else p.questions(task, "test", 1319)


def patched(world, fault, offset):
    from unittest.mock import patch
    from operations.p012 import a11_addendum13_common as c
    s = q.patched(world, (world/"t0").read_text(), fault, offset); names = json.loads((world/"names.json").read_text()); real = c.digest
    s.enter_context(patch.object(c, "digest", lambda b: names.get(real(b), real(b)))); return s


def fill(world):
    """Rows, prices and earlier amounts as before; then the second draw, and one settled row that brings the ledger to the real total."""
    import sqlite3
    from operations.p012 import a11_addendum17_registry as g
    from operations.p012.a11_addendum15 import a, rel
    q.fill(world); names = json.loads((world/"names.json").read_text()); tok = Tokenizer(); renderer = p.Renderer(tok)
    for t in g.N:
        first = [json.loads(x) for x in Path(a_dataset(a, t)).read_text().splitlines()]; new = p.rows("draw-"+t, 512, g.INPUTS[t], tok)
        for i, x in enumerate(new): x["task"] = t; x["parent_id"] = first[i]["parent_id"] if i < g.OVERLAP[t] else x["parent_id"]
        f = PRIV/f"a11/addendum9/data/{t}/{g.DRAW}/p512_k1.jsonl"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("".join(json.dumps(x)+"\n" for x in new)); names[a.sha256_file(f)] = g.TRAIN[t]
        widths = []
        for x in new: d, v = a.old.rendered_datum(x, tok, renderer); widths.append([d.model_input.length, v["prompt_tokens"], v["target_tokens"]])
        assert sum(w[0] for w in widths) == g.INPUTS[t]; names[sha(rel.encode(widths))] = g.LENGTHS[t]
    full = next(Path(a_test(a, "math")) for _ in [0]).read_bytes(); assert names[sha(full)] == g.FULL_MATH; names[sha(b"".join(full.splitlines(True)[::2]))] = g.TEST["math"]
    (world/"names.json").write_text(json.dumps(names)); db = sqlite3.connect(world/"work"/DB); base = D((world/"t0").read_text()); paid = base+sum(D(x) for (x,) in db.execute("SELECT paid FROM jobs"))
    row = list(db.execute("SELECT * FROM jobs LIMIT 1").fetchone()); row[0], row[-1] = "earlier_runs", str(OPENING-paid); db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)", row); db.commit()


def a_dataset(a, t):
    b = a.reference(a.schedule(f"a11_11_t4_4b_{t}_l_lr4905em8_s17"))
    from zipfile import ZipFile
    with ZipFile(b) as z: return json.loads(z.read("training/REQUEST.json"))["dataset"]["path"]


def a_test(a, t):
    from zipfile import ZipFile
    with ZipFile(a.reference(a.schedule(f"a11_11_t4_4b_{t}_l_lr4905em8_s17"))) as z: return json.loads(z.read("evaluation/REQUEST.json"))["evaluation"]["path"]


def launch(world, action, release=None, name=None, fault="", offset=1300, wait=True):
    x = subprocess.Popen([sys.executable, "-W", "ignore", "-B", str(HERE), "one", str(world), action, release or "-", name or "-", fault or "-", str(offset)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=world/"work")
    return finish(x) if wait else x


def accept(world, release, folder="20261228c"):
    o = world/"origin.git"; env = dict(os.environ, GIT_INDEX_FILE=str(world/"index"), **{f"GIT_{k}_{f}": v for k in ("AUTHOR", "COMMITTER") for f, v in (("NAME", "s"), ("EMAIL", "s@example.org"))})
    assert json.loads((world/"VERDICT.json").read_text())["target_commit"] == release; tip = GIT("rev-parse", AUDIT, cwd=o); GIT("read-tree", tip, cwd=o, env=env); blob = GIT("hash-object", "-w", world/"VERDICT.json", cwd=o)
    GIT("update-index", "--add", "--cacheinfo", f"100644,{blob},audit/claude/{folder}/VERDICT_ADDENDUM17.json", cwd=o, env=env)
    GIT("update-ref", "refs/heads/"+AUDIT, GIT("commit-tree", GIT("write-tree", cwd=o, env=env), "-p", tip, "-m", "verdict", cwd=o, env=env), cwd=o)


def money(world):
    rows = ledger(world); base = D((world/"t0").read_text()); return dict(paid=str(base+sum(D(x["paid"]) for x in rows.values() if x["paid"] is not None)), held=str(sum((D(x["held"]) for x in rows.values() if x["paid"] is None), D(0))),
                                                                          new={k: x["paid"] for k, x in rows.items() if k.startswith("a11_17_")})


def everything(world, release, output, part):
    log = {}; t = time.time(); cloud = Cloud(world)
    def note(k, v): log[k] = v; Path(output).write_text(json.dumps(log, indent=1)+"\n"); print(f"{time.time()-t:6.0f} s", k, json.dumps(v)[:300], flush=True); return v
    say = lambda x: x.get("error") or ("ok" if x["exit"] == 0 else f"exit {x['exit']}"); done = lambda w, n: (w/"work"/OUT/n).is_dir()
    note("prepare", say(launch(world, "prepare"))); note("verify", say(launch(world, "verify", release))); note("opening ledger", money(world))
    if part == "refusals": note("no review", say(launch(world, "run", release, MR)))
    accept(world, release)
    if part == "refusals": return refusals(world, release, note, say, done)
    ordinary(world, release, note, say, done, cloud)


def refusals(world, release, note, say, done):
    with next((world/"work"/PRIV).rglob("math_odd2500.jsonl")).with_name("serial.lock").open("a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); note("another program holds the lock", say(launch(world, "run", release, MR)))
    note("out of order", {n: say(launch(world, "run", release, n)) for n in (GR, ML, GL)}); note("another kind of run", say(launch(world, "run", release, "a11_15_t8_4b_math_r_long_low_s17"))); assert money(world)["new"] == {}
    x = q.copy(world, "even"); f = x/"work"/PRIV; g = next(f.rglob("math_odd2500.jsonl")); raw = g.read_bytes(); g.unlink(); g.write_bytes(raw.replace(b"Question 0 ", b"Question 1 ", 1)); note("another MATH question in the file", say(launch(x, "run", release, MR)))
    x = q.copy(world, "data"); g = next((x/"work"/PRIV).rglob("20261203/p512_k1.jsonl")); raw = g.read_bytes(); g.unlink(); g.write_bytes(raw[:-2]+b" }\n"); note("a changed training file", {n: say(launch(x, "run", release, n)) for n in (MR,)}); assert money(x)["new"] == {}
    # ---- the expensive break: MATH R loses 300 steps
    x = q.copy(world, "expensive"); note("MATH R breaks at step 300", say(launch(x, "run", release, MR, fault="step:300"))); note("GSM8K R while MATH R is broken", say(launch(x, "run", release, GR)))
    note("... repeated", say(launch(x, "recover", release, MR))); publish(x, OUT/MR); note("ledger then", money(x)); note("GSM8K R after that", say(launch(x, "run", release, GR))); note("... finished", done(x, GR))
    if done(x, GR): publish(x, OUT/GR); note("MATH L after that", say(launch(x, "run", release, ML))); note("GSM8K L after that", say(launch(x, "run", release, GL))); note("ledger at the stop", money(x))


def ordinary(world, release, note, say, done, cloud):
    """The four runs in order, with cheap breaks at seven places."""
    for n, faults in ((MR, ["unsent:1", "step:20"]), (GR, ["state", "load"]), (ML, ["eval:greedy:30", "client"]), (GL, ["sampler"])):
        seen = [say(launch(world, "run", release, n, fault=faults[0]))]+(["too early: "+say(launch(world, "recover", release, n, offset=600))] if n == MR else [])
        seen += [say(launch(world, "recover", release, n, fault=f)) for f in [*faults[1:], ""]]; note(n, seen); assert done(world, n), n
        if n == MR: note("GSM8K R before MATH R is public", say(launch(world, "run", release, GR)))
        note("ledger after "+n, money(world)); publish(world, OUT/n)
    model = lambda n, i: json.loads((world/"work"/RUNS/(n+(f"_recovery{i}" if i else ""))/"training/SERVER_MODEL_INFO.json").read_text())["model_id"]
    note("MATH R repeats the same steps", cloud.get("saved", model(MR, 1)+"_step20")["chain"] == cloud.get("saved", model(MR, 2)+"_step20")["chain"])
    note("finished run again", say(launch(world, "run", release, MR))); note("public", {n: say(launch(world, "public", release, n)) for n in (MR, GR, ML, GL)}); note("replays", {n: say(launch(world, "replay", release, n)) for n in (MR, GR, ML, GL)})
    note("analysis with the stand-in's prompt lengths", say(launch(world, "analyze", release)))               # the new answers must be to the same prompts as the old ones
    note("analysis", launch(world, "analyze, lengths equal", release)); note("again", say(launch(world, "analyze, lengths equal", release))); note("closing ledger", money(world))


if __name__ == "__main__":
    do, world, *rest = sys.argv[1:]; world = Path(world).resolve()
    if do == "build": p.build(world, *rest)
    else:
        sys.path[:0] = [os.getcwd()]
        if do == "fill": fill(world)
        if do == "all": everything(world, *rest)
        if do == "one":
            action, release, name, fault, offset = rest; os.umask(0o077)
            from operations.p012 import a11_addendum17 as a17
            if action.startswith("analyze,"):
                look, kept, action = a17.analysis.observations, {}, "analyze"
                def same(folder, task, arm, seed, original): x, n, h = look(folder, task, arm, seed, original); return x, kept.setdefault(task, n), h
                a17.analysis.observations = same
            with patched(world, "" if fault == "-" else fault, float(offset)):
                print("\n"+json.dumps(a17.main(action, None if release == "-" else release, None if name == "-" else name)), flush=True)
