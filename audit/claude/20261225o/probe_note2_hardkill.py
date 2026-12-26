"""Processes that die without cleaning up (os._exit), with a real SQLite ledger.  Target d17cb6e6f.

    cd CHECKOUT && python -B probe_a12_hardkill.py OUTPUT.json
Every launch is its own process. The stand-in service keeps training states in a file, so a wrong restore changes
every later loss. No credentials, no network, temporary folders only.
"""
from contextlib import ExitStack
from datetime import datetime
from decimal import Decimal as D
import json
import os
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path[:0] = ["."]
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_fit as base
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12_fit as fit
from operations.p012 import a11_addendum12_note2_io as backend
from operations.p012 import a11_addendum12_note2_runtime as rt

NEW, NAME = "a"*40, "t6_concise_r_s17"
done = lambda f: NS(result=f)


def die():
    os._exit(9)


class Service:
    def __init__(self, folder, kill):
        self.file, self.kill = folder/"cloud.json", kill
        self.c = json.loads(self.file.read_text()) if self.file.is_file() else dict(states={}, runs=0, samples=0, updates=0)
        self.x = self.m = 0.
        self.k = self.n = self.answers = 0
    def save(self):
        self.file.write_text(json.dumps(self.c))
    def create_lora_training_client(self, seed, **k):
        self.x, self.m, self.k = seed/100, 0., 0
        self.c["runs"] += 1; self.save()
        return done(lambda: self)
    def create_training_client_from_state_with_optimizer(self, path):
        self.x, self.m, self.k = self.c["states"][path]
        self.c["runs"] += 1; self.save()
        return done(lambda: self)
    def forward_backward(self, batch, loss_fn):
        self.k += 1
        self.c["updates"] += 1
        if self.kill == f"forward {self.k}":
            self.save(); die()
        self.g = sum(sum(b.model_input.to_ints()) for b in batch) % 97 / 97
        out = NS(loss_fn_outputs=[dict(logprobs=NS(data=[-abs(self.x)]*b.model_input.length)) for b in batch])
        return done(lambda: out)
    def optim_step(self, p):
        self.m = .9*self.m+.1*self.g
        self.x += p.learning_rate*100*self.m
        return done(lambda: None)
    def save_state(self, name, ttl_seconds):
        if self.kill == f"state {self.k}":
            self.save(); die()
        path = f"tinker://run{self.c['runs']}/weights/{name}"
        self.c["states"][path] = (self.x, self.m, self.k); self.save()
        return done(lambda: NS(path=path))
    def save_weights_for_sampler(self, name, ttl_seconds):
        self.save()
        return done(lambda: NS(path=f"tinker://run{self.c['runs']}/sampler_weights/{name}"))
    def create_sampling_client(self, **k):
        return done(lambda: self)
    def sample(self, prompt, num_samples, sampling_params):
        self.c["samples"] += 1
        seed = sampling_params.seed
        def answer():
            self.answers += 1
            if self.kill == f"answer {self.answers}":
                self.save(); die()
            n = random.Random(seed).randint(1, 9)
            return NS(sequences=[NS(tokens=[200001, 200004]+[42]*n+[200010, 200006], sequence_id="s", stop_reason="stop")])
        return done(answer)


def cell():
    rng = random.Random(1)
    ex = [dict(prefix=2, ids=[rng.randint(10, 9999), 12, 200001, 200004]+[rng.randint(10, 9999) for _ in range(rng.randint(1, 5))]+[200010, 200006]) for _ in range(512)]
    spec = dict(id=NAME, n=512, epochs=16, arm="R", expected_steps=1024, seed=17, data_key="x")
    seq, pre = sum(len(e["ids"]) for e in ex), sum(e["prefix"] for e in ex)
    tests = [dict(seed=20261225+i, uid=str(i), gold="2", prompt=[11, i+12]) for i in range(1000)]
    cards = [dict(uid=t["uid"], seed=t["seed"], prefill=2, prefix_sha256=d.fingerprint(t["prompt"])) for t in tests]
    p = d.parameters(0); p.pop("seed")
    tr, ev = d.cost("student", train=seq*16), d.cost("student", 2000, 1000*d.LIMIT)
    train = dict(dataset_sha256=d.fingerprint(ex), order_sha256=d.fingerprint(base.order(spec)), train_upper_usd=str(tr), sequence_tokens=seq*16,
                 input_tokens=(seq-512)*16, target_tokens=(seq-pre)*16, optimizer=dict(lr=fit.LOW_RATE))
    req = dict(id=NAME, student=d.STUDENT, sampling=p, spec=spec, training=train, questions=1000, samples_per_question=1, prefill_upper=2000,
               sampling_upper_usd=str(ev), forecast_usd=str(tr+ev), reservation_usd=str(tr+ev))
    tok = NS(decode=lambda ids: r"\boxed{2}" if 42 in ids else "", is_special_token=lambda t: t >= 200000)
    return req, dict(data=dict(x=ex), tests=tests, evaluation=dict(questions=cards), fmt=NS(student=NS(tokenizer=tok)))


def world(folder):
    """The real ledger and journal code, in a temporary folder and with a fixed price sheet."""
    s, L = ExitStack(), io.ledger
    now = datetime(2026, 12, 26, 9, tzinfo=L.PST)
    rates = {io.STUDENT: io.PRICES["student"], io.TEACHER: io.PRICES["teacher"]}
    quote = dict(day="20261226", sha256="0"*64, rates={k: {m: str(c) for m, c in v.items()} for k, v in rates.items()})
    for module, key, value in ((io, "WORK", folder/"jobs"), (io, "BASE", folder), (L, "ROOT", folder)):
        s.enter_context(patch.object(module, key, value))
    for module, key, value in ((L, "now", now), (io.pilot, "now", now), (L, "t0", (D(279), D(0))), (L, "price_record", quote)):
        s.enter_context(patch.object(module, key, return_value=value))
    return s


def worker(folder, mode, kill):
    req, bundle = cell()
    plan, key = dict(request=req, execution_commit=NEW), "a11_11_"+NAME
    with world(folder) as s:
        live = mode != "replay"
        service = Service(folder, kill)
        s.enter_context(patch.object(io.pilot, "connect", **(dict(return_value=service) if live else dict(side_effect=AssertionError("replay connected")))))
        if kill == "copying":
            real = Path.replace
            s.enter_context(patch.object(Path, "replace", lambda self, target: die() if ".resumed" in str(target) else real(self, target)))
        if kill == "copied":
            s.enter_context(patch.object(rt.fit, "train", side_effect=lambda *a, **k: die()))

        def admit():
            if key not in {k for k, _, _ in rt.account.snapshot(D(288))["jobs"]}:
                rt.account.reserve(*rt.plan.bounds(req),D(288),d.fingerprint(req))
        with backend.journal(NAME, plan, bundle, cap=D(288), live=live, recover=mode == "recover", admit=admit if live else None) as j:
            result, trace, rows, info = rt.compute(j, req, bundle, NEW, NEW, cap=D(288), engine=rt.lower_compute)
        if kill == "before settlement":
            service.save(); die()
        result["admission"] = rt.account.settle(req, D(result["uncached_upper_usd"]), live,D(288))
        if live:
            service.save()
        jobs = rt.account.snapshot(D(288))
        print(json.dumps(dict(result=d.fingerprint(result), trace=d.fingerprint(trace), rows=d.fingerprint(rows), count=info["count"],
                              resumed=[x["details"].get("resume_step") for x in info["interruptions"]],
                              lost=[len(x["details"]["missing_samples"]) for x in info["interruptions"]],
                              total=result["total_including_interruptions_uncached_upper_usd"], open_holds=jobs["reserved_usd"],
                              ledger=str(sum(D(p) for _, _, p in jobs["jobs"])), entries=len(jobs["jobs"]), cloud=[service.c["updates"], service.c["samples"]])))


def scenario(*launches):
    log = []
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for mode, kill in launches:
            p = subprocess.run([sys.executable, "-W", "ignore", "-B", __file__, "--worker", tmp, mode, kill], capture_output=True, text=True)
            leftover = sorted(x.name for x in (folder/"jobs").glob("*") if x.name.endswith(("-wal", ".tmp")))
            log.append(f"{mode} ({kill}): exit {p.returncode}" + (f", left behind {len(leftover)} file(s)" if p.returncode and leftover else "") +
                       ("" if p.returncode in (0, 9) else " "+p.stderr.strip().splitlines()[-1][:120]))
        if p.returncode:
            return dict(launches=log, completed=False)
        out = json.loads(p.stdout.splitlines()[-1])
        again = subprocess.run([sys.executable, "-W", "ignore", "-B", __file__, "--worker", tmp, "replay", "none"], capture_output=True, text=True)
        same = again.returncode == 0 and json.loads(again.stdout.splitlines()[-1])["result"] == out["result"]
        copies = len(list((folder/"jobs").glob("*.resumed*.sqlite")))
        return dict(launches=log, completed=True, offline_replay_same=same, copies=copies, **out)


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(Path(sys.argv[2]), sys.argv[3], sys.argv[4])
        sys.exit()
    R, C, none = "recover", "continue", "none"
    ref = scenario((C, none))
    cases = dict(
        killed_in_training_at_900=((C, "forward 900"), (R, none)),
        killed_while_saving_state_512=((C, "state 512"), (R, none)),
        killed_with_half_a_wave_answered=((C, "answer 100"), (R, none)),
        killed_in_training_then_in_a_wave=((C, "forward 900"), (R, "answer 100"), (R, none)),
        killed_while_copying_the_journal=((C, "forward 900"), (R, "copying"), (R, none)),
        killed_right_after_the_copy=((C, "forward 900"), (R, "copied"), (C, none)),
        killed_before_settlement=((C, "before settlement"), (C, none)),
        recovered_then_killed_before_settlement=((C, "answer 100"), (R, "before settlement"), (C, none)))
    out = dict(uninterrupted=ref)
    for name, launches in cases.items():
        x = scenario(*launches)
        if x["completed"]:
            x["same_losses"], x["same_answers"] = x["trace"] == ref["trace"], x["rows"] == ref["rows"]
            x["ledger_matches_report"] = D(x["ledger"]) == D(x["total"]) and D(x["open_holds"]) == 0
        out[name] = x
    for x in out.values():
        for k in ("trace", "rows", "result"):
            x.pop(k, None)
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(out, indent=1))
