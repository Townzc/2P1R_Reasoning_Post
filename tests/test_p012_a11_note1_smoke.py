"""Offline first-step checks on original published C1 packets and fixture copies."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from operations.p012 import a11_note1_smoke as smoke

BASE = smoke.B2.parents[1] / "amendment11_addendum9_results_v1"
PREFIX = "a11_c1_det_qwen_instruct_gsm8k_20261203_"
L = PREFIX + "l_lr3em06_s17_v1"
R = PREFIX + "r_lr3em06_s17_v1"
P = PREFIX + "p_lr3em06_s17_v1"
P_HIGH = PREFIX + "p_lr1em05_s17_v1"


def copy_training(root, run):
    folder = root / "training" / run
    (folder / "checkpoint").mkdir(parents=True)
    with ZipFile(BASE / "evidence" / (run + ".zip")) as z:
        for key in smoke.MEMBERS:
            (folder / key).write_bytes(z.read("training/" + key))
    return folder


def change_loss(folder, original, changed):
    for key in (smoke.SMOKE, smoke.STATE):
        path = folder / key
        blob = path.read_bytes()
        assert original in blob
        path.write_bytes(blob.replace(original, changed, 1))


class Smoke(unittest.TestCase):
    def test_real_published_grid(self):
        result = smoke.verify_published(BASE, minimum=9)
        self.assertTrue(result["passed"])
        self.assertEqual(result["comparisons"], result["fits"] - len(result["groups"]))
        runs = {r["run"]: r["first_loss"] for g in result["groups"] for r in g["runs"]}
        self.assertEqual(runs[L], runs[R])
        self.assertEqual(runs[P], runs[P_HIGH])
        self.assertEqual((runs[L], runs[P]), ("0.5062", "0.4675"))
        self.assertFalse(any("_step" in run for run in runs))

    def test_host_scope_and_controls(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for run in (L, R, P):
                copy_training(root, run)
            for suffix in ("_step128", "_step256", "_step512", "_control"):
                (root / "training" / (R + suffix)).mkdir()
            report = smoke.verify_host(root, R)
            self.assertEqual((report["fits"], report["comparisons"]), (2, 1))
            self.assertNotIn(str(root), json.dumps(report))
            self.assertEqual(smoke.verify_host(root)["fits"], 3)
            with self.assertRaisesRegex(ValueError, "Too few"):
                smoke.verify_host(root, minimum=4)

    def test_cross_rate_and_cross_arm_losses_are_exact(self):
        for run, peer, original, changed in ((L, R, b"0.5062", b"0.5063"),
                                             (P, P_HIGH, b"0.4675", b"0.467500000000000001")):
            with self.subTest(run=run), TemporaryDirectory() as temp:
                root = Path(temp)
                copy_training(root, peer)
                changed_folder = copy_training(root, run)
                change_loss(changed_folder, original, changed)
                with self.assertRaisesRegex(ValueError, "step-one loss mismatch"):
                    smoke.verify_host(root, run)

    def test_smoke_must_match_history(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = copy_training(root, L) / smoke.SMOKE
            path.write_bytes(path.read_bytes().replace(b"0.5062", b"0.5063"))
            with self.assertRaisesRegex(ValueError, "trainer_state"):
                smoke.verify_host(root, L)

    def test_no_evasion_by_manifest_relabeling(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = copy_training(root, L) / smoke.MANIFEST
            copy_training(root, R)
            manifest = json.loads(path.read_bytes())
            manifest["c1"]["data"]["sha256"] = "a"*64
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "registration"):
                smoke.verify_host(root, R)

    def test_failed_or_absent_requested_run(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = copy_training(root, L) / smoke.STATUS
            path.write_text(json.dumps(dict(run_id=L, success=False)))
            copy_training(root, R)
            for run in (L, P):
                with self.assertRaisesRegex(ValueError, "Missing completed"):
                    smoke.verify_host(root, run)
            self.assertEqual(smoke.verify_host(root)["fits"], 1)

    def test_missing_state_has_no_private_path(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (copy_training(root, L) / smoke.STATE).unlink()
            with self.assertRaises(ValueError) as error:
                smoke.verify_host(root, L)
            self.assertNotIn(temp, str(error.exception))

    def test_bad_published_binding(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for folder, ext in (("bindings", ".json"), ("evidence", ".zip")):
                (root / folder).mkdir()
                path = Path(folder) / (P + ext)
                (root / path).write_bytes((BASE / path).read_bytes())
            self.assertEqual(smoke.verify_published(root)["fits"], 1)
            (root / path).write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "archive"):
                smoke.verify_published(root)


if __name__ == "__main__":
    unittest.main()
