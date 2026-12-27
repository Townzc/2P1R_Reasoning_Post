"""Note 3 CPU-only fixtures. No model clients, external writes, or secrets are used."""

from __future__ import annotations

import datetime as dt
import json
import tempfile
from contextlib import ExitStack, closing, nullcontext
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as Box
from unittest import TestCase, mock

from operations.p012 import a11_addendum15_followup as x
from operations.p012.a11_addendum15 import Stop, a, c, r, rel
from operations.p012.a11_addendum15_costs import branch_key
from operations.p012.a11_addendum15_followup import attempt, funds, ledger, old, rec, t6
from operations.p012.a11_addendum15_followup import unfinished as u
from operations.p012.a11_addendum15_followup import windows as w

NOW = dt.datetime(2026, 12, 27, 11, tzinfo=ledger.PST)
REV = "b" * 40
VERDICT = dict(audit_file="audit/claude/test/VERDICT_ADDENDUM15.json", revision="c" * 40, sha256="d" * 64)
LONG = funds.LONG
LAST = rec.ORDER[-1]


def template(name):
    return r.template(r.job(name))


def shell(req, gate, i=0):
    return dict(
        run_id=req["run_id"],
        registration=gate,
        patch=REV,
        approval=VERDICT,
        budget=None,
        attempt=i,
        action="new",
        fault=None,
        **rec.next_sources(None, 0, "new", None, list(req["evaluations"])),
    )


def numeric(req, g):
    """Reorder existing public numeric fixtures to match the registered request."""
    src = rel.BASE / req["source_run"]
    files = {"REQUEST.json": rel.encode(req), "GATE.json": rel.encode(g)}
    log = a.t.jsonl(src / "TRAIN.jsonl")
    d = req["dose"]
    order = [
        idx for ep in range(d["epochs"]) for idx in a.old.epoch_order(d["distinct_rows"], req["seed"], ep)
    ]
    for idx, row in enumerate(log):
        row.update(
            learning_rate=a.old.cosine_lr(req["learning_rate"], idx, len(log)),
            row_indices=order[8 * idx : 8 * idx + 8],
        )
    files["TRAIN.jsonl"] = b"".join(map(rel.pub.ev.encode, log))
    panels = {}
    usage = dict(train=req["forecast_tokens"]["train"], prefill=0, sample=0)
    for key in req["evaluations"]:
        data = a.t.jsonl(src / (key + ".jsonl"))
        for i, z in enumerate(data):
            z["seed"] = req["seed"] + i
        files[key + ".jsonl"] = b"".join(map(rel.pub.ev.encode, data))
        ev = panels[key] = c.read(src / "RESULT.json")["evaluations"][key]
        for field in ("sample", "prefill"):
            usage[field] += ev[field]
    return files, panels, usage


class Limits(TestCase):
    def test_owner_cap_and_stage_order(self):
        self.assertEqual(funds.LIVE_CAP, 280)
        self.assertEqual(ledger.CAP, 280)
        for opening in ["208", "263.5", "272"]:
            self.assertEqual(funds.context(template(LONG), D(opening), D(0))["decision"], "exclude_long")
        self.assertEqual(funds.context(template(LONG), D(264), D(1))["decision"], "wait")
        self.assertEqual(funds.context(template(LAST), D("279.9"), D(0))["decision"], "exclude")
        self.assertEqual(funds.context(template(LAST), D(279), D(0))["decision"], "admit")

    def test_rehearsal_peak_at_286_and_beyond(self):
        with mock.patch.object(funds, "LIVE_CAP", D(288)):
            req = template(LONG)
            tail = D(funds.projection(D(0), funds.forecast_inputs())["peak_usd"])
            for delta, decision in [(D(0), "admit"), (D(".000001"), "exclude_long")]:
                self.assertEqual(funds.context(req, D(286) - tail + delta, D(0))["decision"], decision)
            self.assertEqual(funds.context(template(LAST), D("287.9"), D(0))["decision"], "exclude")
        self.assertEqual(funds.LIVE_CAP, 280)

    def test_long_only_if_paid_unfinished(self):
        f = dict(action="retrain", summary=dict(forward=1))
        self.assertTrue(funds.end_fit(LONG, f))
        self.assertFalse(funds.end_fit(LAST, f))
        self.assertFalse(funds.end_fit(LONG, dict(f, action="restore")))
        self.assertFalse(funds.end_fit(LONG, dict(f, action="resample")))
        self.assertFalse(funds.end_fit(LONG, dict(action="retrain", summary=dict(forward=0))))

    def test_scope_of_previous_verdict(self):
        sample = dict(run_id=rec.FIRST[0], attempt=1, patch=w.PATCH1, approval=w.APPROVAL1)
        self.assertTrue(w.approved(sample, REV))
        for edit in [dict(run_id=LONG), dict(run_id=LAST), dict(attempt=0), dict(approval=VERDICT)]:
            with self.assertRaises(Stop):
                w.approved(dict(sample, **edit), REV)
        with self.assertRaises(Stop):
            rec.validate_number(3)


class Sandbox(TestCase):
    def setUp(self):
        ctx = ExitStack()
        self.addCleanup(ctx.close)
        self.patch = lambda obj, key, v: ctx.enter_context(mock.patch.object(obj, key, v))
        self.root = Path(ctx.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.patch(r, "OUT", self.root / "results")
        self.patch(a, "RUNS", self.root / "runs")
        self.patch(rec, "HERE", self.root / "launch")
        self.patch(ledger, "ROOT", self.root)
        self.patch(ledger, "t0", lambda: (D(250), D(0)))
        self.patch(ledger, "now", lambda: NOW)
        self.patch(t6.reviewed, "serial", nullcontext)
        self.patch(c, "refresh", lambda: None)
        self.patch(a.old, "run", lambda *a, **k: self.fail("Blocked a model request"))
        day = NOW.strftime("%Y%m%d")
        body = b"fixture"
        (self.root / f"tinker-prices-{day}.html").write_bytes(body)
        self.patch(
            ledger,
            "price_record",
            lambda: dict(url=ledger.URL, day=day, sha256=c.digest(body), rates={a.M4: r.PRICES}),
        )
        proof = rec.review

        def fixture_review(revision, record=None):
            if revision == REV:
                self.assertIn(record, [None, VERDICT])
                return VERDICT
            return proof(revision, record)

        self.patch(rec, "review", fixture_review)

    def admit(self, n, gate=None):
        req, g = x.resolve(n, {}) if gate is None else (template(n), gate)
        plan = shell(req, g)
        with closing(ledger.connect()) as db:
            plan["budget"] = funds.context(req, *t6.account.totals(db))
            plan = funds.bind(db, req, 0, None, "new", D(0), plan)
            rec.save(rec.folder(n, 0) / "ATTEMPT.json", plan)
            db.commit()
        return req, g, plan

    def public(self, n):
        # Exercise companion-file validation with a local stand-in for the final Git push.
        actual = c.published
        git = c.git

        def frozen(p, companions=()):
            if p.is_relative_to(r.OUT):
                self.assertTrue(p.is_file() and all(k.is_file() for k in companions))
                return REV
            return actual(p, companions)

        def graph(*args):
            if args == ("merge-base", "--is-ancestor", REV, REV):
                return b""
            return git(*args)

        with mock.patch.object(c, "published", frozen), mock.patch.object(c, "git", graph):
            return x.public(n, REV, {}, published=True)


class ReceiptTests(Sandbox):
    def test_replay_and_public_between_280_and_288(self):
        self.patch(ledger, "t0", lambda: (D(281), D(0)))
        self.patch(funds, "LIVE_CAP", D(288))
        req, g, plan = self.admit(LAST)
        root = rec.folder(LAST, 0)
        files, panels, usage = numeric(req, g)
        amount = a.cost(usage, r.PRICES)
        self.assertTrue(
            D(280) < D(plan["ledger"]["settled_after_usd"]) + D(plan["ledger"]["held_after_usd"]) < 288
        )
        rec.save(
            root / "RESULT.json", dict(run_id=LAST, upper_usd=str(amount), tokens=usage, evaluations=panels)
        )
        funds.settle(req, plan, amount)
        rec.save(
            root / "COMPLETE.json", dict(success=True, result_sha256=a.sha256_file(root / "RESULT.json"))
        )

        def train(path, bound, base, out):
            self.assertEqual(root, path)
            out["TRAIN.jsonl"] = files["TRAIN.jsonl"]
            return usage["train"], "fixture"

        self.patch(old, "base_request", lambda b, g: dict(run_id=LAST))
        self.patch(a.old, "load_renderer", lambda *args: (None, None))
        self.patch(rel, "training", train)
        self.patch(
            rel, "evaluation", lambda p, *args: (panels[p.name], panels[p.name], files[p.name + ".jsonl"])
        )
        self.patch(attempt, "recorded_calls", lambda *args: dict())
        data = attempt.replay(req, req, g, REV, 0)
        self.assertEqual(data, attempt.replay(req, req, g, REV, 0))
        old.safe(r.OUT / LAST, data)
        z = self.public(LAST)
        self.assertEqual(z["accounting"]["cap_usd"], 288)
        self.assertEqual(D(z["total_with_interruptions_usd"]), amount)
        with mock.patch.object(funds, "LIVE_CAP", D(280)), self.assertRaises(Stop):
            self.public(LAST)

    def test_budget_skip_blocks_no_stage_three(self):
        self.patch(x, "predecessors", lambda *a: {})
        self.patch(t6, "NAMES", ())
        req, g = x.resolve(LONG, {})
        self.assertIsNone(x.start(req, req, g, REV, {}, 0))
        self.assertIsNone(self.public(LONG))
        self.assertFalse(rec.folder(LONG, 0).exists())
        with closing(funds.read_db()) as db:
            self.assertFalse(db.execute("SELECT * FROM jobs").fetchall())
        self.assertEqual(self.admit(LAST)[2]["action"], "new")

    def test_interrupted_long_is_charged_and_replayed_then_next_job(self):
        self.patch(funds, "LIVE_CAP", D(288))
        req, g, prev = self.admit(LONG)
        first = numeric(req, g)[0]["TRAIN.jsonl"].splitlines(keepends=True)[0]
        trace = dict(
            phase="training",
            action="retrain",
            failed_attempt=0,
            discarded_usd=str(a.cost(dict(train=16384, prefill=0, sample=0), r.PRICES)),
            summary=dict(forward=2, optimizer=2, returned=1, trace_tokens=16384, state=False, sampler=False),
            source=dict(last_write_ns=0),
            observed=NOW.isoformat(),
        )
        self.patch(r, "private_binding", lambda r: r)
        self.patch(old, "base_request", lambda b, g: dict(run_id=LONG))
        self.patch(w, "audit_fault", lambda *args: (trace, first))
        with closing(ledger.connect()) as db:
            result = u.stop(db, req, g, REV, VERDICT, prev, trace, {}, b"offline")
        self.assertEqual(result, u.replay(req, req, g, REV))
        self.assertEqual(result["reason"], u.REASON)
        self.assertIsNone(self.public(LONG))
        self.assertFalse((r.OUT / LONG).exists())
        with closing(funds.read_db()) as db:
            paid, hold = t6.account.totals(db)
            self.assertEqual(hold, 0)
            self.assertEqual(paid, D(250) + D(trace["discarded_usd"]))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        self.assertEqual(self.admit(LAST)[2]["budget"]["decision"], "admit")
        partial = old.exclusion(LONG).parent / u.companion(LONG)
        partial.write_bytes(b"")
        with self.assertRaises(Stop):
            self.public(LONG)

    def test_public_four_different_provenances(self):
        for j, n in enumerate(rec.FIRST):
            req, g = x.resolve(n, {})
            files, panels, usage = numeric(req, g)
            amount = a.cost(usage, r.PRICES)
            job = n if j in (0, 2) else branch_key(n, 1)
            proof = dict(
                prior_paid_usd="235",
                prior_reserved_usd="0",
                reserved_usd=req["reserve_usd"],
                forecast_usd=req["forecast_usd"],
                prices_per_million=r.PRICES,
                cap_usd=280,
                upper_usd=str(amount),
            )
            z = dict(
                run_id=n,
                files_sha256={k: c.digest(v) for k, v in files.items()},
                evaluations=panels,
                usage=usage,
                accounting=proof,
            )
            if j != 2:
                proof["ledger_key"] = job
                prev = shell(req, g)
                op = "restore" if j == 0 else "retrain"
                orig = c.digest(b"existing final state")
                count = 1024 if j == 0 else 1
                price = D(0) if j == 0 else a.cost(dict(train=950, prefill=0, sample=0), r.PRICES)
                summary = dict(
                    trace_tokens=usage["train"] if j == 0 else 950,
                    state=j == 0,
                    sampler=False,
                    checkpoint_sha256=dict(training=orig),
                    save_after_optimizer=j == 0,
                    forward=count,
                    optimizer=count,
                    returned=count,
                )
                event = dict(
                    summary=summary,
                    failed_attempt=0,
                    action=op,
                    phase="training",
                    source=dict(last_write_ns=0),
                    observed=NOW.isoformat(),
                    discarded_usd=str(price),
                )
                bill = dict(
                    settled_after_usd="240",
                    held_after_usd="20",
                    discarded_usd=str(price),
                    job=job,
                    discard=None if j == 0 else n,
                )
                hist = dict(
                    prev,
                    attempt=1,
                    patch=w.PATCH1,
                    approval=w.APPROVAL1,
                    action=op,
                    fault=event,
                    ledger=bill,
                    **w.next_sources(prev, 1, op, "training", list(req["evaluations"])),
                )
                void = {}
                if j != 0:
                    files["VOID_TRAIN_1.jsonl"] = files["TRAIN.jsonl"].splitlines(keepends=True)[0]
                    void["VOID_TRAIN_1.jsonl"] = c.digest(files["VOID_TRAIN_1.jsonl"])
                files["RECOVERY.json"] = rel.encode(
                    dict(
                        revision=w.PATCH1,
                        attempts=[hist],
                        discarded_usd=str(price),
                        restored=dict(state_sha256=orig) if j == 0 else None,
                        files_sha256=void,
                    )
                )
                z.update(
                    recovery_sha256=c.digest(files["RECOVERY.json"]),
                    total_with_interruptions_usd=str(amount + price),
                )
            old.safe(r.OUT / n, {**files, "RESULT.json": rel.encode(z)})
            self.assertEqual(x.public(n, REV, {}, published=False), z)
        # A first-stage saved fit can cross the patch boundary while loading the state.
        n = rec.FIRST[0]
        side = r.OUT / n / "RECOVERY.json"
        data = c.read(side)
        initial = data["attempts"][0]
        job = template(n)
        next_plan = dict(
            initial,
            patch=REV,
            approval=VERDICT,
            attempt=2,
            fault=dict(initial["fault"], failed_attempt=1, window="load"),
            **w.next_sources(initial, 2, "restore", "training", list(job["evaluations"])),
        )
        data.update(revision=REV, attempts=[initial, next_plan])
        side.write_bytes(rel.encode(data))
        entry = r.OUT / n / "RESULT.json"
        doc = c.read(entry)
        doc["recovery_sha256"] = a.sha256_file(side)
        entry.write_bytes(rel.encode(doc))
        self.assertEqual(x.public(n, REV, {}, False), doc)
        p = r.OUT / rec.FIRST[1] / "RECOVERY.json"
        data = c.read(p)
        data["attempts"][0]["approval"] = VERDICT
        p.write_bytes(rel.encode(data))
        with self.assertRaises(Stop):
            x.public(rec.FIRST[1], REV, {}, False)


class Early(Sandbox):
    def setUp(self):
        super().setUp()
        self.n = LAST
        self.req, self.g = x.resolve(LAST, {})
        self.prev = shell(self.req, self.g)
        self.dir = rec.folder(self.n, 0)
        rec.save(self.dir / "ATTEMPT.json", self.prev)
        self.patch(ledger, "now", lambda: dt.datetime.now(tz=ledger.PST) + dt.timedelta(minutes=30))

    def check_empty(self, prev, root, provider=None):
        with (
            mock.patch.object(w, "search", return_value=None),
            mock.patch.object(rec, "checkpoint", return_value=provider),
        ):
            meta, raw = w.fetch(None, self.req, prev)
        f, void = w.audit_fault(self.req, self.req, prev, meta, raw, dict(run_id=self.n))
        self.assertEqual(void, b"")
        self.assertEqual(D(f["discarded_usd"]), 0)
        self.assertEqual(meta["source"], rec.local_snapshot(root))
        return f

    def test_replay_after_release_never_permits_another_launch(self):
        # A later publication prevents new recovery, but not replay of an earlier interruption.
        with mock.patch.object(w, "search", return_value=None):
            meta, raw = w.fetch(None, self.req, self.prev)
        rec.save(r.OUT / self.n / "RESULT.json", dict(finished=True))
        f, _ = w.audit_fault(self.req, self.req, self.prev, meta, raw, dict(run_id=self.n))
        self.assertEqual(f["window"], "fit")
        with self.assertRaises(Stop):
            w.fetch(None, self.req, self.prev)

    def test_contact_before_first_training_update(self):
        report = self.check_empty(self.prev, self.dir)
        self.assertEqual(report["action"], "retrain")
        self.assertEqual(report["summary"]["forward"], 0)
        self.assertFalse(funds.end_fit(LONG, report))
        self.assertEqual(w.next_sources(self.prev, 1, "retrain", "training", ["greedy"])["fit"], 1)

    def test_fit_with_model_cannot_hide_unaccounted_call(self):
        rec.save(self.dir / "training/SERVER_MODEL_INFO.json", dict(model_id="fixture:train:0"))
        with self.assertRaises(Stop):
            self.check_empty(self.prev, self.dir)

    def test_loss_before_first_panel_request(self):
        rec.save(self.dir / "training/COMPLETE.json", dict(success=True))
        rec.save(self.dir / "training/SAMPLER.json", dict(path="fixture"))
        report = self.check_empty(self.prev, self.dir)
        self.assertEqual(report["action"], "resample")
        self.assertEqual(report["summary"]["submitted"], 0)
        nxt = w.next_sources(self.prev, 1, "resample", "greedy", ["greedy"])
        self.assertEqual(nxt, dict(fit=0, sampler=0, sources=dict(greedy=1)))

    def test_submitted_unanswered_call_still_counts(self):
        rec.save(self.dir / "training/COMPLETE.json", dict(success=True))
        rec.save(self.dir / "training/SAMPLER.json", dict(path="fixture"))
        rec.save(
            self.dir / "greedy/REQUEST.json",
            dict(
                run_id=self.n + "_greedy",
                mode="generate",
                n=1,
                evaluation=self.req["evaluations"]["greedy"],
                sampler_path="fixture",
            ),
        )
        (self.dir / "greedy.calls.jsonl").write_text(
            json.dumps(dict(seed=self.req["seed"], prefill=41)) + "\n"
        )
        api = Box(get_session=lambda sid: Box(result=lambda **kw: Box(training_run_ids=[])))
        with (
            mock.patch.object(w, "search", return_value="test"),
            mock.patch.object(w, "export", return_value=b""),
        ):
            meta, raw = w.fetch(api, self.req, self.prev)
        f, _ = w.audit_fault(self.req, self.req, self.prev, meta, raw, dict(run_id=self.n))
        self.assertEqual(f["summary"]["tokens"], dict(train=0, prefill=41, sample=4096))
        self.assertGreater(D(f["discarded_usd"]), 0)

    def test_reject_report_after_first_reply(self):
        rec.save(self.dir / "training/COMPLETE.json", dict(success=True))
        (self.dir / "greedy.calls.jsonl").write_text(json.dumps(dict(seed=self.req["seed"], sample=4)) + "\n")
        self.assertIsNone(w.interval(self.req, self.prev, self.dir))

    def test_disconnect_loading_state_no_update(self):
        info = dict(artifacts=dict(training=dict(uri="frozen")), model="previous model")
        prev = dict(
            self.prev,
            attempt=1,
            action="restore",
            sampler=1,
            sources=dict(greedy=1),
            fault=dict(summary=dict(checkpoint_sha256=dict(training=c.digest(b"frozen")))),
        )
        root = rec.folder(self.n, 1)
        rec.save(root / "ATTEMPT.json", prev)
        rec.save(root / "PROOF.json", dict(provider=info))
        fault = self.check_empty(prev, root, info)
        self.assertEqual(fault["action"], "restore")
        self.assertEqual(
            w.next_sources(prev, 2, "restore", "training", ["greedy"]),
            dict(fit=0, sampler=2, sources=dict(greedy=2)),
        )
        with self.assertRaises(Stop):
            w.next_sources(prev, 3, "restore", "training", ["greedy"])

    def test_restore_wrong_checkpoint(self):
        info = dict(artifacts=dict(training=dict(uri="frozen")), model="old")
        root = rec.folder(self.n, 1)
        prev = dict(self.prev, action="restore", attempt=1)
        rec.save(root / "ATTEMPT.json", prev)
        rec.save(root / "PROOF.json", dict(provider=info))
        with self.assertRaises(Stop):
            self.check_empty(prev, root, dict(artifacts={}, model="old"))

    def test_quiet_window_still_mandatory(self):
        self.patch(ledger, "now", lambda: dt.datetime.now(tz=ledger.PST))
        with self.assertRaises(Stop):
            self.check_empty(self.prev, self.dir)
