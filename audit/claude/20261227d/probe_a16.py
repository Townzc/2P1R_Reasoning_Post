"""The merged T8 version (Addendum 16, 288 USD), from two unfinished MATH fits to the analysis, against a stand-in service.

  python -B probe_a16.py build WORLD CHECKOUT REPOSITORY RELEASE OLD_AUDIT VERDICT.json      (OLD_AUDIT: before the review of the first recovery)
  python -B probe_a16.py fill  WORLD                                                         (this and the next from WORLD/work, pinned T4 environment + perfetto 0.60.0)
  python -B probe_a16.py all   WORLD RELEASE AUDIT_TIP OUTPUT.json [RUN]                      (RUN: resume at "added" or at this seed 29 run)

WORLD is built as in 20261226k/probe_a15.py and 20261227a/probe_a15_recovery.py.  Real: both published GSM8K runs, the T6 results, the settled
amounts, the review of the first recovery.  The two MATH fits break under the original program, are repeated by the first recovery, and are still
running when the merged version is accepted, as on 27 December.  Planted: training losses that decide which rate is added, validation ties,
test counts on or next to the thresholds.  Every process that dies does so where the fault says.
"""
import json, math, os, random, shutil, subprocess, sys, threading, time, fcntl
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path[1:1] = [str(HERE.parent.parent/"20261227a"), str(HERE.parent.parent/"20261226k")]
import probe_a15 as p                                                                                              # noqa: E402
import probe_a15_recovery as q                                                                                     # noqa: E402
from probe_a15 import AUDIT, GIT, IM1, OUT, PRIV, Dump, Tokenizer, finish, publish                                 # noqa: E402
from probe_a15_recovery import BASE, DB, GP, GR, M4, MP, MR, RUNS, Cloud, Done, ledger, sha                       # noqa: E402

PATCH1 = "227f0f9cd306d8eafa024e358b6e371f90a6ea8d"; LOW, MID, FLOOR = 1.635e-5, 4.905e-6, 1.635e-6
new = lambda t, lr: f"a11_16_t8_4b_{t}_r_lr{ {MID: '4905em9', FLOOR: '1635em9'}[lr] }_s17"
GM, GF, MM, MF = new("gsm8k", MID), new("gsm8k", FLOOR), new("math", MID), new("math", FLOOR)
late = lambda t, k: f"a11_15_t8_4b_{t}_{k}_selected_s29"; LONG = "a11_15_t8_4b_math_r_long_low_s17"


def level(run, i):
    """Loss of update i.  Passes 2 and 16 decide: GSM8K still memorizes at the middle rate, MATH does not."""
    if run in (GM, GF, MM): return (.7 if i <= 64 else .5 if i <= 128 else .4 if i <= 960 else {GM: .24, GF: .31, MM: .26}[run])
    return 2 if i < 900 else .11


def plant(j, lr, split):
    t, k = j["task"], j["cell"]
    if split == "holdout":                                                                                         # real counts: R 377 459 439 435, 227 296 303; P 451 471 470 468, 317 341 347
        return {("gsm8k", "R", MID): 458, ("gsm8k", "R", FLOOR): 459, ("math", "R", LOW): 303, ("math", "R", MID): 303, ("math", "P", LOW): 346}[t, k, lr]
    if j["seed"] == 17: return {("gsm8k", "R", MID): 1120, ("gsm8k", "R", FLOOR): 1099+53, ("math", "R", LOW): 2900, ("math", "R", MID): 2947+200, ("math", "P", LOW): 3400}[t, k, lr]
    return {("gsm8k", "R"): 1160, ("math", "R"): 3151, ("gsm8k", "P"): 1210, ("math", "P"): 3300, ("gsm8k", "L"): 1181, ("math", "L"): 3190}[t, k]


def service(world, fault):
    """The service of 20261227a with other losses and answers, one more place to die (load), and names of the added runs."""
    import tinker
    from tinker import types as T
    cloud = Cloud(world); kind, *where = fault.split(":") if fault else [""]
    die = lambda: os._exit(9)

    class Trainer:
        def __init__(self, sid, run, chain, n=0, lrs=()):
            s = cloud.get("sessions", sid); self.id = f"{sid}:train:{len(s['models'])}"; s["models"].append(self.id); cloud.put("sessions", sid, s)
            self.sid, self.run, self.chain, self.n, self.lrs, self.t, self.pending = sid, run, chain, n, list(lrs), 100, None
        def log(self, label, **kw): self.t += 20; cloud.span(self.sid, label, self.t, self.t+9, model_id=self.id, base_model=M4, **kw)
        def get_info(self): return T.GetInfoResponse(type="get_info", model_data=T.ModelData(arch="stand-in", model_name=M4, tokenizer_id=M4), model_id=self.id, is_lora=True, lora_rank=32, model_name=M4)
        def forward_backward(self, batch, loss_fn):
            assert loss_fn == "cross_entropy" and len(batch) == 8 and self.pending is None
            w = [list(b.loss_fn_inputs["weights"].data) for b in batch]; assert abs(sum(map(sum, w))-1) < 1e-4
            i = self.n+1; self.pending = sha(json.dumps([[b.model_input.to_ints(), [round(x, 9) for x in v]] for b, v in zip(batch, w)]).encode())
            if kind == "unsent" and i == int(where[0]): die()
            self.log("FwdBwdRequest", token_count=sum(b.model_input.length for b in batch))
            if kind == "forward" and i == int(where[0]): die()
            v = level(self.run, i)
            out = Dump(metrics={}, loss_fn_outputs=[dict(logprobs=tinker.TensorData(data=[-v]*b.model_input.length, dtype="float32", shape=[b.model_input.length])) for b in batch])
            return Done(lambda: out)
        def optim_step(self, k):
            assert (k.beta1, k.beta2, k.eps, k.weight_decay, k.grad_clip_norm) == (.9, .999, 1e-8, 0, 1.0) and self.pending
            self.chain = sha((self.chain+self.pending+repr(k.learning_rate)).encode()); self.pending = None; self.n += 1; self.lrs.append(k.learning_rate); self.log("OptimStepRequest")
            if self.n in (1017, 1018, 1024): cloud.put("saved", f"{self.id}_step{self.n}", dict(chain=self.chain))
            if kind == "step" and self.n == int(where[0]): die()
            return Done(lambda: Dump(metrics={}))
        def save(self, part, label):
            uri = f"tinker://{self.id}/{part}/{label}"; self.log("SaveWeightsRequest" if part == "weights" else "SaveWeightsForSamplerRequest")
            cloud.put("saved", self.id+"_"+part, dict(uri=uri, created=time.time(), run=self.run, chain=self.chain, updates=self.n, lrs=self.lrs)); return uri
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
            from operations.p012 import a11_addendum15_registry as r, a11_addendum16_registry as g
            model, part, _ = uri.removeprefix("tinker://").split("/"); s = cloud.get("saved", model+"_"+part); self.j = g.job(s["run"])
            assert part == "sampler_weights" and s["uri"] == uri and s["updates"] == {"L": 128}.get(self.j["cell"], 1024)
            self.model_path, self.sid, self.n, self.lock = uri, sid, 0, threading.Lock(); split = "holdout" if label.endswith("_holdout500") else "test"
            size = 500 if split == "holdout" else r.N[self.j["task"]]; order = list(range(size)); random.Random(s["run"]+split).shuffle(order); rate = min(r.LOW, s["lrs"][0]) if self.j["seed"] == 17 else None
            if self.j["seed"] == 17: rate = next(x for x in (LOW, MID, FLOOR) if math.isclose(x, s["lrs"][0], rel_tol=1e-9))
            right = set(order[:plant(self.j, rate, split)]); self.tok = Tokenizer(); self.breaks = kind == "eval" and label.endswith(where[0])
            self.q = {x["problem"]: (i, x["gold"], i in right and not self.breaks) for i, x in enumerate(p.questions(self.j["task"], split, size))}
        def sample(self, prompt, num_samples, sampling_params):
            k = sampling_params; assert (num_samples, k.max_tokens, k.temperature, k.top_p, k.top_k, k.stop) == (1, 4096, 0, 1, -1, [IM1])
            with self.lock: self.n += 1; n = self.n
            if self.breaks and n > int(where[1]):
                if n % 3 == 0: cloud.span(self.sid, "sample 4b", 100+20*n, 109+20*n, prompt_length=prompt.length, max_tokens=4096)
                if n > int(where[1])+20: die()
                return Done(lambda: time.sleep(36000))
            begin = 100+20*n; body = self.tok.decode(prompt.to_ints()).split("\\boxed{}.\n\n")[1].split("<|im_end|>")[0]; i, gold, right = self.q[body]; assert k.seed == self.j["seed"]+i
            rng = random.Random(f"{self.j['run_id']}{body}"); size = rng.randint(100, 220) if self.j["task"] == "gsm8k" else rng.randint(250, 650)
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
            t = Trainer(self.sid, s["run"], s["chain"], s["updates"], s["lrs"]); t.log("LoadWeightsRequest")
            if kind == "load": die()
            return Done(lambda: t)
        def create_sampling_client(self, model_path):
            if kind == "client" and self.label.endswith(where[0]): die()
            return Done(lambda: Sampler(self.sid, model_path, self.label))
        def close(self, status): return Done(lambda: None)
    return (Client, *REST(world, "")[1:])


REST = q.service; q.service = service                                                                              # sessions, checkpoints and exports as before; q.patched installs this service


def launch(world, action, release, run=None, start=None, fault="", offset=1300, wait=True, module="a16"):
    x = subprocess.Popen([sys.executable, "-W", "ignore", "-B", str(HERE), "one", str(world), action, release, run or "-", str(start if start is not None else (world/"t0").read_text()), fault or "-", str(offset), module],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=world/"work")
    return finish(x) if wait else x


def fill(world):
    """Rows, prices and T6 as before, then the published GSM8K R as it stands in the real ledger."""
    import sqlite3
    q.fill(world); db = sqlite3.connect(world/"work"/DB); a = json.loads((OUT/GR/"RESULT.json").read_text())["accounting"]
    opened, quote, closed = db.execute("SELECT opened,price_record,closed FROM jobs WHERE id=?", (GP,)).fetchone()
    db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)", (GR, opened, a["forecast_usd"], a["reserved_usd"], a["prior_paid_usd"], a["prior_reserved_usd"], quote, closed, a["upper_usd"])); db.commit()


def accept(world, release, folder="20261227d"):
    o = world/"origin.git"; env = dict(os.environ, GIT_INDEX_FILE=str(world/"index"), **{f"GIT_{k}_{f}": v for k in ("AUTHOR", "COMMITTER") for f, v in (("NAME", "s"), ("EMAIL", "s@example.org"))})
    v = json.loads((world/"VERDICT.json").read_text()); assert v["target_commit"] == release
    tip = GIT("rev-parse", AUDIT, cwd=o); GIT("read-tree", tip, cwd=o, env=env); blob = GIT("hash-object", "-w", world/"VERDICT.json", cwd=o)
    GIT("update-index", "--add", "--cacheinfo", f"100644,{blob},audit/claude/{folder}/VERDICT_ADDENDUM15.json", cwd=o, env=env)
    GIT("update-ref", "refs/heads/"+AUDIT, GIT("commit-tree", GIT("write-tree", cwd=o, env=env), "-p", tip, "-m", "verdict", cwd=o, env=env), cwd=o)


def money(world, start=None):
    rows = ledger(world).values(); base = D(str(start if start is not None else (world/"t0").read_text()))
    paid, held = base+sum(D(x["paid"]) for x in rows if x["paid"] is not None), sum((D(x["held"]) for x in rows if x["paid"] is None), D(0)); return dict(paid=str(paid), held=str(held), total=str(paid+held))


def everything(world, release, tip, output, resume=None):
    log = json.loads(Path(output).read_text()) if resume else {}; t = time.time(); cloud = Cloud(world); (world/"diag").mkdir(exist_ok=True)
    def note(k, v): log[k] = v; Path(output).write_text(json.dumps(log, indent=1)+"\n"); print(f"{time.time()-t:6.0f} s", k, json.dumps(v)[:300], flush=True); return v
    say = lambda x: x.get("error") or ("ok" if x["exit"] == 0 else f"exit {x['exit']}")
    chain = lambda n, i, what: cloud.get("saved", json.loads((world/"work"/RUNS/(n+(f"_recovery{i}" if i else ""))/"training/SERVER_MODEL_INFO.json").read_text())["model_id"]+"_"+what)["chain"]
    def upto(n):                                                                                                   # everything of this run and of the later ones is made again
        import sqlite3
        db = sqlite3.connect(world/"work"/DB); db.execute("DELETE FROM jobs WHERE id LIKE ?", (n+"%",)); db.execute("DELETE FROM t8_attempts WHERE name=?", (n,)); db.commit()
        for f in (world/"work"/RUNS).glob(n+"*"): shutil.rmtree(f)
    if not resume:
        # ---- 1. the MATH fits break under the original program and are repeated by the first recovery
        real = json.loads((OUT/"diagnostics/T8_STAGE1_20261226.json").read_text()); jobs = {}
        for n, f in ((MR, "step:1019"), (MP, "step:1018")):
            jobs[n] = launch(world, "run", BASE, n, fault=f, offset=0, wait=False, module="original")
            while n not in ledger(world) and jobs[n].poll() is None: time.sleep(.3)
        note("originals", {n: say(finish(x)) for n, x in jobs.items()})
        for d in real["details"]:
            if d["run_id"] in jobs: raw = (world/"work"/RUNS/d["run_id"]/"training/train_loss.jsonl").read_bytes(); d.update(local_updates=len(raw.splitlines()), local_train_sha256=sha(raw))
        (world/"diag/T8_STAGE1_20261226.json").write_text(json.dumps(real)); shutil.copy(OUT/"diagnostics/RECOVERY_COST_CASES.json", world/"diag")
        GIT("update-ref", "refs/heads/"+AUDIT, tip, cwd=world/"origin.git"); GIT("fetch", "-q", "origin", cwd=world/"work")
        note("merged version without a review", say(launch(world, "run", release, GM)))
        first = {n: launch(world, "recover", PATCH1, n, wait=False, module="recovery") for n in (MR, MP)}
        while sum(k.endswith("_recovery1") for k in ledger(world)) < 2 and all(x.poll() is None for x in first.values()): time.sleep(.3)
        note("ledger while both MATH fits run", dict(money(world), rows=ledger(world)))
        # ---- 2. the merged version is accepted while they run; GSM8K moves on, everything else waits
        accept(world, release); note("accepted, but this clone has not fetched the review", say(launch(world, "run", release, GM))); GIT("fetch", "-q", "origin", cwd=world/"work"); note("verify", say(launch(world, "verify", release)))
        note("MATH at 4.905e-6 before its R is public", say(launch(world, "run", release, MM))); note("GSM8K at 1.635e-6 before 4.905e-6", say(launch(world, "run", release, GF)))
        note("seed 29 too early", say(launch(world, "run", release, late("math", "r")))); note("long run", say(launch(world, "run", release, LONG))); note("a finished run again", say(launch(world, "recover", release, GP)))
        note("MATH fits", {n: say(finish(x)) for n, x in first.items()})
    if resume in (None, "added"):
        note("first recovery replays under the new review", {n: say(launch(world, "replay", PATCH1, n, module="recovery")) for n in (MR, MP)})
        note("GSM8K 4.905e-6 breaks before its first training call", say(launch(world, "run", release, GM, fault="unsent:1")))
        note("... too early", say(launch(world, "recover", release, GM, offset=600))); note("... breaks in training", say(launch(world, "recover", release, GM, fault="step:9")))
        note("... finishes", say(launch(world, "recover", release, GM)))
        note("MATH repeats match before the break", dict(R=chain(MR, 0, "step1018") == chain(MR, 1, "step1018"), P=chain(MP, 0, "step1017") == chain(MP, 1, "step1017")))
        note("GSM8K 1.635e-6 before 4.905e-6 is public", say(launch(world, "run", release, GF))); publish(world, OUT/GM, OUT/MR, OUT/MP); note("public", {n: say(launch(world, "public", release, n)) for n in (GR, GP, MR, MP, GM)})
        note("ledger after stage 1 and one added run", dict(money(world), rows=ledger(world)))
        # ---- 3. a changed loss or a rate that was not opened
        x = q.copy(world, "loss"); f = x/"work"/OUT/GM/"TRAIN.jsonl"; rows = f.read_bytes().splitlines(True); r9 = json.loads(rows[1000]); r9["loss"] = .9; f.unlink(); f.write_bytes(b"".join(rows[:1000])+json.dumps(r9).encode()+b"\n"+b"".join(rows[1001:]))
        note("one loss changed", say(launch(x, "run", release, GF)))
        # ---- 4. the other added runs, together; MATH needs no second one
        two = {GF: launch(world, "run", release, GF, wait=False, fault="state"), MM: launch(world, "run", release, MM, wait=False, fault="eval:greedy:700")}; note("two added runs break", {n: say(finish(x)) for n, x in two.items()})
        note("GSM8K 1.635e-6 breaks while its state loads", say(launch(world, "recover", release, GF, fault="load"))); note("... finishes", say(launch(world, "recover", release, GF)))
        note("MATH 4.905e-6, its first panel again", say(launch(world, "recover", release, MM, fault="client:holdout500"))); note("... its second panel", say(launch(world, "recover", release, MM)))
        note("seed 29 before they are public", say(launch(world, "run", release, late("math", "r")))); publish(world, OUT/GF, OUT/MM)
        note("MATH at 1.635e-6, not opened", say(launch(world, "run", release, MF))); note("choice", launch(world, "select", release)); note("ledger after the added runs", dict(money(world), rows=ledger(world)))
        # ---- 5. money: waiting, leaving out
        base = D((world/"t0").read_text()); room = 288-D(money(world)["paid"]); need = {k: D(json.loads((R16/"REQUESTS.json").read_text())[i]["reserve_usd"]) for k, i in (("r", 8), ("p", 9))}
        x = q.copy(world, "short"); note("no room for the first confirmation", say(launch(x, "run", release, late("math", "r"), start=base+room-need["r"]+D("0.01")))); note("written as left out", (x/"work"/OUT/"exclusions"/(late("math", "r")+".json")).exists())
    order = [late(t, k) for t in ("math", "gsm8k") for k in "rpl"]; faults = dict(zip(order, (["step:700"], [], ["sampler"], ["forward:40", "client:greedy"], ["eval:greedy:900"], [])))
    pairs = [order[k:k+2] for k in (0, 2, 4)]
    for k, pair in enumerate(pairs):                                                                               # two at a time: the second is admitted under the hold of the first
        if resume in order and resume not in pair and resume not in sum(pairs[:k], []): continue
        if resume in pair: [upto(n) for n in pair]
        if k == 0: note("MATH P before R is admitted", say(launch(world, "run", release, pair[1])))
        jobs, seen = {}, {}
        for n in pair:
            jobs[n] = launch(world, "run", release, n, fault=(faults[n] or [""])[0], wait=False)
            while n not in ledger(world) and jobs[n].poll() is None: time.sleep(.3)
        seen = {n: [say(finish(x))] for n, x in jobs.items()}
        for n in pair:
            for g in [*faults[n], ""][1:]: seen[n].append(say(launch(world, "recover", release, n, fault=g)))
            note(n, seen[n]); assert (world/"work"/OUT/n).is_dir(), n
        publish(world, *(OUT/n for n in pair))
    note("ledger at the end", dict(money(world), rows=ledger(world))); note("replays", {n: say(launch(world, "replay", release, n)) for n in (MR, GM, GF, MM, order[0], order[3])})
    note("analysis", launch(world, "analyze", release)); note("again", say(launch(world, "analyze", release)))


R16 = p.R/"amendment11_addendum16_review_v1"
if __name__ == "__main__":
    do, world, *rest = sys.argv[1:]; world = Path(world).resolve()
    if do == "build": p.build(world, *rest)
    else:
        sys.path[:0] = [os.getcwd()]
        if do == "fill": fill(world)
        if do == "all": everything(world, *rest)
        if do == "one":
            action, release, run, start, fault, offset, module = rest; os.umask(0o077)
            from operations.p012 import a11_addendum15 as original, a11_addendum15_recovery as recovery, a11_addendum16 as a16
            with q.patched(world, start, "" if fault == "-" else fault, float(offset)):
                print("\n"+json.dumps(dict(original=original, recovery=recovery, a16=a16)[module].main(action, release, None if run == "-" else run)), flush=True)
