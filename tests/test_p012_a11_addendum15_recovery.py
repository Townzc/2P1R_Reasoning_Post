"""T8 Note 2 CPU checks. Temporary directories and in-memory ledgers only."""

from __future__ import annotations

import copy
import sqlite3
import tempfile
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as Bag
from unittest import TestCase, mock

from operations.p012 import a11_addendum15_recovery as app
from operations.p012.a11_addendum15 import Stop
from operations.p012.a11_addendum15_recovery import (
    a,
    attempt,
    c,
    funds,
    old,
    r,
    rec,
    rel,
)

NAME = rec.ORDER[1]
EV = ["greedy", "holdout500"]


def events(count=3, save=True):
    seq = [("CreateModelRequest", 0)]
    for i in range(count):
        seq.extend([("FwdBwdRequest", 101 + i), ("OptimStepRequest", 0)])
    if save:
        seq.append(("SaveWeightsRequest", 0))
    out = []
    for i, (name, length) in enumerate(seq):
        out.append(
            (
                i * 10,
                i * 10 + 9,
                name,
                dict(request_id=str(i), model_id="model", base_model=a.M4, token_count=length),
            )
        )
    return out


def widths(count=3):
    return [(list(range(8)), 101 + i, 60) for i in range(count)]


def add(prev, i, action, phase="training"):
    return dict(attempt=i, action=action, **rec.next_sources(prev, i, action, phase, EV))


def totals(db):
    spent = D("260")
    held = D(0)
    for price, hold in db.execute("select paid,held from jobs"):
        if price is None:
            held += D(hold)
        else:
            spent += D(price)
    return spent, held


def fixture():
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE jobs(id TEXT PRIMARY KEY, opened TEXT, forecast TEXT,held TEXT,prior_paid TEXT,"
        "prior_reserved TEXT,price_record TEXT,closed TEXT,paid TEXT)"
    )
    db.execute(
        "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,NULL,NULL)", (NAME, "old", "4", "6.0", "260", "0", "{}")
    )
    db.commit()
    return db


def change(db, i, previous, action, waste="0", cap="280"):
    req = dict(
        run_id=NAME, stage=1, forecast_usd="4", reserve_usd="6.0", forecast_tokens={"train": 5000000}
    )
    return funds.transition(db, req, i, previous, action, D(waste), "{}", "new", D(cap), totals)


def future(result):
    return Bag(result=lambda: result)


class TraceTests(TestCase):
    def test_one_unknown_transaction_and_void_prefix(self):
        z = rec.compare_trace(events(3, False), "model", widths(4), 2, False)
        self.assertEqual((z["forward"], z["optimizer"], z["returned"], z["trace_tokens"]), (3, 3, 2, 306))
        self.assertEqual(a.cost(dict(train=306, prefill=0, sample=0), r.PRICES), D("0.000225522"))
        with self.assertRaises(Stop):
            rec.compare_trace(events(3, False), "model", widths(4), 1, False)

    def test_complete_save_requires_both_replies(self):
        z = rec.compare_trace(events(), "model", widths(), 3, True)
        self.assertTrue(z["save_after_optimizer"])
        with self.assertRaises(Stop):
            rec.compare_trace(events(), "model", widths(), 2, True)
        with self.assertRaises(Stop):
            rec.compare_trace(events(2), "model", widths(), 2, True)

    def test_reject_early_save(self):
        seq = events()
        seq[-1] = (seq[-2][1] - 1, *seq[-1][1:])
        with self.assertRaises(Stop):
            rec.compare_trace(seq, "model", widths(), 3, True)

    def test_reject_changed_width_id_or_sequence(self):
        for kind in ("width", "id", "type", "order"):
            seq = events()
            if kind == "width":
                seq[1][3]["token_count"] += 1
            if kind == "id":
                seq[1][3]["request_id"] = seq[0][3]["request_id"]
            if kind == "type":
                seq[2] = (seq[2][0], seq[2][1], "SaveWeightsRequest", seq[2][3])
            if kind == "order":
                seq[2], seq[3] = seq[3], seq[2]
            with self.subTest(kind=kind), self.assertRaises(Stop):
                rec.compare_trace(seq, "model", widths(), 3, True)

    def test_save_return_lost_uses_optimizer_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            state = "tinker://former/weights/final"
            meta = dict(provider=dict(model="former", artifacts={"training": {"uri": state}}))
            client = mock.Mock()
            client.get_info.return_value.model_dump.return_value = dict(
                model_data={"model_name": a.M4}, is_lora=True, lora_rank=32, model_id="new"
            )
            client.save_weights_for_sampler.return_value = future(
                Bag(path="tinker://new/sampler_weights/final")
            )
            service = mock.Mock()
            service.create_training_client_from_state_with_optimizer.return_value = future(client)
            service.close.return_value = future(None)
            attempt.restore(root, meta, lambda: service)
            service.create_training_client_from_state_with_optimizer.assert_called_once_with(state)
            client.optim_step.assert_not_called()
            client.forward_backward.assert_not_called()
            client.save_weights_for_sampler.assert_called_once_with("final", ttl_seconds=60 * 86400)
            self.assertEqual(attempt.verify_restored(root, meta)["method"], "optimizer_load")
            other = copy.deepcopy(meta)
            other["provider"]["artifacts"]["training"]["uri"] += "X"
            with self.assertRaises(Stop):
                attempt.verify_restored(root, other)

    def test_existing_sampler_never_creates_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            meta = dict(
                provider=dict(
                    model="was",
                    artifacts=dict(
                        training={"uri": "tinker://was/weights/final"},
                        sampler={"uri": "tinker://was/sampler_weights/final"},
                    ),
                )
            )
            attempt.restore(root, meta, lambda: self.fail("No client needed"))
            self.assertEqual(attempt.verify_restored(root, meta)["method"], "already_saved")

    def test_exact_twenty_minutes(self):
        rec.quiet(500, 1200 * 10**9 + 500)
        with self.assertRaises(Stop):
            rec.quiet(500, 1200 * 10**9 + 499)

    def test_read_only_no_progress_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            rec.save(root / "TRAINING.json", {"returned": 1})
            stamp = rec.local_snapshot(root)
            self.assertEqual(stamp, rec.local_snapshot(root))
            rec.save(root / "next.json", {"returned": 2})
            self.assertNotEqual(stamp, rec.local_snapshot(root))
            rec.save(root / "COMPLETE.json", {"success": True})
            with self.assertRaises(Stop):
                rec.local_snapshot(root)


class InterruptionTests(TestCase):
    def test_training_then_evaluation(self):
        p = add(None, 0, "new")
        q = add(p, 1, "retrain")
        u = add(q, 2, "resample", "holdout500")
        self.assertEqual((u["fit"], u["sampler"], u["sources"]), (1, 1, dict(greedy=1, holdout500=2)))

    def test_early_panel_restarts_and_later_panel_remains_due(self):
        p = add(None, 0, "new")
        q = add(p, 1, "restore")
        u = add(q, 2, "resample", "greedy")
        self.assertEqual((u["fit"], u["sampler"], u["sources"]), (0, 1, dict(greedy=2, holdout500=2)))

    def test_two_training_failures_stop_at_third(self):
        p = add(None, 0, "new")
        q = add(p, 1, "retrain")
        z = add(q, 2, "retrain")
        self.assertEqual((z["fit"], z["sampler"]), (2, 2))
        with self.assertRaises(Stop):
            add(z, 3, "retrain")
        with self.assertRaises(Stop):
            rec.folder(NAME, 3)

    def test_two_evaluation_failures_no_completed_panel_repeated(self):
        p = add(None, 0, "new")
        q = add(p, 1, "resample", "holdout500")
        z = add(q, 2, "resample", "holdout500")
        self.assertEqual(z["sources"], dict(greedy=0, holdout500=2))
        with self.assertRaises(Stop):
            add(q, 2, "resample", "greedy")
        with self.assertRaises(Stop):
            add(q, 2, "retrain")

    def test_sample_partial_charge_and_no_scoring(self):
        events = [
            (0, 1, "sample dj", dict(request_id=key, prompt_length=20, max_tokens=4096))
            for key in ("a", "a", "b")
        ]
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(a, "score", side_effect=AssertionError),
        ):
            root = Path(tmp).resolve()
            calls = [dict(seed=17, prefill=20), dict(seed=18, prefill=20), dict(seed=17, sample=8)]
            (root / "greedy.calls.jsonl").write_bytes(b"".join(map(rel.pub.ev.encode, calls)))
            rec.save(root / "greedy/generation/raw.jsonl", {})
            (root / "greedy/generation/raw.jsonl").write_bytes(
                rel.pub.ev.encode(dict(sampling_seed=17, token_ids=[0] * 8, prompt_token_ids=[0] * 20))
            )
            req = dict(task="math", seed=17)
            proof = rec.eval_failure(req, root, "greedy", events)
            self.assertEqual(proof["tokens"], dict(train=0, prefill=40, sample=4104))
            self.assertEqual(proof["provider_requests"], 2)
            (root / "greedy/scores").mkdir()
            with self.assertRaises(Stop):
                rec.eval_failure(req, root, "greedy", events)

    def test_hold_before_new_fit_and_second_discard(self):
        with closing(fixture()) as db:
            y = change(db, 1, NAME, "retrain", "2.2")
            z = change(db, 2, y["job"], "retrain", "2.1")
            self.assertEqual(totals(db), (D("264.3"), D(6)))
            self.assertEqual(funds.job(db, y["job"])[4:6], ("262.2", "0"))
            self.assertEqual(funds.job(db, z["job"])[4:6], ("264.3", "0"))
            with self.assertRaises(Stop):
                change(db, 3, z["job"], "retrain", "0.2")
            with self.assertRaises(Stop):
                change(db, 1, NAME, "retrain", "2.2")

    def test_evaluation_retry_does_not_rebill_fit(self):
        with closing(fixture()) as db:
            self.assertIsNone(change(db, 1, NAME, "restore")["discard"])
            z = change(db, 2, NAME, "resample", "0.003")
            self.assertEqual(z["job"], NAME)
            self.assertEqual(totals(db), (D("260.003"), D(6)))
            self.assertEqual(funds.job(db, z["discard"])[8], "0.003")
            self.assertIsNone(funds.job(db, NAME)[8])

    def test_failed_reservation_rolls_back(self):
        with closing(fixture()) as db:
            db.execute("INSERT INTO jobs VALUES ('held','','','13','','','',NULL,NULL)")
            db.commit()
            with self.assertRaises(Stop), db:
                change(db, 1, NAME, "retrain", "2.2")
            self.assertIsNone(funds.job(db, NAME)[8])
            self.assertEqual(totals(db), (D(260), D(19)))

    def test_invalid_keys_and_nonzero_restore(self):
        with closing(fixture()) as db:
            with self.assertRaises(Stop):
                change(db, 1, "other", "restore")
            with self.assertRaises(Stop):
                change(db, 1, NAME, "restore", "1")
            with self.assertRaises(Stop):
                change(db, 1, NAME, "retrain", "3.7")
            with self.assertRaises(Stop):
                change(db, 1, NAME, "resample", "NaN")


class BudgetTests(TestCase):
    def test_288_boundary(self):
        self.assertEqual(funds.decide(3, D(282), D(0), D(6), D(288)), "admit")
        self.assertEqual(funds.decide(3, D("282.000000001"), D(0), D(6), D(288)), "exclude")
        self.assertEqual(funds.decide(3, D(281), D(1), D(6), D(288)), "wait")
        with self.assertRaises(Stop):
            funds.decide(1, D(0), D(0), D(6), D(289))

    def test_286_stage_two_boundary(self):
        self.assertEqual(funds.decide(2, D(269), D(0), D(11), D(288), peak=D(286)), "admit")
        self.assertEqual(
            funds.decide(2, D(269), D(0), D(11), D(288), peak=D("286.000000001")), "exclude_long"
        )
        self.assertEqual(funds.decide(2, D(269), D(0), D(11), D(280), peak=D(284)), "wait")
        self.assertEqual(
            funds.decide(2, D(269), D(0), D(11), D(280), peak=D(284), trigger=D(280)), "exclude_long"
        )

    def test_projection_with_abandoned_training(self):
        rule = funds.projection(D("261.840832113"), funds.forecast_inputs())
        self.assertEqual(D(rule["peak_usd"]), D("283.956039173"))
        self.assertEqual(D(rule["total_usd"]), D("283.440832113"))
        self.assertEqual([z["run_id"] for z in rule["rows"]], list(rec.ORDER[4:]))

    def test_original_science_stays_pinned(self):
        self.assertEqual(old.verify(rec.BASE), list(rec.ORDER))
        self.assertEqual(app.packet()["REQUESTS.json"], (r.REVIEW / "REQUESTS.json").read_bytes())
        self.assertEqual(rec.review(rec.BASE, app.ORIGINAL), app.ORIGINAL)
        self.assertEqual(old.ledger.CAP, D(280))


class ReplayTests(TestCase):
    def test_offline_replay_after_retraining_and_panel_retry(self):
        """Read the retained fit and the two panels from their own attempts. No model loaded."""
        req = r.template(r.job(NAME))
        g = dict(release=rec.BASE, run_id=NAME)
        bound = dict(evaluations=dict(greedy={}, holdout500={}))
        plan = dict(
            attempt=2,
            fit=1,
            sampler=1,
            sources=dict(greedy=1, holdout500=2),
            ledger=dict(job=NAME + "_recovery1", covered_usd=req["reserve_usd"], discarded_usd="0.01"),
        )
        prev = dict(ledger=dict(discarded_usd="2.496474002"))
        usage = dict(train=req["forecast_tokens"]["train"], prefill=40, sample=10)
        used = a.cost(usage, r.PRICES)
        check_eval = dict(prefill=20, sample=5)
        result = dict(
            run_id=NAME, tokens=usage, upper_usd=str(used), evaluations={k: check_eval for k in EV}
        )

        def train(root, bd, base, files):
            self.assertEqual(root, rec.folder(NAME, 1))
            files["TRAIN.jsonl"] = b"training fixture"
            return usage["train"], "offline sampler"

        def panel(path, spec, tok, renderer):
            self.assertEqual(path.parent, rec.folder(NAME, plan["sources"][path.name]))
            self.assertEqual(spec["sampler_path"], "offline sampler")
            return check_eval, check_eval, b"evaluation fixture"

        from contextlib import ExitStack

        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:

            def patch(obj, field, value):
                stack.enter_context(mock.patch.object(obj, field, value))

            patch(a, "RUNS", Path(tmp).resolve())
            root = rec.folder(NAME, 2)
            rec.save(root / "RESULT.json", result)
            rec.save(
                root / "COMPLETE.json",
                dict(success=True, result_sha256=a.sha256_file(root / "RESULT.json")),
            )
            patch(funds, "read_db", lambda: sqlite3.connect(":memory:"))
            patch(funds, "job", lambda db, key: key)
            patch(funds, "prove_row", lambda *args, **kwargs: dict(upper_usd=str(used)))
            patch(
                attempt,
                "verify_chain",
                lambda *args: (plan, [prev, plan], {"VOID_TRAIN_1.jsonl": b"void fixture"}, None),
            )
            patch(old, "base_request", lambda *args: dict(run_id=NAME))
            patch(a.old, "load_renderer", lambda *args: (None, None))
            patch(a.old, "run", lambda *args, **kw: self.fail("No training or sampling in replay"))
            patch(rel, "training", train)
            patch(rel, "evaluation", panel)
            data = attempt.replay(req, bound, g, "b" * 40, 2)
            self.assertEqual(data, attempt.replay(req, bound, g, "b" * 40, 2))
            self.assertEqual(data["VOID_TRAIN_1.jsonl"], b"void fixture")
            import json

            z = json.loads(data["RESULT.json"])
            self.assertEqual(D(z["total_with_interruptions_usd"]), used + D("2.506474002"))
            self.assertEqual(z["recovery_sha256"], c.digest(data["RECOVERY.json"]))
            result["tokens"]["sample"] += 1
            (root / "RESULT.json").write_bytes(rel.encode(result))
            (root / "COMPLETE.json").write_bytes(
                rel.encode(dict(success=True, result_sha256=a.sha256_file(root / "RESULT.json")))
            )
            with self.assertRaises(Stop):
                attempt.replay(req, bound, g, "b" * 40, 2)

    def test_locked_original_prevents_recovery(self):
        import fcntl

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(rec, "HERE", Path(tmp).resolve()),
            mock.patch.object(app, "verify"),
            mock.patch.object(old, "prior_t6"),
            mock.patch.object(a, "verify_sources"),
            mock.patch.object(app, "resolve", return_value=({}, {})),
            mock.patch.object(r, "private_binding"),
            mock.patch.object(app, "start") as start,
        ):
            with (rec.HERE / (NAME + ".lock")).open("a+") as writer:
                fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):
                    app.main("recover", "b" * 40, NAME)
                start.assert_not_called()

    def test_no_fresh_stage_one_or_duplicate_gsm_p(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(a, "RUNS", Path(tmp).resolve()),
            mock.patch.object(r, "OUT", Path(tmp).resolve()),
            mock.patch.object(c, "refresh") as network,
        ):
            for n, i in [(NAME, 0), (rec.ORDER[2], 1)]:
                with self.assertRaises(Stop):
                    app.start(r.template(r.job(n)), None, None, "b" * 40, None, i)
            network.assert_not_called()

    def test_original_client_can_disconnect_during_evaluation_after_returning(self):
        events = [
            (0, 1, "sample dj", dict(request_id=k, prompt_length=n, max_tokens=4096))
            for k, n in [("one", 25), ("two", 39), ("two", 39)]
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            row = dict(sampling_seed=17, token_ids=[0] * 9, prompt_token_ids=[0] * 39)
            raw = root / "greedy/generation/raw.jsonl"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(rel.pub.ev.encode(row))
            req = dict(run_id=NAME, task="math", seed=17)
            proof = rec.eval_failure(req, root, "greedy", events)
            self.assertEqual(proof["tokens"], dict(train=0, prefill=64, sample=4105))
            rec.save(root / "ATTEMPT.json", {})
            with self.assertRaises(Stop):
                rec.eval_failure(req, root, "greedy", events)
