"""Offline checks for T1/T2 requests and the 500-question continuation gate."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.p012 import a11_addendum9_t12 as t


def rows():
    questions, raw, labels = [], [], []
    for i in range(500):
        stop = i < 475
        box = i < 452 or not stop
        questions.append(dict(id=i))
        raw.append(dict(id=i, draw=0, sampling_seed=i+17, finish_reason="stop" if stop else "length",
                        length_capped=not stop, stopped_on_terminator=stop, string_stop=False,
                        text=r"\boxed{5}" if box else r"\boxed{5"))
        labels.append(dict(id=i, draw=0, answer="5" if box else None, metric="math_verify", correct=i < 200))
    return questions, raw, labels


class ReviewTests(unittest.TestCase):
    def test_exact_grid_and_pending(self):
        training = [t.request(track, kind, arm, seed)
                    for track in ("T1", "T2") for kind in ("long", "concise")
                    for arm in ("L", "P", "R") for seed in (17, 29)]
        self.assertEqual(len(set(r["run_id"] for r in training)), 24)
        for r in training:
            p = r["cell"] == "P"
            self.assertEqual(r["rank"], 32)
            self.assertEqual(r["dose"]["effective_batch"], 8)
            self.assertEqual(r["dose"]["expected_updates"], 128 if r["cell"] == "L" else 1024)
            self.assertEqual(r["dataset"]["rows"], 4096 if p else 512)
            self.assertEqual(r["dataset"]["sha256"] is None, p)
            self.assertEqual(r["post"]["seed"], r["seed"])
            self.assertEqual((r["post"]["questions"], r["post"]["n"], r["post"]["temperature"]), (5000, 1, 0))
            self.assertIn("T0_4096_frozen_and_reviewed", r["prerequisites"])
            self.assertEqual("T2-0_passed" in r["prerequisites"], r["track"] == "T2")
            self.assertFalse(r["forecast"]["admitted"])
            self.assertFalse(r["enable_thinking"])
            self.assertEqual(r["learning_rate"], t.RATES[r["model"]])
        self.assertEqual(t.baseline_request()["questions"], 500)
        self.assertIsNone(t.baseline_request()["sampler_path"])
        self.assertEqual(t.baseline_request()["renderer"], "qwen3_disable_thinking")
        for args in [("T2", "long", "K8", 17), ("T1", "short", "L", 17),
                     ("T2", "long", "L", 42), ("T3", "long", "L", 17)]:
            with self.assertRaises(ValueError):
                t.request(*args)

    def test_frozen_prefix(self):
        inputs = t.paired_inputs()
        self.assertEqual([len(v) for v in inputs.values()], [512, 512])
        with TemporaryDirectory() as tmp:
            hashes = {}
            for kind, (path, digest) in t.FROZEN.items():
                (Path(tmp)/path.name).write_bytes(path.read_bytes())
                hashes[kind] = digest
            with self.assertRaisesRegex(ValueError, "Incomplete T0"):
                t.paired_inputs(tmp, hashes)
            hashes["long"] = "0"*64
            with self.assertRaisesRegex(ValueError, "Binding mismatch"):
                t.paired_inputs(tmp, hashes)

    def test_bind_requires_matching_data_review(self):
        hashes = {kind: pair[1] for kind, pair in t.FROZEN.items()}
        for review in ({"verdict": "accepted"}, {"verdict": "changes_required"},
                       {"verdict": "accepted", "long_sha256": hashes["long"], "concise_sha256": "0"*64}):
            with self.assertRaisesRegex(ValueError, "Need T0 review"):
                t.bind_frozen("T1", "missing", hashes, review)

    def test_no_paid_admission(self):
        self.assertTrue(t.admission(200, 10, 20)["within_cap"])
        self.assertFalse(t.admission(200, "10.000001", 20)["within_cap"])
        for value in ("NaN", "Infinity", -1, 0):
            with self.assertRaises(ValueError):
                t.admission(0, 0, value)
        self.assertFalse(t.baseline_request()["forecast"]["admitted"])

    def test_gate_boundaries(self):
        for n in (200, 425):
            self.assertTrue(t.gate_counts(n, 475, 452)["continue_T2"])
        for triple in [(199, 500, 500), (426, 500, 500), (210, 474, 474), (210, 475, 451), (210, 0, 0)]:
            self.assertFalse(t.gate_counts(*triple)["continue_T2"])
        for triple in [(0, 300, 301), (True, 300, 300), (1, 501, 1)]:
            with self.assertRaises(ValueError):
                t.gate_counts(*triple)

    def test_capped_boxes_never_count(self):
        q, raw, labels = rows()
        self.assertTrue(t.gate_rows(q, raw, labels)["continue_T2"])
        raw[451]["text"], labels[451]["answer"] = r"\boxed{5", None
        result = t.gate_rows(q, raw, labels)
        self.assertFalse(result["continue_T2"])
        self.assertEqual(result["boxed_among_normal"], 451)

    def test_gate_rejects_mismatches(self):
        for key, value in (("id", 1), ("draw", 1), ("sampling_seed", 18), ("text", r"\boxed{}"),
                           ("length_capped", True), ("stopped_on_terminator", False)):
            q, raw, labels = rows()
            raw[0][key] = value
            with self.assertRaises(ValueError):
                t.gate_rows(q, raw, labels)
        q, raw, labels = rows()
        with self.assertRaises(ValueError):
            t.gate_rows(q, raw[:-1], labels)


if __name__ == "__main__":
    unittest.main()
