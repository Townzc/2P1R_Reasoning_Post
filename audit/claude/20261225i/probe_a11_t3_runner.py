"""Probe of the formal T3 runner (target 2e8b8a069) with a local double of the Tinker client.

    cd CHECKOUT && python -B probe_a11_t3_runner.py OUTPUT.json
No service, no credentials, temporary journals only.
"""
from contextlib import closing
import json
import math
from pathlib import Path
import random
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path[:0] = ["."]
import torch
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_fit as fit
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_t3_runner as r
from tml_renderers import renderers

out = {}
_, grid = r.registration()

# 1. Batches: rebuild positions, shift, loss mask, normalization and learning rate for real grid cells.
rng = random.Random(3)
bad = steps = 0
for name in ("t3_concise_l_s17", "t3_long_r_s17", "t3_thinking_r_s29", "t3_concise_p_s29"):
    s = grid[name]
    ex = []
    for _ in range(s["n"]):
        k, m = rng.randint(20, 60), rng.randint(5, 40)
        ex.append(dict(prefix=k, ids=[rng.randrange(1000, 150000) for _ in range(k)]+[200001]+[rng.randrange(1000, 150000) for _ in range(m)]+[200010, 200006]))
    total = s["n"]*s["epochs"]//8
    index = [i for e in range(s["epochs"]) for i in torch.randperm(s["n"], generator=torch.Generator().manual_seed(s["seed"]+e)).tolist()]
    for i, (row, batch) in enumerate(fit.batches(s, ex)):
        steps += 1
        take = [ex[j] for j in index[8*i:8*i+8]]
        count = sum(len(x["ids"])-x["prefix"] for x in take)
        ok = row["row_indices"] == index[8*i:8*i+8] and row["step"] == i+1 and row["target_tokens"] == count
        ok &= math.isclose(row["lr"], .0004725*(1+math.cos(math.pi*i/total))/2, rel_tol=1e-12, abs_tol=1e-18)
        for x, b in zip(take, batch, strict=True):
            w = b.loss_fn_inputs["weights"].data
            ok &= b.model_input.to_ints() == x["ids"][:-1] and list(b.loss_fn_inputs["target_tokens"].data) == x["ids"][1:]
            ok &= [bool(v) for v in w] == [False]*(x["prefix"]-1)+[True]*(len(x["ids"])-x["prefix"])
            ok &= all(abs(v*count-1) < 1e-4 for v in w if v)
        bad += not ok
    assert i+1 == total
out["batches"] = dict(steps=steps, wrong=bad, passed=bad == 0)


class Fake:
    """Fails once at a chosen training step or a chosen evaluation call."""
    def __init__(self, tok, step=None, call=None):
        self.tok, self.step, self.call, self.n, self.fits, self.samples = tok, step, call, 0, 0, 0
    def create_lora_training_client(self, **k):
        self.fits += 1
        return NS(result=lambda: self)
    def create_sampling_client(self, **k):
        return NS(result=lambda: self)
    def forward_backward(self, batch, loss_fn):
        self.n += 1
        if self.n == self.step:
            raise ConnectionError("lost")
        return NS(result=lambda: NS(loss_fn_outputs=[dict(logprobs=NS(data=[-.5]*x.model_input.length)) for x in batch]))
    def optim_step(self, p):
        return NS(result=lambda: None)
    def save_weights_for_sampler(self, name, ttl_seconds):
        return NS(result=lambda: NS(path="tinker://synthetic"))
    def sample(self, prompt, num_samples, sampling_params):
        self.samples += 1
        if self.samples == self.call:
            raise ConnectionError("lost")
        t = [200001, 200004, *self.tok.encode_ordinary(r"\boxed{2}"), 200010, 200006]
        return NS(result=lambda: NS(sequences=[NS(tokens=t, stop_reason="stop", sequence_id="x")]))


def attempt(request, bundle, fake):
    with patch.object(io.pilot, "connect", return_value=fake):
        try:
            with io.journal(request["id"], request, True) as j:
                r.compute(j, request, bundle)
            return "completed"
        except Exception as e:
            return f"{type(e).__name__}: {e}"


# 2. One lost connection during the fit or during the evaluation, then a second try.
tok = renderers.Inkling2().tokenizer
ex = [dict(prefix=2, ids=[i+10, 12, 200001, 200004, 42, 200010, 200006]) for i in range(64)]
spec = dict(id="t3_probe", n=64, epochs=16, expected_steps=128, seed=17, data_key="demo")
tests = [dict(seed=i, uid=str(i), gold="2", prompt=[11, 12]) for i in range(1000)]
cards = [dict(uid=x["uid"], seed=x["seed"], prefill=2, prefix_sha256=d.fingerprint(x["prompt"])) for x in tests]
train = dict(dataset_sha256=d.fingerprint(ex), order_sha256=d.fingerprint(fit.order(spec)), train_upper_usd=str(d.cost("student", train=7*1024)),
             input_tokens=6*1024, target_tokens=5*1024)
request = dict(id="t3_probe", spec=spec, training=train, questions=1000, prefill_upper=2000, sampling_upper_usd=str(d.cost("student", 2000, 1000*d.LIMIT)))
bundle = dict(data=dict(demo=ex), tests=tests, evaluation=dict(questions=cards), fmt=NS(student=NS(tokenizer=tok)))
for label, kw in (("no_failure", {}), ("lost_at_training_step_100", dict(step=100)), ("lost_at_evaluation_call_500", dict(call=500))):
    with TemporaryDirectory() as tmp, patch.object(io, "WORK", Path(tmp)), patch.object(io, "rate_check"):
        fake = Fake(tok, **kw)
        first = attempt(request, bundle, fake)
        with closing(sqlite3.connect(Path(tmp)/"t3_probe.sqlite")) as db:
            left = dict(training_steps_saved=db.execute("SELECT count(*) FROM steps").fetchone()[0],
                        fit_finished=db.execute("SELECT count(*) FROM jobs WHERE id='fit' AND response IS NOT NULL").fetchone()[0],
                        answers_saved=db.execute("SELECT count(*) FROM jobs WHERE id!='fit' AND response IS NOT NULL").fetchone()[0])
        second = attempt(request, bundle, Fake(tok))
        out[label] = dict(first=first, saved=left, second=second)

import inspect
import tinker
out["sdk"] = dict(version=tinker.__version__ if hasattr(tinker, "__version__") else None,
                  training=[n for n in dir(tinker.TrainingClient) if "save" in n or "load" in n],
                  service=[n for n in dir(tinker.ServiceClient) if n.startswith("create_")],
                  save_state=str(inspect.signature(tinker.TrainingClient.save_state)))
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
