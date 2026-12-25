"""Synthetic CPU checks. All sampling and tokenization objects are local fakes."""
from contextlib import ExitStack, closing, redirect_stdout
import datetime as dt
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from operations.p012 import a11_note1_t0_live as op

t = op.t
NOW = dt.datetime(2026, 12, 25, 15, tzinfo=dt.timezone.utc)


def doc(**changes):
    data = dict(teacher=t.TEACHER, verified_at_utc=NOW.isoformat(),
                prices_per_million={"prefill": "0.3", "sample": "0.807"},
                charged_usd="0", reserved_usd="0", price_source_sha256="a"*64, ledger_source_sha256="b"*64)
    return {**data, **changes}


def bank(stage, count):
    rows = [dict(parent_id=f"synthetic_{i}", solution="original", problem="X", raw_problem="X", gold="Y")
            for i in range(count)]
    reqs = [dict(id=s["parent_id"], prompt_token_ids=[1, 2, i],
                 attempts=[t.parameters(stage, i, a) for a in range(1, 5)])
            for i, s in enumerate(rows, op.PRIOR[stage]+1)]
    return rows, reqs


def sample(req, a):
    return {**{k:v for k, v in req.items() if k != "attempts"}, **req["attempts"][a-1],
            "token_ids": [5, 6], "sequence_id": "synthetic", "finish_reason": "stop",
            "text": "solution", "prompt_cache_hit_tokens": 1}


class T0Live(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(redirect_stdout(StringIO()))
        self.stack.enter_context(patch.object(op, "now", return_value=NOW))
        self.stack.enter_context(patch.object(op, "WORK", self.root))
        self.connector = self.stack.enter_context(patch.object(op, "connect", return_value=sample))
        self.db = self.stack.enter_context(closing(sqlite3.connect(self.root / "journal.sqlite")))
        op.db_setup(self.db)
        self.receipt = t.data.read(t.data.checked(op.CHECKS, op.CHECKS_SHA))

    def journal(self, admission=doc()):
        return op.Journal(self.db, self.receipt, admission, self.stack, None)

    def test_admission_day_digest_and_rates(self):
        self.assertEqual(op.admission(doc(), NOW), doc())
        for d in (doc(teacher="unregistered"), doc(reserved_usd="-1"),
                  doc(verified_at_utc=(NOW - dt.timedelta(days=1)).isoformat()),
                  doc(verified_at_utc=(NOW + dt.timedelta(seconds=1)).isoformat()),
                  doc(price_source_sha256="no evidence"), doc(ledger_source_sha256=""),
                  doc(prices_per_million={"sample":0, "prefill":1}), doc(charged_usd="NaN"),
                  doc(unknown_field="unexpected")):
            with self.assertRaises((op.Stop, ValueError)):
                op.admission(d, NOW)
        budget = op.projection(self.receipt, doc(), Decimal(0), {})
        self.assertEqual(Decimal(budget["projected_remaining_usd"]), Decimal("9.429238350"))
        rates = doc(prices_per_million={"prefill": "0.6", "sample": "1.614"})
        changed = op.projection(self.receipt, rates, Decimal(1), {})
        self.assertEqual(Decimal(changed["ledger_plus_forecast_x1_5_usd"]), Decimal("29.287715050"))
        with self.assertRaises(ValueError):
            self.journal(doc(charged_usd="225", reserved_usd="1")).start({})
        self.connector.assert_not_called()

    def test_sdk_request(self):
        _, reqs = bank("long", 1)
        sdk = SimpleNamespace(SamplingParams=dict, ModelInput=SimpleNamespace(from_ints=list))
        sampler, tok = Mock(), Mock()
        tok.decode.return_value = "solution"
        seq = SimpleNamespace(stop_reason="stop", tokens=[5, 6], sequence_id="synthetic")
        sampler.sample.return_value.result.return_value = SimpleNamespace(sequences=[seq], prompt_cache_hit_tokens=1)
        self.assertEqual(op.sdk_sample(sdk, sampler, tok, reqs[0], 2), sample(reqs[0], 2))
        sampler.sample.assert_called_once_with([1, 2, 571], num_samples=1,
            sampling_params=dict(max_tokens=4096, temperature=.7, top_p=1., top_k=-1, seed=2303, stop=[248046]))

    def test_durable_then_score_order_shrinking_and_skip(self):
        rows, reqs = bank("long", 24)
        j = self.journal()

        def choose(stage, src, req, r, *_):
            # A separate read-only connection sees the whole wave before the first decision.
            self.assertEqual(op.status()["unresolved"], 0)
            if r["question_number"] == 571 or (r["question_number"] == 572 and r["attempt"] < 2):
                return None
            return src

        with patch.object(t, "chosen_row", side_effect=choose), patch.object(op, "NEW", 18):
            selected, skipped = op.generate(j, "long", rows, reqs, None, None)
            self.assertEqual((selected, skipped), (rows[1:19], []))
            self.assertEqual([a[0] for a in self.db.execute("SELECT count(*) FROM calls GROUP BY wave ORDER BY wave")],
                             [16, 2, 1, 1, 3])
            self.assertEqual(len(j.records("long")), 23)
            self.assertEqual(j.paid, t.usage_cost(3*23, 2*23, doc()["prices_per_million"]))
            replay = self.journal(None)
            self.assertEqual(op.generate(replay, "long", rows, reqs, None, None), (selected, skipped))
            self.connector.assert_called_once()
            self.db.execute("UPDATE calls SET raw_sha='bad' WHERE wave=1 AND slot=2")
            with self.assertRaisesRegex(op.Stop, "hash"):
                op.generate(self.journal(None), "long", rows, reqs, None, None)

    def test_stop_on_missing_response_no_duplicate_charge(self):
        def partial(req, attempt):
            if req["id"] == "synthetic_1":
                raise RuntimeError("connection lost")
            return sample(req, attempt)
        self.connector.return_value = partial
        j = self.journal()
        rows, reqs = bank("long", 3)
        with patch.object(t, "chosen_row") as choose, self.assertRaisesRegex(op.Stop, "Incomplete SDK wave"):
            op.generate(j, "long", rows, reqs, None, None)
        choose.assert_not_called()
        state = op.status()
        self.assertEqual((state["returned"], state["unresolved"]), (2, 1))
        self.assertEqual(Decimal(state["unresolved_maximum_usd"]), t.usage_cost(3, 4096, doc()["prices_per_million"]))
        with self.assertRaisesRegex(op.Stop, "Unresolved paid calls"):
            self.journal()
        self.connector.assert_called_once()

    def test_saved_before_interruption_reuses_wave_preserves_prices(self):
        rows, reqs = bank("long", 17)
        j = self.journal()
        j.responses("long", reqs[:16], 1, {})
        j.finish("interrupted", "simulated failure after last reply")
        rates = {"prefill":"1.2", "sample":"3"}
        second = self.journal(doc(prices_per_million=rates))
        with patch.object(t, "chosen_row", side_effect=lambda stage, src, *a: src), patch.object(op, "NEW", 17):
            self.assertEqual(op.generate(second, "long", rows, reqs, None, None)[0], rows)
        self.assertEqual(op.status()["returned"], 17)
        self.assertEqual(second.paid, j.paid+t.usage_cost(3, 2, rates))
        self.assertEqual(Decimal(second.usage("long", second.records("long"))[1]["uncached_upper_usd"]), second.paid)
        second.finish("interrupted", "second interruption")
        with self.assertRaisesRegex(op.Stop, "retry exhausted"):
            self.journal().start({})

    def test_scientific_stop_not_retried(self):
        rows, reqs = bank("long", 1)
        j = self.journal()
        with patch.object(t, "chosen_row", return_value=None), self.assertRaisesRegex(op.Stop, "Insufficient"):
            op.generate(j, "long", rows, reqs, None, None)
        j.finish("stopped", "insufficient")
        with self.assertRaisesRegex(op.Stop, "Scientific stop"):
            self.journal().start({})

    def test_fallback_26_ok(self):
        rows, reqs = bank("concise", 26)
        with patch.object(op, "NEW", 26), patch.object(t, "chosen_row", return_value=None):
            self.assertEqual(op.generate(self.journal(), "concise", rows, reqs, None, None),
                             (rows, list(range(513, 539))))

    def test_fallback_27_stops(self):
        rows, reqs = bank("concise", 50)
        with patch.object(t, "chosen_row", return_value=None), self.assertRaisesRegex(op.Stop, "26 concise"):
            op.generate(self.journal(), "concise", rows, reqs, None, None)
        self.assertEqual(op.status()["returned"], 32*4)
        self.assertEqual(op.status()["progress"]["concise"]["fallback_rows"], 32)

    def test_budget_guard_each_wave_before_dispatch(self):
        j = self.journal()
        _, reqs = bank("long", 1)
        j.start({})
        j.paid = Decimal("239.997")
        with self.assertRaisesRegex(ValueError, "uncached"):
            j.responses("long", reqs, 1, {})
        self.assertEqual(op.status()["returned"], 0)

    def test_replay_only_and_deadline_do_not_create_sessions(self):
        with self.assertRaisesRegex(op.Stop, "Offline replay"):
            self.journal(None).start({})
        with patch.object(op, "DEADLINE", NOW), self.assertRaisesRegex(op.Stop, "closed"):
            self.journal().start({})
        self.connector.assert_not_called()

    def test_complete_long_concise_and_offline_replay(self):
        # Keep the reviewed consume/complete functions intact on a miniature paired dataset.
        receipt = dict(self.receipt)
        base = self.root / "bank"
        base.mkdir()
        self.stack.enter_context(patch.multiple(t, PREFIX=1, PRIOR_QUESTIONS=1, TARGET=3, A6=base, A7=base))
        self.stack.enter_context(patch.multiple(op, NEW=2, BANK=base, PRIOR={"long":1, "concise":1}))
        sources, reqs = bank("long", 3)
        _, rewrites = bank("concise", 2)
        prefix = [dict(sources[0], parent_id="reused")]
        blobs = {"sources.jsonl": [*prefix, *sources], "long_512.jsonl": prefix,
                 "long_requests.jsonl": reqs, "long.jsonl": prefix, "concise.jsonl": prefix}
        for name, rows in blobs.items():
            (base / name).write_bytes(t.serialize(rows))
        receipt["private_sha256"] = {k:t.sha256_file(base/k) for k in blobs}
        manifest = base / "MANIFEST.json"
        manifest.write_text(op.encode(dict(files=receipt["private_sha256"])))
        self.stack.enter_context(patch.object(t, "PINS", {manifest:t.sha256_file(manifest)}))
        self.stack.enter_context(patch.object(t, "prompt", side_effect=lambda stage, i, *a: rewrites[i-2]))
        self.stack.enter_context(patch.object(t, "supervised", return_value={"synthetic": True}))
        self.stack.enter_context(patch.object(t, "teacher", return_value=(None, None, None)))
        self.stack.enter_context(patch.object(op, "source_bank", return_value=(sources, reqs)))
        self.stack.enter_context(patch.multiple(op.students, prior_asset=Mock(), asset8=Mock(),
            paired_inputs=Mock(), rendering_audit=Mock(return_value={"synthetic":True})))

        def choose(stage, row, req, r, *_):
            if stage == "concise" and r["row_number"] == 3:
                return None
            return dict(row, solution=stage)
        with patch.object(t, "chosen_row", side_effect=choose):
            first = op.execute(receipt, doc())
            self.assertFalse(first["training_admitted"])
            self.assertEqual(op.execute(receipt, None), first)
            self.connector.assert_called_once()
        report = json.loads((self.root / "release/REPORT.json").read_bytes())
        self.assertEqual(report["complete_concise"]["fallback_positions"], [3])
        self.assertEqual(report["complete_long"]["processed"], 3)
        self.assertEqual(len(report["student_tokens"]), 2)
        self.assertEqual(op.status()["returned"], 7)
        self.assertNotIn(str(self.root), op.encode(report))
        with self.assertRaisesRegex(op.Stop, "Frozen output changed"):
            op.freeze(self.root / "release/REPORT.json", b"changed")
