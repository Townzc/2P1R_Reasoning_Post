"""Extra interruption cases for the T3 recovery patch (target 57bdbd7c5). Local service double only.

    cd CHECKOUT && python -B probe_a11_t3_recovery.py OUTPUT.json
The double keeps a real optimizer-like state, so a wrong restore changes every later loss.
"""
from contextlib import ExitStack, closing, redirect_stdout
from decimal import Decimal as D
from io import StringIO
import json
from pathlib import Path
import random
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path[:0] = ["."]
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_fit as base
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_t3_resume as r

NEW = "a"*40
done = lambda x: NS(result=lambda: x)


class Cloud:
    """States outlive a client. Losses depend on every previous batch and learning rate."""
    def __init__(self):
        self.states, self.runs = {}, 0


class Client:
    def __init__(self, cloud, **fail):
        self.c, self.fail, self.x, self.m, self.k, self.samples = cloud, fail, 0., 0., 0, 0
        self.first_step, self.seeds = None, []
    def create_lora_training_client(self, seed, **k):
        self.x, self.m, self.k = seed/100, 0., 0
        self.c.runs += 1
        return done(self)
    def create_training_client_from_state_with_optimizer(self, path):
        self.x, self.m, self.k = self.c.states[path]
        self.c.runs += 1
        return done(self)
    def forward_backward(self, batch, loss_fn):
        self.k += 1
        self.first_step = self.first_step or self.k
        if self.fail.get("forward") == self.k:
            raise ConnectionError("forward")
        self.g = sum(sum(b.model_input.to_ints()) for b in batch) % 97 / 97
        return done(NS(loss_fn_outputs=[dict(logprobs=NS(data=[-abs(self.x)]*b.model_input.length)) for b in batch]))
    def optim_step(self, p):
        if self.fail.get("optimizer") == self.k:
            raise ConnectionError("optimizer")
        self.m = .9*self.m+.1*self.g
        self.x += p.learning_rate*100*self.m
        return done(None)
    def save_state(self, name, ttl_seconds):
        if self.fail.get("save") == self.k:
            raise ConnectionError("save")
        path = f"tinker://run{self.c.runs}/weights/{name}"
        assert path not in self.c.states
        self.c.states[path] = (self.x, self.m, self.k)
        return done(NS(path=path))
    def save_weights_for_sampler(self, name, ttl_seconds):
        if self.fail.get("final"):
            raise ConnectionError("final")
        return done(NS(path=f"tinker://run{self.c.runs}/sampler_weights/{name}"))
    def create_sampling_client(self, **k):
        return done(self)
    def sample(self, prompt, num_samples, sampling_params):
        self.samples += 1
        self.seeds.append(sampling_params.seed)
        if self.samples in self.fail.get("sample", ()):
            raise ConnectionError("sample")
        n = random.Random(sampling_params.seed).randint(1, 9)
        return done(NS(sequences=[NS(tokens=[200001, 200004]+[42]*n+[200010, 200006], sequence_id="s", stop_reason="stop")]))


def cell(arm):
    epochs = 16 if arm == "R" else 2
    rng = random.Random(1)
    ex = [dict(prefix=2, ids=[rng.randint(10, 9999), 12, 200001, 200004]+[rng.randint(10, 9999) for _ in range(rng.randint(1, 5))]+[200010, 200006]) for _ in range(512)]
    spec = dict(id=f"t3_probe_{arm.lower()}", n=512, epochs=epochs, arm=arm, expected_steps=64*epochs, seed=17, data_key="x")
    seq, pre = sum(len(e["ids"]) for e in ex), sum(e["prefix"] for e in ex)
    tests = [dict(seed=20261225+i, uid=str(i), gold="2", prompt=[11, i+12]) for i in range(1000)]
    cards = [dict(uid=t["uid"], seed=t["seed"], prefill=2, prefix_sha256=d.fingerprint(t["prompt"])) for t in tests]
    p = d.parameters(0); p.pop("seed")
    train = dict(dataset_sha256=d.fingerprint(ex), order_sha256=d.fingerprint(base.order(spec)), train_upper_usd=str(d.cost("student", train=seq*epochs)),
                 input_tokens=(seq-512)*epochs, target_tokens=(seq-pre)*epochs)
    req = dict(id=spec["id"], student=d.STUDENT, sampling=p, spec=spec, training=train, questions=1000, prefill_upper=2000,
               sampling_upper_usd=str(d.cost("student", 2000, 1000*d.LIMIT)))
    tok = NS(decode=lambda ids: r"\boxed{2}" if 42 in ids else "", is_special_token=lambda t: t >= 200000)
    return req, dict(data=dict(x=ex), tests=tests, evaluation=dict(questions=cards), fmt=NS(student=NS(tokenizer=tok)))


def charge(key, forecast, actual, live):
    return dict(id=key, forecast_usd=str(forecast), reserved_usd=str(forecast*D("1.5")), prior_paid_usd="93", prior_reserved_usd="42", uncached_upper_usd=str(actual))


def scenario(arm, *failures):
    """Each item is one launch. A dict fails inside the service, "offline" cannot connect at all, {} succeeds."""
    req, bundle = cell(arm)
    log, cloud, answer = [], Cloud(), None
    with TemporaryDirectory() as tmp, ExitStack() as s:
        s.enter_context(patch.object(io, "WORK", Path(tmp)))
        for name, kw in (("rate_check", {}), ("admit", {}), ("charge", dict(side_effect=charge))):
            s.enter_context(patch.object(io, name, **kw))
        s.enter_context(patch.object(io.ledger, "snapshot", return_value=dict(jobs=[])))
        s.enter_context(redirect_stdout(StringIO()))

        def launch(service, recover, live=True):
            plan = dict(request=req, execution_commit=NEW)
            how = dict(side_effect=ConnectionError("offline")) if service == "offline" else dict(return_value=service)
            with patch.object(io.pilot, "connect", **how), r.journal.journal(req["id"], plan, bundle, live=live, recover=recover) as j:
                return r.compute(j, req, bundle, NEW, NEW)
        clients = []
        for i, f in enumerate(failures):
            c = f if f == "offline" else Client(cloud, **f)
            clients.append(c)
            try:
                answer = launch(c, i > 0)
                log.append("completed")
                assert launch(None, i > 0, live=False) == answer
                break
            except Exception as e:
                log.append(f"{type(e).__name__}: {e}")
    return log, answer, clients


reference = {a: scenario(a, {})[1] for a in "LR"}
out = {}


def report(name, arm, *failures):
    log, ans, clients = scenario(arm, *failures)
    row = dict(launches=log)
    if ans:
        res, trace, obs, info = ans
        ref = reference[arm]
        event = info["interruption"]["details"]
        row.update(same_losses=trace == ref[1], same_answers=obs == ref[2], resumed_after=event.get("resume_step"),
                   discarded=len(event["discarded_steps"]), missing=len(event["missing_samples"]),
                   extra_usd=res["interruption_uncached_upper_usd"], first_new_step=clients[-1].first_step)
    out[name] = row


report("R_forward_300", "R", dict(forward=300), {})
report("R_optimizer_777", "R", dict(optimizer=777), {})
report("R_last_state_save_1024", "R", dict(save=1024), {})
report("R_final_weights", "R", dict(final=True), {})
report("R_forward_1", "R", dict(forward=1), {})
report("L_forward_100", "L", dict(forward=100), {})
report("R_samples_3_64", "R", dict(sample=(3, 64)), {})
report("offline_at_first_launch", "R", "offline", {})
report("still_offline_at_recovery", "R", dict(forward=900), "offline", {})
report("second_drop_in_training", "R", dict(forward=300), dict(forward=900), {})
report("drop_in_training_then_sampling", "R", dict(forward=300), dict(sample=(5,)), {})
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
