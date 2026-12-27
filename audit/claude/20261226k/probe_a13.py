"""Packet for the two low-rate short P runs, against a stand-in service.   cd CHECKOUT && python -B probe_a13.py OUTPUT.json

Synthetic questions, the packet's own admission, training, evaluation, settlement, replay and cell check, the real SQLite
ledger in a temporary folder.  Every launch is a separate process, so a kill (os._exit) leaves everything as a crash would.
"""
import json, os, random, subprocess, sys
from contextlib import ExitStack
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path[:0] = ["."]
from operations.p012 import a11_addendum13 as a
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_fit as base

io, rt, NEW = a.reviewed.io, a.rt, "a"*40
done = lambda f: NS(result=f)


class Service:
    """Losses depend on the seed and on every past update, so a wrong resume would show."""
    def __init__(self, folder, kill):
        self.file, self.kill, self.k, self.answers = folder/"cloud.json", kill, 0, 0
        self.c = json.loads(self.file.read_text()) if self.file.is_file() else dict(updates=0, samples=0, rates=[])
    def save(self): self.file.write_text(json.dumps(self.c))
    def die(self): self.save(); os._exit(9)
    def create_lora_training_client(self, seed, **k):
        self.x, self.m, self.k = seed/100, 0., 0
        return done(lambda: self)
    def forward_backward(self, batch, loss_fn):
        self.k += 1; self.c["updates"] += 1
        if self.kill == f"forward {self.k}": self.die()
        self.g = sum(sum(b.model_input.to_ints()) for b in batch) % 97/97
        out = NS(loss_fn_outputs=[dict(logprobs=NS(data=[-abs(self.x)]*b.model_input.length)) for b in batch])
        return done(lambda: out)
    def optim_step(self, p):
        if self.k in (1, 512, 1024): self.c["rates"].append(p.learning_rate)
        self.m = .9*self.m+.1*self.g; self.x += p.learning_rate*100*self.m
        return done(lambda: None)
    def save_weights_for_sampler(self, name, ttl_seconds): return done(lambda: NS(path="tinker://run/sampler_weights/"+name))
    def create_sampling_client(self, **k): return done(lambda: self)
    def sample(self, prompt, num_samples, sampling_params):
        self.c["samples"] += 1; seed = sampling_params.seed
        def answer():
            self.answers += 1
            if self.kill == f"answer {self.answers}": self.die()
            n = random.Random(seed).randint(1, 9) if "long" not in self.kill else 9000
            return NS(sequences=[NS(tokens=[200001, 200004]+[42]*n+[200010, 200006], sequence_id="s", stop_reason="stop")])
        return done(answer)


def inputs():
    rng = random.Random(1)
    ex = [dict(prefix=2, ids=[rng.randint(10, 9999), 12, 200001, 200004]+[rng.randint(10, 9999) for _ in range(rng.randint(1, 5))]+[200010, 200006]) for _ in range(4096)]
    seq, pre = sum(len(e["ids"]) for e in ex), sum(e["prefix"] for e in ex)
    tests = [dict(seed=20261225+i, uid=str(i), gold="2", prompt=[11, i+12]) for i in range(1000)]
    cards = [dict(uid=t["uid"], seed=t["seed"], prefill=2, prefix_sha256=d.fingerprint(t["prompt"])) for t in tests]
    p = d.parameters(0); p.pop("seed")
    parents = {}
    for s in (17, 29):
        name = f"t3_concise_p_s{s}"
        spec = dict(id=name, n=4096, epochs=2, arm="P", expected_steps=1024, seed=s, data_key="concise_4096", phase="T3", optional=False, solution_type="concise")
        tr, ev = d.cost("student", train=seq*2), d.cost("student", 2000, 1000*d.LIMIT)
        parents[name] = dict(id=name, student=d.STUDENT, sampling=p, spec=spec, questions=1000, samples_per_question=1, prefill_upper=2000, sampling_upper_usd=str(ev),
            forecast_usd=str(tr+ev), reservation_usd=str(tr+ev), training=dict(dataset_sha256=d.fingerprint(ex), order_sha256=d.fingerprint(base.order(spec)), train_upper_usd=str(tr),
            sequence_tokens=seq*2, input_tokens=(seq-4096)*2, target_tokens=(seq-pre)*2, optimizer=dict(lr=4.725e-4, batch_size=8)))
    tok = NS(decode=lambda ids: r"\boxed{2}" if 42 in ids else "", is_special_token=lambda t: t >= 200000)
    jobs = {n: a.lower(parents[n.replace("t6_", "t3_")], s) for n, s in zip(a.NAMES, (17, 29))}
    roster = dict(concise_4096=[dict(uid=str(i), tokens=len(e["ids"]), supervised_tokens=len(e["ids"])-e["prefix"]) for i, e in enumerate(ex)])
    return parents, jobs, roster, cards, dict(data=dict(concise_4096=ex), tests=tests, evaluation=dict(questions=cards), fmt=NS(student=NS(tokenizer=tok)))


def worker(folder, name, mode, kill, start):
    parents, jobs, roster, cards, bundle = inputs(); L = io.ledger
    now = datetime(2026, 12, 26, 18, tzinfo=L.PST)
    rates = {io.STUDENT: io.PRICES["student"], io.TEACHER: io.PRICES["teacher"]}
    quote = dict(day="20261226", sha256="0"*64, rates={k: {m: str(c) for m, c in v.items()} for k, v in rates.items()})
    review = dict(revision="b"*40, path="audit/claude/test/VERDICT_ADDENDUM13.json", sha256="c"*64)
    with ExitStack() as s:
        for module, key, value in ((io, "WORK", folder/"jobs"), (io, "BASE", folder), (L, "ROOT", folder), (a.reviewed.v2, "PRIVATE", folder/"lock"), (a, "OUT", folder/"out")):
            s.enter_context(patch.object(module, key, value))
        for module, key, value in ((L, "now", now), (io.pilot, "now", now), (L, "t0", (D(start), D(0))), (L, "price_record", quote), (a.c, "approval", review)):
            s.enter_context(patch.object(module, key, return_value=value))
        s.enter_context(patch.object(rt.runner, "plans", side_effect=lambda b: json.loads(json.dumps(parents))))
        (folder/"jobs").mkdir(exist_ok=True)
        req = jobs[name]; g = a.gate(name, NEW, req); live = mode != "replay"; service = Service(folder, kill)
        s.enter_context(patch.object(io.pilot, "connect", **(dict(return_value=service) if live else dict(side_effect=AssertionError("replay connected")))))
        if kill == "before settlement":
            s.enter_context(patch.object(a.account, "settle", side_effect=lambda *x, **k: service.die()))
        files = a.execute_fit(bundle, req, jobs, NEW, live=live, recover=mode == "recover", g=g if live else None)
        if live:
            service.save()
            for k, v in {**files, "GATE.json": a.encode(g)}.items():
                (folder/"out"/name).mkdir(parents=True, exist_ok=True); (folder/"out"/name/k).write_bytes(v)
        stats, _ = a.cell(name, (jobs, roster, cards, {}), NEW, published=False)
        z, x = json.loads(files["RESULT.json"]), a.account.snapshot(a.CAP)
        print(json.dumps(dict(result=d.fingerprint(z["trace_sha256"]+z["observations_sha256"]), all=d.fingerprint([k+str(v) for k, v in sorted(files.items())]), correct=stats["correct"],
                              interruptions=json.loads(files["RECOVERY.json"])["count"], total=z["total_including_interruptions_uncached_upper_usd"], extensions=len(z["admission"]["extensions"]),
                              settled_plus_held=float(D(x["uncached_completed_and_t0_usd"])+D(x["reserved_usd"])), ledger_rows=len(x["jobs"]), open=x["reserved_usd"], cloud=service.c)))


def launch(folder, name, mode, kill="none", start="239.662012521", wait=True):
    p = subprocess.Popen([sys.executable, "-W", "ignore", "-B", __file__, "--worker", str(folder), name, mode, kill, start], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return p if not wait else finish(p)


def finish(p):
    out, err = p.communicate()
    return dict(exit=p.returncode, **(json.loads(out.splitlines()[-1]) if p.returncode == 0 else dict(error=(err.strip().splitlines() or [""])[-1][:130])))


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(Path(sys.argv[2]), *sys.argv[3:]); sys.exit()
    p17, p29 = a.NAMES; out = {}
    with TemporaryDirectory() as t:
        f = Path(t); out["second before first is refused"] = launch(f, p29, "continue")
    with TemporaryDirectory() as t:                                             # both at once, the second starts as soon as the first is admitted
        f = Path(t); x = launch(f, p17, "continue", wait=False)
        while not (f/"jobs"/(p17+".sqlite")).is_file() and x.poll() is None: pass
        import time; time.sleep(4)
        y = launch(f, p29, "continue", wait=False); out["in parallel"] = {p17: finish(x), p29: finish(y)}
        out["replay"] = {n: launch(f, n, "replay") for n in a.NAMES}
        out["third launch is refused"] = launch(f, p17, "continue")
    with TemporaryDirectory() as t:
        f = Path(t); out["killed in training, in a wave, before settlement"] = [launch(f, p17, "continue", "forward 700"), launch(f, p17, "continue"), launch(f, p17, "recover", "answer 500"),
                                                                             launch(f, p17, "recover", "before settlement"), launch(f, p17, "continue"), launch(f, p17, "replay")]
    with TemporaryDirectory() as t:
        out["long answers need extra cover"] = launch(Path(t), p17, "continue", "long")
    with TemporaryDirectory() as t:
        out["no room under 280"] = launch(Path(t), p17, "continue", start="279.9"); out["exclusion written"] = [q.name for q in Path(t).glob("out/exclusions/*")]
    ref = out["in parallel"][p17]; k = out["killed in training, in a wave, before settlement"]
    out["checks"] = dict(replay_identical=all(out["replay"][n]["all"] == out["in parallel"][n]["all"] for n in a.NAMES), same_result_after_kills=k[4].get("result") == ref["result"] == k[5].get("result"),
                         rates_sent=ref["cloud"]["rates"], refused=out["second before first is refused"]["exit"] != 0 and out["third launch is refused"]["exit"] != 0)
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
