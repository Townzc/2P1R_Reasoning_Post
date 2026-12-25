"""M1 packet replay using public reference manifests and synthetic records."""
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from operations.p012 import a11_note1_verify as audit

REFERENCE = Path("reports/p012_20261111/amendment11_addendum9_review_b_v3")


def encode(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def row(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha(data):
    return sha256(data).hexdigest()


def fixture(reference, family, task, draws):
    """Use fabricated mask hashes in a temporary preflight, no private inputs."""
    spec = (REFERENCE / f"MASK_{family}_MANIFEST.json").read_bytes()
    ref = json.loads((REFERENCE / f"MASK_{family}_SUMMARY.json").read_bytes())
    (reference / f"MASK_{family}_MANIFEST.json").write_bytes(spec)
    names = [f"{task}_{d}" for d in draws] + [task + "_held"]
    manifest = dict(json.loads(spec), mode="forward", groups=names)
    if len(draws) == 1:
        manifest["config_sha256"] = audit.TRAINED_CONFIG_SHA[family]
    packet = {"m1/MANIFEST.json": encode(manifest)}
    groups = {}
    for name in names:
        n = ref["groups"][name]["rows"]
        base = [dict(index=i, row_sha256=sha(f"{name}-{i}".encode()), input_ids_sha256="a"*64,
                     labels_sha256="b"*64, prompt_tokens=8, target_tokens=16) for i in range(n)]
        mask = sha(b"".join(map(row, base)))
        checked = dict(ref["groups"][name], output_sha256=mask, mask_sha256=mask,
                       prompt_tokens=n*8, target_tokens=n*16)
        ref["groups"][name] = checked
        measured = [dict(r, correct=10, loss_sum=13.12) for r in base]
        blob = b"".join(map(row, measured))
        packet[f"m1/{name}.jsonl"] = blob
        total = math.fsum(r["loss_sum"] for r in measured)
        groups[name] = dict(checked, output_sha256=sha(blob), correct=n*10, loss_sum=total,
                            mean_loss=total/(n*16), accuracy=10/16)
    packet["m1/SUMMARY.json"] = encode(dict(mode="forward", family=family, groups=groups,
        manifest_sha256=sha(packet["m1/MANIFEST.json"]), check_seconds=1.1, load_seconds=1.2,
        wall_seconds=3.4, peak_allocated_bytes=5120))
    (reference / f"MASK_{family}_SUMMARY.json").write_bytes(encode(ref))
    return packet, sha(encode(ref))


class Verify(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "forward"
        self.folder.mkdir()
        self.args = self.root, "qwen", "gsm8k", (20261204,)
        self.files, pin = fixture(*self.args)
        self.original = audit.CHECK_SHA.copy()
        replace = patch.dict(audit.CHECK_SHA, qwen=pin)
        replace.start()
        self.addCleanup(replace.stop)

    def test_public_reference(self):
        with patch.dict(audit.CHECK_SHA, self.original):
            for family in self.original:
                _, groups = audit.preflight(REFERENCE, family)
                self.assertEqual(len(groups), 8)

    def test_collect_and_replay(self):
        for name, data in self.files.items():
            (self.folder / Path(name).name).write_bytes(data)
        packet = {"row.json": b"{}"}
        totals = audit.verify_m1(self.folder, *self.args, packet)
        self.assertEqual(packet, dict(self.files, **{"row.json": b"{}"}))
        self.assertEqual(totals, audit.verify_m1_files(packet, *self.args))
        self.assertEqual(totals[20261204]["train"], dict(target_tokens=8192, correct=5120, loss_sum=13.12*512))
        self.assertEqual(totals[20261204]["held"]["correct"], 5000)

    def test_baseline(self):
        args = self.root, "llama3", "math", audit.DRAWS
        files, pin = fixture(*args)
        with patch.dict(audit.CHECK_SHA, llama3=pin):
            totals = audit.verify_m1_files(files, *args)
            self.assertEqual(tuple(totals), audit.DRAWS)
            self.assertEqual(totals[20261205]["held"], totals[20261203]["held"])
            with self.assertRaises(ValueError):
                audit.verify_m1_files(files, *args[:-1], (20261203,))

    def test_no_partial_publication(self):
        for name, data in self.files.items():
            (self.folder / Path(name).name).write_bytes(data)
        unsafe = self.folder / "private.log"
        unsafe.write_text("private")
        packet = {"row.json": b"{}"}
        with self.assertRaises(ValueError):
            audit.verify_m1(self.folder, *self.args, packet)
        unsafe.unlink()
        (self.folder / "gsm8k_held.jsonl").write_bytes(b"")
        with self.assertRaises(ValueError):
            audit.verify_m1(self.folder, *self.args, packet)
        self.assertEqual(packet, {"row.json": b"{}"})

    def test_manifest_and_reference(self):
        key = "m1/MANIFEST.json"
        for change in (dict(versions={}), dict(config_sha256="f"*64), dict(host="/root/host"),
                       dict(tokenizer_sha256={}), dict(batch_size=True), dict(mode="check")):
            packet = self.files.copy()
            packet[key] = encode(dict(json.loads(packet[key]), **change))
            packet["m1/SUMMARY.json"] = encode(dict(json.loads(packet["m1/SUMMARY.json"]),
                                                   manifest_sha256=sha(packet[key])))
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.verify_m1_files(packet, *self.args)
        (self.root / "MASK_qwen_SUMMARY.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "preflight"):
            audit.verify_m1_files(self.files, *self.args)

    def test_rehashed_rows(self):
        key = "m1/gsm8k_held.jsonl"
        old, rest = self.files[key].split(b"\n", 1)
        for change in (dict(labels_sha256="e"*64), dict(input_ids_sha256="e"*64),
                       dict(prompt_tokens=9), dict(index=1), dict(row_sha256="d"*64),
                       dict(correct=17), dict(correct=False), dict(loss_sum=-1.0),
                       dict(problem="private"), dict(loss_sum=0.0), dict(correct=9)):
            packet = self.files.copy()
            packet[key] = row(dict(json.loads(old), **change)) + rest
            summary = json.loads(packet["m1/SUMMARY.json"])
            summary["groups"]["gsm8k_held"]["output_sha256"] = sha(packet[key])
            packet["m1/SUMMARY.json"] = encode(summary)
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.verify_m1_files(packet, *self.args)

    def test_summary_and_privacy(self):
        key = "m1/SUMMARY.json"
        for change in (dict(mask_sha256="f"*64), dict(input_sha256="d"*64), dict(accuracy=1),
                       dict(correct=0), dict(mean_loss=1), dict(loss_sum=1), dict(private="text")):
            packet = self.files.copy()
            summary = json.loads(packet[key])
            summary["groups"]["gsm8k_held"].update(change)
            packet[key] = encode(summary)
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.verify_m1_files(packet, *self.args)
        packet = self.files.copy()
        packet[key] = packet[key].replace(b'{', b'{"mode":"hidden text",', 1)
        with self.assertRaises(ValueError):
            audit.verify_m1_files(packet, *self.args)
        with self.assertRaises(ValueError):
            audit.verify_m1_files({**self.files, "m1/private.log": b"secret"}, *self.args)


if __name__ == "__main__":
    unittest.main()
