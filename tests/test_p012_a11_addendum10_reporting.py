"""CPU rehearsal of publication tables on synthetic S1 and S2 outcomes."""
import json
import unittest
from unittest.mock import patch

from experiments.p012 import a11_addendum10_data as data
from operations.p012 import a11_addendum10_analysis as analysis
from operations.p012 import a11_addendum10_reporting as reporting
from operations.p012.a11_addendum9_evidence import SENSITIVE


def labels(n, correct, boxed):
    return dict(greedy={i: int(i < correct) for i in range(n)},
                boxed={i: int(i < boxed) for i in range(n)})


def rehearsal():
    refs = {(model, n, epochs): labels(analysis.c1.N[analysis.TASKS[model]], 500, 1000)
            for model, n, epochs in analysis.OLD}
    rows = []
    for cell in data.grid_rows():
        row = data.identity(*cell)
        if row["block"] == "S1":
            q = analysis.c1.N[row["task"]]
            if row["n"] == 16:
                row.update(labels(q, 0, 0))
            else:
                row.update(labels(q, 499 if row["n"] == 128 else 650, 1000))
        else:
            row["val_correct"] = {1e-6: 123, 3e-6: 123, 1e-5: 90}[row["lr"]]
            if row["lr"] == 1e-6:
                row.update(labels(5000, {(32, 2): 500, (32, 16): 650, (256, 2): 700}
                                  [row["n"], row["epochs"]], 1000))
        rows.append(row)
    with patch.object(analysis.c1, "REPLICATES", 12):
        return rows, analysis.analyze(rows, refs)


class ReportingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.report = rehearsal()
        cls.uptime = dict(instance_hours=58.25, instance_seconds=209700.0, block_wall_hours=2.125,
                          observed_utc="2026-12-25T12:00:00Z", method="private-source", deferred=[])
        cls.ledger = dict(used_hours=51.125, by_block={"S1": {"hours": 1.375}, "S2": {"hours": 1.625}},
                          uptime=cls.uptime)

    def readme(self, block):
        result = reporting.render(block, self.report, self.rows, self.ledger)
        self.assertEqual(list(result), ["README.md"])
        self.assertIsInstance(result["README.md"], bytes)
        self.assertIsNone(SENSITIVE.search(result["README.md"]))
        text = result["README.md"].decode()
        self.assertIn("Review pending", text)
        self.assertIn("independent review of each run", text)
        self.assertIn("20261217", text)
        self.assertNotIn("private-source", text)
        replay = json.loads(json.dumps(self.report))
        self.assertEqual(result, reporting.render(block, replay, self.rows, self.ledger, self.uptime))
        return text

    def test_s1_controls_and_caution(self):
        text = self.readme("S1")
        self.assertIn("before the deterministic settings", text)
        self.assertIn("below 3 percentage points in absolute value", text)
        self.assertEqual(text.count(" | 2† | "), 18)
        self.assertEqual(text.count(" | 16 | "), 15)
        self.assertEqual(text.count("× 2† − "), 9)
        self.assertEqual(text.count("× 2† |"), 15)
        self.assertNotIn("1024 × 2", text)
        self.assertIn("| 16 | 16 | 0/5000 | 0.00 | 0.00 | — |", text)
        self.assertIn("| 128 × 16 − 128 × 2† | -0.02 [", text)
        self.assertIn("| S1 | 1.3750 | 51.1250 | 2.1250 | 58.2500 |", text)
        self.assertNotIn("holdout500", text)

    def test_s2_ties_validation_only_and_pooled_statistics(self):
        text = self.readme("S2")
        self.assertIn("| S2 | 1.6250 | 51.1250 | 2.1250 | 58.2500 |", text)
        self.assertEqual(text.count("| 123 | 123 | 90 | 1e-06 |"), 9)
        self.assertIn("| 32 × 16 | 13.00 |", text)
        self.assertIn("| 32 × 16 − 32 × 2 | +3.00 [", text)
        self.assertIn("| clear |", text)
        self.assertNotIn("2†", text)

    def test_required_timing_and_explicit_source(self):
        ledger = {k: v for k, v in self.ledger.items() if k != "uptime"}
        self.assertEqual(reporting.render("S1", self.report, self.rows, ledger, self.uptime),
                         reporting.render("S1", self.report, self.rows, self.ledger))
        for uptime in (None, {}, dict(self.uptime, block_wall_hours=-0.5),
                       dict(self.uptime, instance_hours=float("inf")), dict(self.uptime, instance_hours=True)):
            with self.subTest(uptime=uptime), self.assertRaises(ValueError):
                reporting.render("S1", self.report, self.rows, ledger, uptime)

    def test_mismatched_or_incomplete_inputs(self):
        for block in ("S1", "S2"):
            with self.assertRaises(ValueError):
                reporting.render(block, dict(self.report, review="approved"), self.rows, self.ledger)
            with self.assertRaises(ValueError):
                reporting.render(block, self.report, [], self.ledger)
            altered = list(self.rows)
            i = next(i for i, row in enumerate(altered) if row["block"] == block and row.get("greedy"))
            altered[i] = dict(altered[i], **labels(5000, 7, 7))
            with self.assertRaises(ValueError):
                reporting.render(block, self.report, altered, self.ledger)

    def test_restart_marker_only_relaxes_wall_measurements(self):
        import copy
        uptime = dict(instance_hours=0.75,block_wall_hours=None,timing_missing="restart_or_unavailable_clock")
        text = reporting.timing("S1",self.ledger,uptime)
        self.assertIn("missing | 0.7500",text)
        self.assertIn("GPU hours remain recorded",text)
        with self.assertRaises(ValueError):
            reporting.timing("S1",self.ledger,dict(instance_hours=None,block_wall_hours=None))
        bad = copy.deepcopy(self.ledger)
        bad["by_block"]["S1"]["hours"] = None
        with self.assertRaises(ValueError):
            reporting.timing("S1",bad,uptime)

if __name__ == "__main__":
    unittest.main()
