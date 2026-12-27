"""T8 CPU tests. All simulated results are disposable and contain only existing public labels."""

from __future__ import annotations

import copy
import tempfile
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest import TestCase, mock

from operations.p012 import a11_addendum15 as x
from operations.p012 import a11_addendum15_analysis as q
from operations.p012.a11_addendum11_pilot_data import encode
from operations.p012.a11_addendum15 import Stop, a, c, r, rel


def fake_receipt(n, release, first):
    req, choice = r.resolve(n, release)
    src = rel.BASE / req["source_run"]
    gate = x.gate(req, release, choice, first)
    files = {"REQUEST.json": rel.encode(req), "GATE.json": rel.encode(gate)}
    train = a.t.jsonl(src / "TRAIN.jsonl")
    d = req["dose"]
    order = [
        v
        for epoch in range(d["epochs"])
        for v in a.old.epoch_order(d["distinct_rows"], req["seed"], epoch)
    ]
    for i, row in enumerate(train):
        row.update(
            learning_rate=a.old.cosine_lr(req["learning_rate"], i, len(train)),
            row_indices=order[i * 8 : i * 8 + 8],
        )
    files["TRAIN.jsonl"] = b"".join(map(encode, train))
    old = c.read(src / "RESULT.json")
    evals = {}
    tokens = dict(train=req["forecast_tokens"]["train"], sample=0, prefill=0)
    for k in req["evaluations"]:
        rows = a.t.jsonl(src / (k + ".jsonl"))
        for i, v in enumerate(rows):
            v["seed"] = i + req["seed"]
            if k == "holdout500":
                v["correct"] = True
        files[k + ".jsonl"] = b"".join(map(encode, rows))
        ev = evals[k] = old["evaluations"][k]
        for field in ("prefill", "sample"):
            tokens[field] += ev[field]
        ev.update(
            correct=sum(v["correct"] for v in rows),
            normal_correct=sum(v["correct"] and v["normal"] for v in rows),
        )
        ev["accuracy"] = ev["correct"] / len(rows)
        ev["normal_accuracy"] = ev["normal_correct"] / ev["normal"]
    proof = dict(
        prior_paid_usd="230",
        prior_reserved_usd="0",
        reserved_usd=req["reserve_usd"],
        forecast_usd=req["forecast_usd"],
        prices_per_million=r.PRICES,
        cap_usd=280,
        upper_usd=str(a.cost(tokens, r.PRICES)),
    )
    z = dict(
        run_id=n,
        files_sha256={k: c.digest(v) for k, v in files.items()},
        evaluations=evals,
        accounting=proof,
        usage=tokens,
    )
    x.safe(r.OUT / n, {**files, "RESULT.json": rel.encode(z)})


class TestRegistration(TestCase):
    def test_exact_panel(self):
        jobs = list(r.plan().values())
        self.assertEqual([j["stage"] for j in jobs], [1] * 4 + [2] + [3] * 6)
        self.assertEqual([j["seed"] for j in jobs], [17] * 5 + [29] * 6)
        self.assertEqual("".join(j["cell"] for j in jobs), "RRPPRRPLRPL")
        self.assertEqual([v["task"] for v in jobs], ["gsm8k", "math"] * 2 + ["math"] * 4 + ["gsm8k"] * 3)
        self.assertEqual(len(r.historical()), 20)
        for j in jobs:
            req = r.template(j)
            self.assertEqual("holdout500" in req["evaluations"], j["stage"] == 1)
            self.assertEqual(req["reference_archive_sha256"], a.sha256_file(a.reference(r.parent(j))))
            self.assertEqual(D(req["reserve_usd"]), D(req["forecast_usd"]) * D("1.5"))
        for bad in ("T7", "a11_9_t1_long_r_s17", r.name(1, "gsm8k", "L")):
            with self.assertRaises(Stop):
                r.job(bad)

    def test_real_validation(self):
        self.assertEqual(r.prior_counts("math", "R")[1][1]["correct"], 303)
        for t in r.TASKS:
            _, sel = r.resolve(r.name(3, t, "L"), r.PARENT)
            self.assertEqual(sel["selected"], 1.635e-4)
        self.assertEqual(sum(q.comparator("math", "R", a.LOWER[1])), 2947)
        self.assertEqual(sum(q.comparator("gsm8k", "R", a.LOWER[1])), 1116)
        self.assertEqual([sum(q.t1.cell("long", k, 17)[1]) for k in "LR"], [4395, 4026])

    def test_tie_and_malformed_counts(self):
        for k in r.ARMS:
            rates = r.candidates(k)
            values = dict.fromkeys(rates, 310)
            self.assertEqual(r.choose(k, values), min(rates))
            self.assertEqual(r.choose(k, dict(reversed(list(values.items())))), min(rates))
            for bad in (-1, 501, True, 0.0):
                with self.assertRaises(Stop):
                    r.choose(k, {**values, rates[0]: bad})
            with self.assertRaises(Stop):
                r.choose(k, {rates[0]: 500})
            with self.assertRaises(Stop):
                r.choose(k, {**values, 0: 500})

    def test_validation_reads(self):
        real = Path.open

        def watch(path, *args, **kw):
            self.assertNotEqual(path.name, "greedy.jsonl")
            self.assertNotEqual(path.name, "TRAIN.jsonl")
            return real(path, *args, **kw)

        with mock.patch.object(Path, "open", watch):
            for t in r.TASKS:
                for k in r.ARMS:
                    r.prior_counts(t, k)

    def test_release_gate(self):
        for obj in [
            dict(verdict="accepted", target_commit="0" * 40),
            dict(verdict="pending", target_commit=r.PARENT),
            dict(verdict="accepted", target_commit=r.PARENT, conditions=["wait"]),
        ]:
            with self.assertRaises(Stop):
                c.check_verdict(obj, r.PARENT)

    def test_no_changed_request(self):
        req = r.template(next(iter(r.plan().values())))
        for field, value in (
            ("learning_rate", a.LOWER[1]),
            ("seed", 29),
            ("allowed_rates", [0]),
            ("cell", "L"),
        ):
            with self.assertRaises(Stop):
                r.private_binding({**req, field: value})

    def test_ledger_boundary(self):
        self.assertEqual(x.decision(D(278), D(0), D(2)), "admit")
        self.assertEqual(x.decision(D(278), D(".01"), D(2)), "wait")
        self.assertEqual(x.decision(D("278.01"), D(0), D(2)), "exclude")
        with self.assertRaises(Stop):
            x.decision(D(280), D(1), D(1))

    def test_sampling_guard(self):
        fee = a.cost(dict(train=0, prefill=52, sample=4096), r.PRICES)
        meter = x.Envelope(fee, D(0))
        reply = Obj(sequences=[Obj(tokens=[0] * 5)])
        api = mock.Mock()
        api.sample.return_value.result.return_value = reply
        client = meter.client(api)
        prompt, params = Obj(length=52), Obj(max_tokens=4096)
        future = client.sample(prompt, num_samples=1, sampling_params=params)
        with self.assertRaises(Stop):
            client.sample(prompt, num_samples=1, sampling_params=params)
        api.sample.assert_called_once_with(prompt, num_samples=1, sampling_params=params)
        self.assertIs(future.result(), reply)
        self.assertEqual(meter.total, a.cost(dict(train=0, prefill=52, sample=5), r.PRICES))
        with self.assertRaises(Stop):
            client.sample(prompt, num_samples=1, sampling_params=Obj(max_tokens=8192))

    def test_original_loader_and_restore(self):
        dummy = mock.Mock()
        before = a.old.generate
        req = r.template(next(iter(r.plan().values())))
        with mock.patch.object(a.old, "load_renderer", dummy):
            with self.assertRaises(RuntimeError), x.environment(None):
                a.old.load_renderer(req)
                self.assertEqual(req["learning_rate"], r.LOW)
                self.assertEqual(dummy.call_args[0][0]["learning_rate"], r.history.ORIGINAL)
                raise RuntimeError
            self.assertIs(a.old.generate, before)
            self.assertIs(a.old.load_renderer, dummy)

    def test_last_pass(self):
        trace = [dict(step=i + 1, loss=1 if i < 960 else 0.05, target_tokens=1) for i in range(1024)]
        trace[-1].update(loss=0.15, target_tokens=63)
        self.assertEqual(q.loss(trace), D(".1"))
        with self.assertRaises(Stop):
            q.loss(trace[:-1])

    def test_decision_boundaries(self):
        def delta(n):
            return dict(net_correct=n, observations=100)

        v = {
            t: dict(
                last_pass_loss="0.1",
                gain=delta(4 if t == "math" else 3),
                low_P_minus_R=delta(-1),
                P_minus_R=delta(-4),
                L_minus_R=delta(1),
            )
            for t in r.TASKS
        }
        long = dict(gain=delta(4), R_minus_original_L=delta(-1))
        self.assertEqual(q.flags(v, long), dict.fromkeys(q.predictions(), True))
        v["math"].update(
            last_pass_loss="0.0999999",
            gain=delta(3),
            low_P_minus_R=delta(-2),
            P_minus_R=delta(3),
            L_minus_R=delta(2),
        )
        v["gsm8k"]["gain"] = delta(2)
        long.update(gain=delta(3), R_minus_original_L=delta(2))
        self.assertEqual(q.flags(v, long), dict.fromkeys(q.predictions(), False))
        v["math"]["P_minus_R"] = None
        self.assertIsNone(q.flags(v, long)["T8-e"])

    def test_full_published_replay(self):
        first = {"fake": "0" * 40}
        proof = dict(
            path="audit/claude/testing/VERDICT_ADDENDUM15.json", revision="1" * 40, sha256="2" * 64
        )
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(r, "OUT", Path(tmp).resolve()),
            mock.patch.object(c, "published", return_value=r.PARENT),
            mock.patch.object(c, "approval", side_effect=lambda *args, **opts: copy.deepcopy(proof)),
        ):
            for n in r.plan():
                fake_receipt(n, r.PARENT, first)
            records = {n: x.public(n, r.PARENT, first) for n in r.plan()}
            report = q.calculate(r.PARENT, records)
            self.assertEqual(set(q.predictions()), set(report["decisions"]))
            for t in r.TASKS:
                self.assertIsNone(report["short"][t]["gain"]["classification"])
                self.assertEqual(report["short"][t]["P_minus_R"]["observations"], 2 * r.N[t])
                for k in "PR":
                    self.assertEqual(report["selected"][t][k]["selected"], r.LOW)
            self.assertIn(b"independent review", q.document(report))
            x.safe(
                r.OUT / "analysis", {"README.md": q.document(report), "ANALYSIS.json": rel.encode(report)}
            )
            n = r.name(1, "math", "R")
            (r.OUT / n / "greedy.jsonl").unlink()
            self.assertEqual(r.resolve(r.name(3, "math", "R"), r.PARENT)[0]["learning_rate"], r.LOW)
            (r.OUT / n / "holdout500.jsonl").write_bytes(b"")
            with self.assertRaises(Stop):
                r.resolve(r.name(3, "math", "R"), r.PARENT)
