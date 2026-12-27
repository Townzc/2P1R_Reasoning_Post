"""The eleven Qwen runs of packet 15 from admission to analysis, against a stand-in service.

  python -B probe_a15.py build WORLD CHECKOUT REPOSITORY RELEASE AUDIT_TIP VERDICT.json
  python -B probe_a15.py all   WORLD RELEASE OUTPUT.json          (from WORLD/work, in the pinned T4 environment)

WORLD holds a bare "origin" and a working copy that share the objects of REPOSITORY.  So the packet's own fetches, ancestry checks,
reviews, publications, SQLite ledger, trainer, evaluator, scorer, replay and analysis all run unchanged, one process per launch.
Replaced: the paid service, tokenizer and renderer (one id per character), the private rows (same files, counts and token totals), the
balance before the start, and the two T6 receipts.  Accuracies and validation counts are planted, so every decision is known in advance.
"""
import json, math, os, random, re, shutil, subprocess, sys, time
from pathlib import Path

GIT = lambda *a, cwd=None, **k: subprocess.run(["git", *map(str, a)], cwd=cwd, check=True, capture_output=True, text=True, **k).stdout.strip()
CODE, AUDIT = "codex/icml-acl-2027", "claude/audit"
R = Path("reports/p012_20261111"); OUT = R/"amendment11_addendum15_results_v1"; PRIV = Path(".local/p012_20261111")
IM0, IM1, TH0, TH1 = 248045, 248046, 248068, 248069
SPECIAL = {"<|im_start|>": IM0, "<|im_end|>": IM1, "<think>": TH0, "</think>": TH1}; BACK = {v: k for k, v in SPECIAL.items()}
START = 245.62                                                                     # 239.66 settled, of which 5.96 is booked on the two T6 rows below


# ---------------------------------------------------------------- text in, one id per character
class Tokenizer:
    def encode(self, text, add_special_tokens=False):
        out = []
        for part in re.split("(" + "|".join(map(re.escape, SPECIAL)) + ")", text):
            out.extend([SPECIAL[part]] if part in SPECIAL else map(ord, part))
        return out
    def decode(self, ids, skip_special_tokens=False): return "".join(BACK.get(i) or chr(i) for i in ids)
    def convert_tokens_to_ids(self, t): return SPECIAL[t]
    def apply_chat_template(self, messages, add_generation_prompt=False, enable_thinking=None, return_dict=False, tokenize=True):
        assert enable_thinking is False
        text = "".join("<|im_start|>" + m["role"] + "\n" + ("<think>\n\n</think>\n\n" if m["role"] == "assistant" else "") + m["content"] + "<|im_end|>\n" for m in messages)
        text += "<|im_start|>assistant\n<think>\n\n</think>\n\n" if add_generation_prompt else ""
        return self.encode(text) if tokenize else text


class Renderer:
    def __init__(self, tok): self.tok = tok
    def get_stop_sequences(self): return [IM1]
    def build_generation_prompt(self, messages):
        import tinker
        return tinker.ModelInput.from_ints(self.tok.apply_chat_template(messages, add_generation_prompt=True, enable_thinking=False))
    def build_supervised_example(self, messages, train_on_what):
        import tinker, torch
        ids = self.tok.apply_chat_template(messages, enable_thinking=False)[:-1]; n = self.build_generation_prompt(messages[:1]).length
        return tinker.ModelInput.from_ints(ids), torch.tensor([0.]*n+[1.]*(len(ids)-n))


# ---------------------------------------------------------------- private rows with the registered counts and token totals
def rows(kind, n, tokens, tok):
    out = [dict(parent_id=f"{kind}/{i}", solution_hash=f"{i:064x}", problem=f"Problem {i} of {kind}.", solution="", draw=0) for i in range(n)]
    base = [len(tok.apply_chat_template([dict(role="user", content=r["problem"])], add_generation_prompt=True, enable_thinking=False)) for r in out]
    left = tokens-sum(base); rng = random.Random(kind); w = [rng.uniform(.5, 1.5) for _ in out]; s = sum(w)
    size = [max(1, int(left*x/s)) for x in w]
    for i in range(left-sum(size)): size[i % n] += 1
    assert sum(size)+sum(base) == tokens and min(size) > 0
    for r, k in zip(out, size): r["solution"] = ("Step. "*(k//6+1))[:k]
    return out


def questions(task, split, n):
    rng = random.Random(task+split)
    gold = lambda: str(rng.randint(2, 900)) if task == "gsm8k" or rng.random() < .6 else rf"\frac{{{rng.randint(1, 50)*2+1}}}{{{2**rng.randint(1, 6)}}}"
    return [dict(id=f"{task}/{split}/{i:04d}", problem=f"Question {i} of the {task} {split} set. " + "Find the value. "*rng.randint(3, 20), gold=gold()) for i in range(n)]


def build(world, checkout, repo, release, audit, verdict):
    world.mkdir(); o, w = world/"origin.git", world/"work"
    GIT("init", "-q", "--bare", o); common = Path(GIT("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=repo))
    (o/"objects/info/alternates").write_text(str(common/"objects")+"\n"); shallow = common/"shallow"          # a shallow source clone stays shallow
    if shallow.is_file(): shutil.copy(shallow, o/"shallow")
    GIT("update-ref", "refs/heads/"+CODE, release, cwd=o); GIT("update-ref", "refs/heads/"+AUDIT, audit, cwd=o)
    subprocess.run(["cp", "-al", str(checkout), str(w)], check=True); (w/".git").unlink()
    GIT("init", "-q", "-b", CODE, w); (w/".git/objects/info/alternates").write_text(str(common/"objects")+"\n")
    if shallow.is_file(): shutil.copy(shallow, w/".git/shallow")
    GIT("remote", "add", "origin", o, cwd=w); GIT("fetch", "-q", "origin", cwd=w); GIT("update-ref", "refs/heads/"+CODE, release, cwd=w); GIT("read-tree", "HEAD", cwd=w)
    for k, v in (("user.name", "stand-in"), ("user.email", "stand-in@example.org")): GIT("config", k, v, cwd=w)
    shutil.copy(verdict, world/"VERDICT.json"); (world/"cloud").mkdir()


def fill(world):
    """Runs inside WORLD/work with the packet importable."""
    from operations.p012 import a11_addendum15_registry as r
    from operations.p012.a11_addendum15_registry import a
    from zipfile import ZipFile
    tok, names = Tokenizer(), {}
    def put(spec, data):
        p = Path(spec["path"]); p.parent.mkdir(parents=True, exist_ok=True); p.unlink(missing_ok=True)       # break the hard link first
        p.write_text("".join(json.dumps(x)+"\n" for x in data)); names[a.sha256_file(p)] = spec["sha256"]
    for j in r.plan().values():
        if j["stage"] == 3 and j["cell"] != "L": continue
        parent = r.parent(j)
        with ZipFile(a.reference(parent)) as z: train, ev = (json.loads(z.read(s+"/REQUEST.json")) for s in ("training", "evaluation"))
        spec = a.t.request("T1", "long", "R", 17)["dataset"] if parent["block"] == "T1" else train["dataset"]
        d = r.template(j)["dose"]; kind = j["kind"] + "-" + j["task"] + ("-P" if j["cell"] == "P" else "-L")
        put(spec, rows(kind, d["distinct_rows"], r.template(j)["forecast_tokens"]["train"]//d["epochs"], tok))
        put(ev["evaluation"], questions(j["task"], "test", r.N[j["task"]]))
        h = a.t.read(a.c1.DATA)["tasks"][j["task"]]["holdout500"]
        put(dict(path=str(PRIV/f"a11/addendum9/data/{j['task']}/holdout500.jsonl"), sha256=h["sha256"]), questions(j["task"], "holdout", 500))
    (world/"names.json").write_text(json.dumps(names))
    from operations.p012 import a11_addendum11_ledger as L, a11_addendum13 as t6
    L.ROOT.mkdir(parents=True, exist_ok=True)
    page = "<table>" + "".join(f"<tr><td>{m}</td><td>${p}</td><td>${float(p)/10:.3f}</td><td>${s}</td><td>${t}</td></tr>" for m, (p, s, t) in L.RATES.items()) + "</table>"
    (L.ROOT/f"tinker-prices-{L.now():%Y%m%d}.html").write_text(page)
    with patched(world, 0):
        for n, cost in zip(t6.NAMES, ("2.94", "3.02")):
            assert L.reserve(t6.key(n), "3.7083430"); L.settle(t6.key(n), cost)
            (t6.OUT/n).mkdir(parents=True); (t6.OUT/n/"RESULT.json").write_text(json.dumps(dict(uncached_upper_usd=cost)))


# ---------------------------------------------------------------- planted results
def plant(j, lr, split):
    """Number of right answers of a run, chosen to sit on or next to the packet's thresholds."""
    from operations.p012 import a11_addendum15_registry as r
    low, key = lr == r.LOW, (j["task"], j["cell"])
    if split == "holdout":
        best = max(x["correct"] for x in r.prior_counts(*key)[1])
        return best+{("gsm8k", "R"): 0, ("math", "R"): 9, ("gsm8k", "P"): -1, ("math", "P"): -5}[key]          # tie, win, lose, lose
    if j["kind"] == "long": return 4026+200                                                                   # exactly +4.00
    if j["seed"] == 17: return {("gsm8k", "R"): 1116+40, ("math", "R"): 2947+199, ("gsm8k", "P"): 1116+66, ("math", "P"): 2947+99}[key]  # +3.03, +3.98, +1.97, -2.00
    return {("gsm8k", "R"): 1160, ("math", "R"): 3151, ("gsm8k", "P"): 1210, ("math", "P"): 3200, ("gsm8k", "L"): 1181, ("math", "L"): 3190}[key]


class Done:
    def __init__(self, f): self.f = f
    def result(self): return self.f()


class Dump(dict):
    __getattr__ = dict.__getitem__
    def model_dump(self, mode): return dict(self)


def service(world, kill):
    import tinker
    class Trainer:
        def __init__(self, name, k): self.name, self.k, self.lrs, self.batches = name, k, [], []
        def get_info(self): return Dump(model="stand-in")
        def forward_backward(self, batch, loss_fn):
            assert loss_fn == "cross_entropy" and len(batch) == 8 and abs(sum(sum(b.loss_fn_inputs["weights"].data) for b in batch)-1) < 1e-4
            i = len(self.batches)+1; self.batches.append([hash(tuple(b.model_input.to_ints())) for b in batch])
            if i == kill: os._exit(9)
            v = (2 if i < 900 else .16 if "gsm8k" in self.name else .11)+.05*math.sin(i)
            out = Dump(metrics={}, loss_fn_outputs=[dict(logprobs=tinker.TensorData(data=[-v]*b.model_input.length, dtype="float32", shape=[b.model_input.length])) for b in batch])
            return Done(lambda: out)
        def optim_step(self, p):
            assert (p.beta1, p.beta2, p.eps, p.weight_decay, p.grad_clip_norm) == (.9, .999, 1e-8, 0, 1.0); self.lrs.append(p.learning_rate)
            return Done(lambda: Dump(metrics={}))
        def save_state(self, name, ttl_seconds): return Done(lambda: Dump(path=f"tinker://{self.name}/weights/{name}"))
        def save_weights_for_sampler(self, name, ttl_seconds):
            (world/"cloud"/(self.name+".json")).write_text(json.dumps(dict(self.k, lrs=self.lrs, first_batch=self.batches[0], updates=len(self.batches))))
            return Done(lambda: Dump(path=f"tinker://{self.name}/sampler_weights/{name}"))

    class Sampler:
        def __init__(self, path):
            from operations.p012 import a11_addendum15_registry as r
            self.model_path = path; run = path.split("/")[2]; cloud = json.loads((world/"cloud"/(run+".json")).read_text()); self.j = r.job(run); lr = cloud["lrs"][0]
            self.q, self.tok = {}, Tokenizer(); size = r.N[self.j["task"]]
            for split, n in (("test", size), ("holdout", 500)):
                if split == "holdout" and self.j["stage"] != 1: continue
                order = list(range(n)); random.Random(run+split).shuffle(order); right = set(order[:plant(self.j, lr, split)])
                for i, x in enumerate(questions(self.j["task"], split, n)): self.q[x["problem"]] = (i, x["gold"], i in right)
        def sample(self, prompt, num_samples, sampling_params):
            p = sampling_params; assert (num_samples, p.max_tokens, p.temperature, p.top_p, p.top_k, p.stop) == (1, 4096, 0, 1, -1, [IM1])
            text = self.tok.decode(prompt.to_ints()); body = text.split("\\boxed{}.\n\n")[1].split("<|im_end|>")[0]; i, gold, right = self.q[body]; assert p.seed == self.j["seed"]+i
            rng = random.Random(f"{self.j['run_id']}{body}"); n = rng.randint(100, 220) if self.j["task"] == "gsm8k" else rng.randint(900, 1700) if self.j["kind"] == "long" else rng.randint(250, 650)
            if not right and rng.random() < .02: ids, stop = self.tok.encode(("again "*700)[:4096]), "length"
            else: ids, stop = self.tok.encode(("so "*n)[:n]+r"\boxed{"+(gold if right else "0")+"}")+[IM1], "stop"
            return Done(lambda: Dump(prompt_cache_hit_tokens=0, sequences=[Dump(tokens=ids, stop_reason=stop, sequence_id="s")]))

    class Client:
        def __init__(self, display_name): self.name = display_name
        def create_lora_training_client(self, **k):
            assert (k["base_model"], k["rank"], k["train_mlp"], k["train_attn"], k["train_unembed"]) == ("Qwen/Qwen3.5-4B", 32, True, True, True)
            return Done(lambda: Trainer(self.name, dict(seed=k["seed"])))
        def create_sampling_client(self, model_path): return Done(lambda: Sampler(model_path))
        def close(self, status): return Done(lambda: None)
    return Client


# ---------------------------------------------------------------- one launch
def patched(world, start, kill=0, t6_ready=True):
    from contextlib import ExitStack
    from decimal import Decimal as D
    from unittest.mock import patch
    import tinker
    from experiments.p012 import evaluation
    from operations.p012 import a11_addendum11_ledger as L, a11_addendum15 as x
    from operations.p012.a11_addendum15_registry import a
    names = json.loads((world/"names.json").read_text()); real = evaluation.sha256_file
    def load(request):
        if request["learning_rate"] != a.ORIGINAL[a.M4]: raise ValueError("Cookbook learning rate changed")
        tok = Tokenizer(); return tok, Renderer(tok)
    s = ExitStack()
    for m in (a, a.old, a.scoring, a.t): s.enter_context(patch.object(m, "sha256_file", lambda p: names.get(real(p), real(p))))
    s.enter_context(patch.object(a.old, "load_renderer", load)); s.enter_context(patch.object(tinker, "ServiceClient", service(world, kill)))
    s.enter_context(patch.object(L, "t0", lambda: (D(str(round(start-5.96, 6))) if start else D(0), D(0))))
    if t6_ready: s.enter_context(patch.object(x, "prior_t6", lambda: {n: "c"*40 for n in x.t6.NAMES}))
    return s


def launch(world, action, release, run=None, start=START, kill=0, t6_ready=True, wait=True):
    p = subprocess.Popen([sys.executable, "-W", "ignore", "-B", os.path.abspath(__file__), "one", str(world), action, release, run or "-", str(start), str(kill), str(int(t6_ready))],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=world/"work")
    return finish(p) if wait else p


def finish(p):
    out, err = p.communicate(); last = (out.strip().splitlines() or [""])[-1]
    return dict(exit=p.returncode, **(dict(value=json.loads(last)) if p.returncode == 0 else dict(error=(err.strip().splitlines() or [""])[-1][:200])))


def publish(world, *paths):
    w = world/"work"; GIT("add", "-f", "--", *paths, cwd=w); GIT("commit", "-q", "-m", "stand-in results", cwd=w); GIT("push", "-q", "origin", "HEAD:"+CODE, cwd=w); GIT("fetch", "-q", "origin", cwd=w)


def accept(world, release):
    """Puts the verdict on the stand-in audit branch, alone in its commit."""
    o = world/"origin.git"; env = dict(os.environ, GIT_INDEX_FILE=str(world/"index"), GIT_AUTHOR_NAME="s", GIT_AUTHOR_EMAIL="s@example.org", GIT_COMMITTER_NAME="s", GIT_COMMITTER_EMAIL="s@example.org")
    tip = GIT("rev-parse", AUDIT, cwd=o); GIT("read-tree", tip, cwd=o, env=env); blob = GIT("hash-object", "-w", world/"VERDICT.json", cwd=o)
    GIT("update-index", "--add", "--cacheinfo", f"100644,{blob},audit/claude/20261226k/VERDICT_ADDENDUM15.json", cwd=o, env=env)
    new = GIT("commit-tree", GIT("write-tree", cwd=o, env=env), "-p", tip, "-m", "verdict", cwd=o, env=env); GIT("update-ref", "refs/heads/"+AUDIT, new, cwd=o)


def ledger(world):
    import sqlite3
    db = sqlite3.connect(world/"work"/PRIV/"a11/addendum11/admissions.sqlite"); return {k: (h, p, b, q) for k, h, p, b, q in db.execute("SELECT id,held,paid,prior_paid,prior_reserved FROM jobs")}


def copy(world, name):
    new = world.parent/(world.name+"_"+name); new.mkdir()
    subprocess.run(["cp", "-al", str(world/"work"), str(new/"work")], check=True)
    for k in (PRIV/"a11/addendum11", ".git"): shutil.rmtree(new/"work"/k); shutil.copytree(world/"work"/k, new/"work"/k)
    shutil.copytree(world/"origin.git", new/"origin.git"); shutil.copytree(world/"cloud", new/"cloud")
    for k in ("names.json", "VERDICT.json"): shutil.copy(world/k, new/k)
    GIT("remote", "set-url", "origin", new/"origin.git", cwd=new/"work"); return new


def everything(world, release, output):
    from operations.p012 import a11_addendum15_registry as r
    names = list(r.plan()); one, two, three = names[:4], names[4], names[5:]; log = {}; t = time.time()
    def note(k, v): log[k] = v; Path(output).write_text(json.dumps(log, indent=1)+"\n"); print(f"{time.time()-t:6.0f} s", k, json.dumps(v)[:400], flush=True)
    def done(n):
        note(n, launch(world, "run", release, n)); assert (world/"work"/OUT/n).is_dir(), n+" did not run"; publish(world, OUT/n)
    note("without a review", launch(world, "run", release, one[0])); accept(world, release)
    note("before the T6 results", launch(world, "run", release, one[0], t6_ready=False))
    note("second before first", launch(world, "run", release, one[1])); note("seed 29 before step 1", launch(world, "run", release, three[0]))
    running = {}
    for n in one:
        running[n] = launch(world, "run", release, n, wait=False)
        while n not in ledger(world) and running[n].poll() is None: time.sleep(.5)
    note("step 1 in parallel", {n: finish(p) for n, p in running.items()}); note("ledger after step 1", ledger(world))
    note("long run before step 1 is published", launch(world, "run", release, two)); note("choice before step 1 is published", launch(world, "select", release))
    publish(world, *(OUT/n for n in one)); note("choice", launch(world, "select", release))
    note("same run twice", launch(world, "run", release, one[0]))
    broken = copy(world, "broken"); note("killed at update 500", launch(broken, "run", release, two, kill=500)); note("its hold", ledger(broken).get(two))
    note("same run again after the kill", launch(broken, "run", release, two)); note("next run after the kill", launch(broken, "run", release, three[0]))
    for n in [two, *three[:4]]:
        done(n)
    short = copy(world, "short"); extra = START+280-2.0-sum(float(p) for k, (h, p, *_) in ledger(world).items())-(START-5.96)    # leaves 2.00 USD: too little for P, enough for L
    note("no room for P", launch(short, "run", release, three[4], start=extra)); publish(short, OUT/"exclusions")
    note("L still fits", launch(short, "run", release, three[5], start=extra)); publish(short, OUT/three[5])
    note("analysis without that P", launch(short, "analyze", release, start=extra)); shutil.copy(short/"work"/OUT/"analysis/ANALYSIS.json", Path(output).with_name("ANALYSIS_SHORT.json"))
    for n in three[4:]: done(n)
    note("replays", {n: launch(world, "replay", release, n)["exit"] for n in (one[0], two, three[5])}); note("ledger", ledger(world))
    note("analysis", launch(world, "analyze", release)); note("again", launch(world, "analyze", release)["exit"])


if __name__ == "__main__":
    do, world, *rest = sys.argv[1:]; world = Path(world).resolve()
    if do == "build":
        build(world, *rest)
    else:
        sys.path[:0] = [os.getcwd()]
        if do == "fill": fill(world)
        if do == "all": everything(world, *rest)
        if do == "one":
            action, release, run, start, kill, ready = rest; os.umask(0o077)
            from operations.p012 import a11_addendum15 as x
            with patched(world, float(start), int(kill), ready == "1"):
                print("\n"+json.dumps(x.main(action, release, None if run == "-" else run)), flush=True)
