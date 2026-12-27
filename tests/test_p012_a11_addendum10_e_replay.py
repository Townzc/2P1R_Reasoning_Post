"""Regression tests for closeout with the outer rows already present."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest import TestCase

from operations.p012 import a11_addendum10_e_replay as fix
from operations.p012.a11_addendum10_e_replay import co, e


def store(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(obj, sort_keys=True).encode()
    path.write_bytes(raw)
    return co.digest(raw)


def row_path(base, row, tag="one"):
    run = e.q.tr.run_id(row["model"], row["task"], row["draw"], row["arm"], row["lr"])
    return base / "rows" / (run + "_" + tag) / str(row["epoch"]) / "row.json"


def fixture(base):
    observed = {}
    for t, rates in co.RATES.items():
        for m in co.MODELS:
            val = 200 if m == "qwen_instruct" else 199
            store(
                base / "rows" / f"base_{m}_{t}" / "baseline.json",
                dict(task=t, model=m, epoch=0, val_correct=val),
            )
            # A tie at the low edge for R, a high edge for L and K8, interior for P.
            counts = {
                "R": [200, 200, 160],
                "L": [101, 145, 190],
                "P": [100, 190, 150],
                "K8": [151, 182, 193],
            }
            rows = []
            for k, epochs in co.EPOCHS.items():
                for r, n in zip(rates, counts[k], strict=True):
                    for epoch in epochs:
                        row = dict(
                            task=t,
                            model=m,
                            draw=e.FIRST,
                            arm=k,
                            lr=r,
                            epoch=epoch,
                            val_correct=n if epoch == epochs[-1] else 500,
                        )
                        store(row_path(base, row), row)
                        rows.append(row)
            for k, epochs in co.EPOCHS.items():
                d = e.q.boundary(t, m, k, rows)
                if t == "math":
                    d = e.amend(d, e.rule(e.initial(t, m, rows), val))
                digest = store(base / "decisions" / f"{t}_{m}_{k}.json", d)
                extra = d["extra_lr"]
                for draw in co.DRAWS:
                    for rate in rates + ((extra,) if extra else ()):
                        for ep in epochs:
                            good = d["validation_correct"].get(str(rate), 500)
                            observed[t, m, draw, k, rate, ep] = dict(
                                val_correct=good,
                                boundary_sha256=digest if rate == extra else None,
                            )
                            if rate == extra:
                                row = dict(
                                    task=t,
                                    model=m,
                                    draw=draw,
                                    arm=k,
                                    lr=rate,
                                    epoch=ep,
                                    val_correct=good,
                                )
                                store(row_path(base, row), row)
    return observed


class Replay(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rows = fixture(self.root)
        self.name = "math_qwen_instruct_R.json"
        self.path = self.root / "decisions" / self.name

    def test_reproduces_original_failure(self):
        with self.assertRaisesRegex(
            ValueError, "Need exactly the original three validation counts"
        ):
            e.expected_grid(self.root, self.rows)
        self.assertEqual(fix.grid(self.root, self.rows), set(self.rows))
        checks = fix.decisions(self.root)
        self.assertEqual(len(checks), 16)
        self.assertTrue(checks[self.name]["suppressed"])
        self.assertIsNone(checks[self.name]["extra_lr"])
        self.assertEqual(checks["math_llama_instruct_R.json"]["extra_lr"], 1e-7)
        self.assertEqual(checks["math_qwen_instruct_L.json"]["extra_lr"], 1e-5)
        self.assertEqual(checks["gsm8k_qwen_instruct_R.json"]["extra_lr"], 3e-7)

    def test_no_feedback_into_validation(self):
        before = fix.decisions(self.root)
        changed = 0
        for f in (self.root / "rows").glob("*_math_20261203_*/*/row.json"):
            row = json.loads(f.read_bytes())
            if row["lr"] in co.RATES["math"]:
                continue
            row.update(val_correct=0, greedy={"should_never_be_read": True})
            store(f, row)
            changed += 1
        self.assertGreater(changed, 0)
        self.assertEqual(fix.decisions(self.root), before)

    def test_unmodified_decision_when_no_fourth_rate(self):
        d = json.loads(self.path.read_bytes())
        self.assertIsNone(fix.original(self.root, self.name, d))
        self.assertIsNone(fix.verify_decision(self.root, self.name, d))

    def test_missing_extension_rejected(self):
        del self.rows["math", "qwen_instruct", 20261204, "L", 1e-5, 2]
        with self.assertRaisesRegex(ValueError, "Missing or unbound endpoint"):
            fix.grid(self.root, self.rows)

    def test_wrong_digest_rejected(self):
        self.rows["math", "llama_instruct", 20261203, "R", 1e-7, 16][
            "boundary_sha256"
        ] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Missing or unbound endpoint"):
            fix.grid(self.root, self.rows)

    def test_unauthorized_lower_edge_rejected(self):
        self.rows["math", "qwen_instruct", 20261203, "R", 1e-7, 16] = dict(
            val_correct=500, boundary_sha256="0" * 64
        )
        with self.assertRaisesRegex(ValueError, "Unadmitted or missing"):
            fix.grid(self.root, self.rows)

    def test_missing_or_duplicate_initial_rejected(self):
        f = next(
            (self.root / "rows").glob(
                "*_qwen_instruct_math_20261203_l_lr3em06_*/*/row.json"
            )
        )
        x = json.loads(f.read_bytes())
        duplicate = row_path(self.root, x, tag="duplicate")
        store(duplicate, x)
        with self.assertRaisesRegex(ValueError, "Duplicate E row"):
            fix.grid(self.root, self.rows)
        f.unlink()
        duplicate.unlink()
        with self.assertRaisesRegex(ValueError, "Need all 12"):
            fix.grid(self.root, self.rows)

    def test_tampered_validation_rejected(self):
        self.rows["math", "qwen_instruct", 20261203, "P", 1e-6, 2]["val_correct"] += 1
        with self.assertRaises(ValueError):
            fix.grid(self.root, self.rows)

    def test_changed_baseline_rejected(self):
        b = self.root / "rows/base_qwen_instruct_math/baseline.json"
        obj = json.loads(b.read_bytes())
        obj["val_correct"] -= 1
        store(b, obj)
        with self.assertRaises(ValueError):
            fix.grid(self.root, self.rows)

    def test_tampered_decision_rejected_and_bindings_restored(self):
        check = e.verify_decision
        previous = co.expected_grid
        original = e.q.boundary
        obj = json.loads(self.path.read_bytes())
        obj["rule_e"]["suppressed"] = False
        store(self.path, obj)
        with self.assertRaises(ValueError), fix.closeout():
            co.expected_grid(self.root, self.rows)
        self.assertIs(co.expected_grid, previous)
        self.assertIs(e.verify_decision, check)
        self.assertIs(e.q.boundary, original)
