"""Public, CPU-only tests, with no credentials, private corpora, or GPU imports."""

import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from operations.p012.a11_gsm4b_local import analysis, dispatch, phase, rehearsal, worker
from operations.p012.a11_gsm4b_local import core as c
from operations.p012.a11_gsm4b_local import gate as g


class ReviewAndBudget(unittest.TestCase):
    def setUp(self):
        self.record = rehearsal.proof()
        self.ticket = self.record["ticket"]
        self.ledger = self.record["prior"]
        self.at = self.record["decision"]["admitted_utc"]

    def test_complete_acceptance(self):
        g.verify_start(self.record)

    def test_wrong_target(self):
        self.ticket["target"] = "3" * 40
        self.assertRaises(ValueError, g.approval, self.ticket)

    def test_truncated_target(self):
        self.ticket["target"] = "a" * 9
        self.assertRaises(ValueError, g.approval, self.ticket)

    def test_wrong_file(self):
        self.ticket["approval"]["path"] = "audit/claude/test/VERDICT_ADDENDUM18.json"
        self.assertRaises(ValueError, g.approval, self.ticket)

    def test_review_digest(self):
        self.ticket["approval"]["raw"] += " "
        self.assertRaises(ValueError, g.approval, self.ticket)

    def test_conditional_or_rejected(self):
        target = self.ticket["target"]
        good = {"target_commit": target, "verdict": "accepted"}
        for field in (
            "conditions",
            "blocking",
            "requires_owner_approval",
            "required_changes",
            "conditional",
            "test_only",
            "hold",
            "blockers",
            "must_fix",
            "blocking_issues",
            "preconditions",
        ):
            with self.subTest(field=field):
                self.assertRaises(ValueError, g.accept, dict(good, **{field: True}), target)
        self.assertRaises(ValueError, g.accept, dict(good, verdict="rejected"), target)

    def test_backend_dependency(self):
        old = copy.deepcopy(self.ticket["environment"])
        old["train"]["torch"] = "different"
        self.ticket["environment"] = old
        self.assertRaises(ValueError, g.approval, self.ticket)

    def test_data_drift(self):
        self.ticket["input_sha256"] = "f" * 64
        self.assertRaises(ValueError, g.approval, self.ticket)
        self.assertRaises(ValueError, c.verify_input, {}, c.BOUND)

    def test_source_drift(self):
        self.assertRaises(ValueError, g.sources, self.ticket)

    def test_actual_module_list(self):
        self.ticket["code_sha256"] = {p.name: c.digest(p) for p in dispatch.SOURCE}
        g.sources(self.ticket)

    def test_expired(self):
        self.assertRaises(ValueError, g.decision, self.ledger, "2027-01-04T08:00:00+00:00")
        self.assertRaises(ValueError, g.decision, self.ledger, "2027-01-03T08:00:00")
        self.assertTrue(g.decision(self.ledger, "2027-01-04T07:59:59+00:00")["admit"])

    def test_no_shared_checked_cap(self):
        for cap in (65, 61, 1000):
            self.ledger["cap_hours"] = cap
            self.assertRaises(ValueError, g.decision, self.ledger, self.at)

    def budget_at(self, value):
        exact = g.seconds(value)
        self.ledger["by_block"]["C1"]["seconds"] = str(exact - g.seconds("41760"))
        self.ledger["used_seconds"] = value
        return g.decision(self.ledger, self.at)

    def test_exact_boundary(self):
        self.assertEqual(g.seconds(self.budget_at("218700")["projected_seconds"]), 223200)

    def test_over_limit_by_microsecond(self):
        self.assertRaises(ValueError, self.budget_at, "218700.000001")

    def test_prior_undercount(self):
        self.ledger["used_seconds"] = "1"
        self.assertRaises(ValueError, g.decision, self.ledger, self.at)

    def test_bad_duration(self):
        for v in (True, 0.0, "nan", "Infinity", "-1", "invalid"):
            self.assertRaises(ValueError, g.seconds, v)

    def test_incomplete(self):
        for name, minimum in [("C1", 1), ("note1", 1), ("B", 72), ("S1", 24)]:
            j = copy.deepcopy(self.ledger)
            j["by_block"][name]["timings"] = minimum - 1
            self.assertRaises(ValueError, g.decision, j, self.at)

    def test_s2_must_be_absent(self):
        self.ledger["by_block"]["S2"]["timings"] = 1
        self.assertRaises(ValueError, g.decision, self.ledger, self.at)

    def test_tampered_decision(self):
        self.record["decision"]["planned_seconds"] = 0
        self.assertRaises(ValueError, g.verify_start, self.record)

    def test_tampered_base(self):
        self.record["base"] = "unknown"
        self.assertRaises(ValueError, g.verify_start, self.record)

    def test_timing_order(self):
        with self.assertRaises(ValueError):
            worker.accounting(self.record, [{"arm": "L", "phase": "train"}], False)

    def test_all_phases_required(self):
        self.assertRaises(ValueError, worker.accounting, self.record, [], True)

    def test_count_failed_attempt(self):
        row = {"arm": "R", "phase": "train", "duration_ns": 1850000000, "success": False, "device_index": 0}
        result = worker.accounting(self.record, [row], False)
        self.assertEqual((result["local_seconds"], result["failed_processes"]), ("1.85", 1))

    def test_no_mid_block_stop(self):
        result = worker.accounting(
            self.record,
            [
                {"arm": a, "phase": p, "duration_ns": 10000 * 10**9, "success": True, "device_index": 0}
                for a, p in g.PHASES
            ],
            True,
        )
        self.assertTrue(result["exceeded_after_admission"])
        self.assertTrue(result["succeeded"])

    def test_refuse_launch_before_priors(self):
        with TemporaryDirectory() as tmp, patch.object(dispatch.pub, "HERE", Path(tmp)):
            self.assertRaises(ValueError, dispatch.launch, self.ticket["target"])

    def test_cpu_software(self):
        self.assertEqual(dispatch.plan()["sample_first"]["seed"], 17)
        self.assertEqual(dispatch.plan()["rank"], 32)
        self.assertFalse(dispatch.plan()["pooled"])
        self.assertEqual(sum(c.ADAPTER.values()), 72908800)

    def test_no_secret_in_child(self):
        with TemporaryDirectory() as d:
            for arm, stage in g.PHASES:
                cmd, env, code = worker.child_command(Path(d), arm, stage, 11)
                self.assertEqual(env["HF_HUB_OFFLINE"], "1")
                self.assertNotIn("TINKER_API_KEY", env)
                self.assertEqual(cmd[-3:], [arm, stage, "11"])
                self.assertTrue((code / g.CODE / "phase.py").is_file())


class PublicChecks(unittest.TestCase):
    def setUp(self):
        self.prompt = [43, 71]
        self.good = {
            "index": 0,
            "seed": 17,
            "prompt_sha256": c.sha(c.enc(self.prompt)),
            "tokens": [1, c.EOS],
            "finish": "stop",
            "stop": c.EOS,
        }

    def test_valid_stop(self):
        c.check_output(self.good, 0, self.prompt)

    def test_valid_length(self):
        c.check_output(dict(self.good, finish="length", stop=None, tokens=[42] * 4096), 0, self.prompt)

    def test_stop_rejected(self):
        for obj in [
            {"stop": 42},
            {"finish": "length"},
            {"tokens": []},
            {"tokens": [42]},
            {"tokens": [c.EOS, c.EOS]},
            {"tokens": [1, c.EOS, 1]},
            {"tokens": [-1, c.EOS]},
            {"tokens": [248320, c.EOS]},
            {"tokens": [True, c.EOS]},
            {"tokens": [32] * 4096 + [c.EOS]},
        ]:
            self.assertRaises(ValueError, c.check_output, dict(self.good, **obj), 0, self.prompt)

    def test_wrong_question(self):
        self.assertRaises(ValueError, c.check_output, self.good, 1, self.prompt)
        self.assertRaises(ValueError, c.check_output, self.good, 0, [9, 8, 7])
        self.assertRaises(ValueError, c.check_output, dict(self.good, seed=18), 0, self.prompt)

    def test_extra_text_field(self):
        self.assertRaises(ValueError, c.check_output, dict(self.good, text="x"), 0, self.prompt)

    def test_no_eos_default(self):
        self.assertEqual(
            phase.sample_kwargs(1318),
            {
                "n": 1,
                "temperature": 0.0,
                "top_k": -1,
                "top_p": 1.0,
                "seed": 1335,
                "max_tokens": 4096,
                "ignore_eos": True,
                "detokenize": False,
                "stop_token_ids": [248046],
            },
        )

    def test_truncated_evaluation(self):
        with TemporaryDirectory() as tmp:
            with patch("builtins.print"):
                self.assertRaises(
                    ValueError, phase.generate, Path(tmp), "L", [self.prompt], rehearsal.Engine("L"), dict
                )
            self.assertTrue((Path(tmp) / "answers.jsonl").exists())

    def test_serialization_no_overwrite(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "row"
            c.write(path, self.good)
            c.write(path, self.good)
            self.assertRaises(ValueError, c.write, path, dict(self.good, seed=18))
            self.assertEqual(c.read(path), self.good)

    def test_no_links(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "row"
            other = Path(d) / "other"
            c.write(other, self.good)
            path.symlink_to(other)
            self.assertRaises(ValueError, c.write, path, self.good)
            self.assertRaises(ValueError, c.digest, path)
            self.assertRaises(ValueError, c.read, path)

    def test_constant_number_of_phases(self):
        self.assertEqual(g.PHASES, [("R", "train"), ("R", "eval"), ("L", "train"), ("L", "eval")])

    def test_missing_panel(self):
        self.assertRaises(ValueError, analysis.describe, {"R": []}, {"R": []})

    def test_missing_training(self):
        self.assertRaises(ValueError, c.check_training, [], {}, "R")

    def test_order_digest_and_loss(self):
        b = list(range(8))
        x = {"training": [[list(range(9)), 1]] * 8, "batches": [b] * 128, "rates": {"L": [0.1] * 128}}
        rows = [
            {
                "step": i + 1,
                "targets": 64,
                "loss": 0.1,
                "grad_norm": 0.5,
                "lr": 0.1,
                "order_sha256": c.sha(c.enc(b)),
            }
            for i in range(128)
        ]
        c.check_training(rows, x, "L")
        for bad in [
            {"loss": float("nan")},
            {"grad_norm": -0.1},
            {"targets": 63},
            {"step": 12},
            {"lr": 0.2},
            {"order_sha256": "1" * 64},
            {"text": "unexpected"},
        ]:
            self.assertRaises(ValueError, c.check_training, [dict(rows[0], **bad)] + rows[1:], x, "L")

    @staticmethod
    def trace(arm):
        return [
            {"step": i + 1, "targets": 1256 + int(i % 64 < 17), "loss": 1.0 if i % 64 == 0 else 2.0}
            for i in range(c.STEPS[arm])
        ]

    def test_weighted_loss(self):
        loss = analysis.loss_by_pass(self.trace("R"), "R")
        self.assertEqual(len(loss), 16)
        self.assertAlmostEqual(loss[1]["nll"], 2 - 1257 / 80401, places=12)

    def test_one_fewer_label(self):
        t = self.trace("L")
        t[62]["targets"] -= 1
        self.assertRaises(ValueError, analysis.loss_by_pass, t, "L")

    @staticmethod
    def panel(left):
        return [
            {
                "position": i + 1,
                "seed": i + 17,
                "correct": left,
                "normal": True,
                "boxed": True,
                "output_tokens": 132,
                "prompt_tokens": 96 + int(i < 293),
                "prompt_sha256": c.sha(c.enc(i)),
                "label_sha256": "0" * 64,
                "response_sha256": "1" * 64,
            }
            for i in range(c.N)
        ]

    def test_direction_and_pairing(self):
        panels = {"L": self.panel(True), "R": self.panel(False)}
        traces = {a: self.trace(a) for a in c.ORDER}
        out = analysis.describe(panels, traces)
        d = out["paired_L_minus_R"]
        self.assertEqual((d["delta_pp"], d["lower95_pp"], d["upper95_pp"]), (100, 100, 100))
        self.assertFalse(out["pooled"])
        panels["L"][0]["prompt_sha256"] = "4" * 64
        self.assertRaises(ValueError, analysis.describe, panels, traces)

    def test_identical_pairs(self):
        p = {a: self.panel(True) for a in c.ORDER}
        d = analysis.describe(p, {a: self.trace(a) for a in c.ORDER})["paired_L_minus_R"]
        self.assertEqual((d["l_only"], d["r_only"], d["tied"]), (0, 0, 1319))
        self.assertEqual(d["lower95_pp"], d["upper95_pp"])

    def test_reject_pooled_input(self):
        p = {a: [] for a in ("L", "R", "first_draw")}
        self.assertRaises(ValueError, analysis.describe, p, {"L": [], "R": []})

    def test_budget_and_plan_serializable(self):
        self.assertEqual(json.loads(c.enc(dispatch.plan()))["planned_seconds"], 4500)


if __name__ == "__main__":
    unittest.main()
