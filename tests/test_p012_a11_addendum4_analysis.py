from copy import deepcopy
from pathlib import Path
import unittest

from analysis.p012_registered import bootstrap_delta
from operations.p012 import a11_addendum4_analysis as analysis


class Addendum4AnalysisTests(unittest.TestCase):
    def test_crossfit_uses_file_position_and_smallest_rate_on_ties(self):
        order = ["z9", "a", "x", "b", "w", "c", "v"]
        low, center, high = analysis.RATES
        table = {lr: {} for lr in analysis.RATES}
        for i, key in enumerate(order):
            table[low][key] = table[high][key] = i % 2 == 0
            table[center][key] = i % 2 != 0
        scores, selection = analysis.crossfit(table, order)
        self.assertEqual(list(scores), order)
        self.assertEqual(sum(scores.values()), 0)
        self.assertEqual(selection, {"odd_questions": 4, "even_questions": 3,
                                     "selected_on_odd_applied_to_even": low, "selected_on_even_applied_to_odd": center})
        wrong = deepcopy(table)
        del wrong[low]["v"]
        with self.assertRaises(ValueError):
            analysis.crossfit(wrong, order)

    def test_fractional_bootstrap_resamples_questions_in_sorted_id_order(self):
        high = {"c": 0.5, "b": 0.25, "a": 1.0}
        low = {"a": 0.5, "b": 0.125, "c": 1.0}
        self.assertEqual(analysis.fractional_contrast(high, low), bootstrap_delta([0.5, 0.125, -0.5]))
        with self.assertRaises(ValueError):
            analysis.fractional_contrast(high, {"a": 1.0})

    def test_old_math_and_gsm8k_packets_reproduce_metrics_from_outputs(self):
        root = Path("reports/p012_20261111")
        for model, task, totals in (("qwen_instruct", "math", (5000, 2144, 4554)),
                                    ("llama_base", "gsm8k", (1319, 214, 1308))):
            ids, labels, stats = analysis.greedy(root / f"tier1_{model}_{task}_s17_v1/L_evidence.zip", metrics=True)
            self.assertEqual((len(ids), sum(labels.values()), stats["normally_ended"]), totals)

    def test_sampled_packet_verifies_every_seed_and_matches_per_question_evidence(self):
        import hashlib
        import json
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile

        def records(rows):
            return b"".join((json.dumps(r) + "\n").encode() for r in rows)

        ids = ["z", "a"]
        inputs = records([{"id": i} for i in ids])
        spec = {"draws": 4, "members_sha256": {"evaluation/inputs.jsonl": hashlib.sha256(inputs).hexdigest()}}
        greedy = {"temperature": 0, "n": 1, "top_p": 1, "chat_template_file": "/old/template"}
        spec.update(greedy_config=greedy, template_sha256="template", checkpoint_manifest_sha256="manifest")
        generation = json.dumps({"config": dict(greedy, temperature=0.7, n=4, chat_template_file="/new/template"),
                                 "chat_template_sha256": "template", "checkpoint_verification": {"checkpoint_manifest_sha256": "manifest"}}).encode()
        raw_rows = [{"id": key, "draw": j, "question_position": pos, "finish_reason": "stop",
                     "sampling_seed": analysis.sample_seed(pos, 4, j)}
                    for j in range(4) for pos, key in enumerate(ids)]
        labels = [{"id": row["id"], "draw": row["draw"], "correct": row["id"] == "a" or row["draw"] == 2}
                  for row in raw_rows]
        questions = [{"id": "z", "correct": 1, "draws": 4, "p": 0.25}, {"id": "a", "correct": 4, "draws": 4, "p": 1}]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sampled.zip"

            def write_packet():
                raw = records(raw_rows)
                with ZipFile(path, "w") as z:
                    entries = {"evaluation/SOURCE_CHECKPOINT.json": json.dumps(spec), "evaluation/inputs.jsonl": inputs,
                               "evaluation/generation/MANIFEST.json": generation,
                               "scores/MANIFEST.json": json.dumps({"generation_manifest_sha256": hashlib.sha256(generation).hexdigest(), "input_sha256": hashlib.sha256(inputs).hexdigest(),
                                   "raw_sha256": hashlib.sha256(raw).hexdigest(), "labels_sha256": hashlib.sha256(records(labels)).hexdigest()}),
                               "evaluation/generation/raw.jsonl": raw, "scores/labels.jsonl": records(labels),
                               "scores/QUESTIONS.json": json.dumps(questions),
                               "RESULTS.json": json.dumps({"primary_accuracy": .625, "responses": 8})}
                    for name, value in entries.items():
                        z.writestr(name, value)

            write_packet()
            self.assertEqual(analysis.sampled(path, spec, ids), {"z": .25, "a": 1.})
            raw_rows[-1]["sampling_seed"] -= 1
            write_packet()
            with self.assertRaisesRegex(ValueError, "seed"):
                analysis.sampled(path, spec, ids)
