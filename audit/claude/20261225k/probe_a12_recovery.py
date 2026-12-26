"""Repeated-interruption cases for T3 recovery v2 (target 8185c5213). Local service double only, no credentials.

    cd CHECKOUT && python -B probe_a12_recovery.py OUTPUT.json
The double keeps a real optimizer-like state, so a wrong restore changes every later loss.
Each launch is one process. "recover" launches use --recover, "continue" launches do not.
"""
from contextlib import ExitStack, closing, contextmanager, redirect_stdout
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
from operations.p012 import a11_addendum12_fit as fit
from operations.p012 import a11_addendum12_io as backend
from operations.p012 import a11_addendum12_runtime as rt

NEW = "a"*40
done = lambda x: NS(result=lambda: x)


class Killed(BaseException):
    """Stands for a killed process: nothing after this point runs."""


class Cloud:
    def __init__(self):
        self.states, self.runs = {}, 0


class Client:
    def __init__(self, cloud, **fail):
        self.c, self.fail, self.x, self.m, self.k, self.samples, self.first = cloud, fail, 0., 0., 0, 0, None
    def create_lora_training_client(self, seed, **k):
        self.x, self.m, self.k = seed/100, 0., 0
        self.c.runs += 1
        return done(self)
    def create_training_client_from_state_with_optimizer(self, path):
        if self.fail.get("restore"):
            raise ConnectionError("restore")
        self.x, self.m, self.k = self.c.states[path]
        self.c.runs += 1
        return done(self)
    def forward_backward(self, batch, loss_fn):
        self.k += 1
        self.first = self.first or self.k
        if self.fail.get("forward") == self.k:
            raise ConnectionError("forward")
        self.g = sum(sum(b.model_input.to_ints()) for b in batch) % 97 / 97
        return done(NS(loss_fn_outputs=[dict(logprobs=NS(data=[-abs(self.x)]*b.model_input.length)) for b in batch]))
    def optim_step(self, p):
        self.m = .9*self.m+.1*self.g
        self.x += p.learning_rate*100*self.m
        return done(None)
    def save_state(self, name, ttl_seconds):
        path = f"tinker://run{self.c.runs}/weights/{name}"
        self.c.states[path] = (self.x, self.m, self.k)
        return done(NS(path=path))
    def save_weights_for_sampler(self, name, ttl_seconds):
        if self.fail.get("final"):
            raise ConnectionError("final")
        return done(NS(path=f"tinker://run{self.c.runs}/sampler_weights/{name}"))
    def create_sampling_client(self, **k):
        if self.fail.get("sampler"):
            raise ConnectionError("sampler")
        return done(self)
    def sample(self, prompt, num_samples, sampling_params):
        self.samples += 1
        if self.samples in self.fail.get("sample", ()):
            raise ConnectionError("sample")
        n = random.Random(sampling_params.seed).randint(1, 9)
        return done(NS(sequences=[NS(tokens=[200001, 200004]+[42]*n+[200010, 200006], sequence_id="s", stop_reason="stop")]))


def cell(arm):
    epochs = 16 if arm == "R" else 2
    rng = random.Random(1)
    ex = [dict(prefix=2, ids=[rng.randint(10, 9999), 12, 200001, 200004]+[rng.randint(10, 9999) for _ in range(rng.randint(1, 5))]+[200010, 200006]) for _ in range(512)]
    spec = dict(id=f"t6_probe_{arm.lower()}", n=512, epochs=epochs, arm=arm, expected_steps=64*epochs, seed=17, data_key="x")
    seq, pre = sum(len(e["ids"]) for e in ex), sum(e["prefix"] for e in ex)
    tests = [dict(seed=20261225+i, uid=str(i), gold="2", prompt=[11, i+12]) for i in range(1000)]
    cards = [dict(uid=t["uid"], seed=t["seed"], prefill=2, prefix_sha256=d.fingerprint(t["prompt"])) for t in tests]
    p = d.parameters(0); p.pop("seed")
    train = dict(dataset_sha256=d.fingerprint(ex), order_sha256=d.fingerprint(base.order(spec)), train_upper_usd=str(d.cost("student", train=seq*epochs)),
                 input_tokens=(seq-512)*epochs, target_tokens=(seq-pre)*epochs, optimizer=dict(lr=fit.LOW_RATE))
    req = dict(id=spec["id"], student=d.STUDENT, sampling=p, spec=spec, training=train, questions=1000, prefill_upper=2000,
               sampling_upper_usd=str(d.cost("student", 2000, 1000*d.LIMIT)))
    tok = NS(decode=lambda ids: r"\boxed{2}" if 42 in ids else "", is_special_token=lambda t: t >= 200000)
    return req, dict(data=dict(x=ex), tests=tests, evaluation=dict(questions=cards), fmt=NS(student=NS(tokenizer=tok)))


def charge(key, forecast, actual, live):
    return dict(id=key, forecast_usd=str(forecast), reserved_usd=str(forecast*D("1.5")), prior_paid_usd="93", prior_reserved_usd="42", uncached_upper_usd=str(actual))


packet_journal = backend.journal


@contextmanager
def journal_with_continuation(name, plan, bundle, *, live=False, recover=False, admit=None):
    """The packet's journal with one change: the newest copy may be continued when every request in it has an answer.

    No new copy, no debit and no recovery is counted. io.Journal already refuses a file with an unanswered request.
    """
    if not live or recover:
        with packet_journal(name, plan, bundle, live=live, recover=recover, admit=admit) as j:
            yield j
        return
    with ExitStack() as stack:
        stack.enter_context(backend.writer(name))
        choices, paths = backend.lineage(name)
        if admit is not None:
            admit()
        db = stack.enter_context(closing(sqlite3.connect(paths[-1] if paths else choices[0])))
        j = backend.Journal(db, stack, plan, True)
        j.interruptions = backend.history(paths, plan, bundle, name)
        j.interruption = j.interruptions[-1] if j.interruptions else None
        yield j
        assert j.keys == {k for k, in db.execute("SELECT id FROM jobs")}
        assert backend.history(paths, plan, bundle, name) == j.interruptions


def scenario(arm, *launches):
    """launches: (mode, failure). failure is a dict for the double, "offline", ("killed", place) or {}."""
    req, bundle = cell(arm)
    log, cloud, answer, clients = [], Cloud(), None, []
    with TemporaryDirectory() as tmp, ExitStack() as s:
        s.enter_context(patch.object(io, "WORK", Path(tmp)))
        for name, kw in (("rate_check", {}), ("admit", {}), ("charge", dict(side_effect=charge))):
            s.enter_context(patch.object(io, name, **kw))
        s.enter_context(patch.object(io.ledger, "snapshot", return_value=dict(jobs=[])))
        s.enter_context(patch.object(rt.plan, "T6_FIXED", rt.plan.T6_FIXED+(req["id"],)))
        s.enter_context(redirect_stdout(StringIO()))

        def launch(service, recover, live=True):
            plan = dict(request=req, execution_commit=NEW)
            how = dict(side_effect=ConnectionError("offline")) if service == "offline" else dict(return_value=service)
            with patch.object(io.pilot, "connect", **how), backend.journal(req["id"], plan, bundle, live=live, recover=recover) as j:
                return rt.compute(j, req, bundle, NEW, NEW, engine=rt.lower_compute)
        for mode, f in launches:
            hooks = ExitStack()
            if isinstance(f, tuple):
                c = Client(cloud, **(f[2] if len(f) > 2 else {}))
                if f[1] == "before the first request":
                    hooks.enter_context(patch.object(fit, "train", side_effect=Killed(f[1])))
                elif f[1] == "between two waves":
                    real, count = rt.runner.scoring.label, [0]
                    def label(*a):
                        count[0] += 1
                        if count[0] > 128:
                            raise Killed(f[1])
                        return real(*a)
                    hooks.enter_context(patch.object(rt.runner.scoring, "label", side_effect=label))
            else:
                c = f if f == "offline" else Client(cloud, **f)
            clients.append(c)
            with hooks:
                try:
                    answer = launch(c, mode == "recover")
                    log.append(f"{mode}: completed")
                    n = len(backend.lineage(req["id"])[1])
                    assert launch(None, n > 1, live=False) == answer
                    break
                except (Exception, Killed) as e:
                    log.append(f"{mode}: {type(e).__name__}: {e}")
        copies = len(backend.lineage(req["id"])[1])-1
    return log, answer, clients, copies


reference = {a: scenario(a, ("continue", {}))[1] for a in "LR"}
out = {}


def report(name, arm, *launches):
    log, ans, clients, copies = scenario(arm, *launches)
    row = dict(launches=log, copies=copies)
    if ans:
        res, trace, obs, info = ans
        row.update(same_losses=trace == reference[arm][1], same_answers=obs == reference[arm][2], counted=info["count"],
                   resumed_after=[x["details"].get("resume_step") for x in info["interruptions"]],
                   extra_usd=res["interruption_uncached_upper_usd"], first_new_step=clients[-1].first)
    out[name] = row


R, C = "recover", "continue"
dead_ends = dict(
    training_recovered_then_sampler_call_fails=((C, dict(forward=900)), (R, dict(sampler=True))),
    lost_samples_then_sampler_call_fails=((C, dict(sample=(500,))), (R, dict(sampler=True))),
    killed_after_copy_before_training=((C, dict(forward=900)), (R, ("killed", "before the first request"))),
    recovered_then_killed_between_waves=((C, dict(forward=900)), (R, ("killed", "between two waves"))))
# The packet as submitted.
report("offline_twice_then_ok", "R", (C, dict(forward=900)), (R, "offline"), (R, "offline"), (R, {}))
report("two_training_drops", "R", (C, dict(forward=300)), (R, dict(forward=900)), (R, {}))
report("three_training_drops", "R", (C, dict(forward=300)), (R, dict(forward=310)), (R, dict(forward=1000)), (R, {}))
report("training_then_final_weights_then_samples", "R", (C, dict(forward=700)), (R, dict(final=True)), (R, dict(sample=(5, 9))), (R, {}))
report("restore_call_fails", "R", (C, dict(forward=900)), (R, dict(restore=True)), (R, {}))
report("four_drops", "R", (C, dict(forward=300)), (R, dict(forward=310)), (R, dict(forward=320)), (R, dict(forward=330)), (R, {}))
report("never_recovered_killed_between_waves", "R", (C, ("killed", "between two waves")), (C, {}))
for name, steps in dead_ends.items():
    report(name+"/recover", "R", *steps, (R, {}))
    report(name+"/continue", "R", *steps, (C, {}))
# The same cases with the rule above.
with patch.object(backend, "journal", journal_with_continuation):
    for name, steps in dead_ends.items():
        report(name+"/continue, with the proposed rule", "R", *steps, (C, {}))
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps({k: (v["launches"][-1], v.get("same_losses"), v.get("same_answers"), v.get("counted")) for k, v in out.items()}, indent=1))
