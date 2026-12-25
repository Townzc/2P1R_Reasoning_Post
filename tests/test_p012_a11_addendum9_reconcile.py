import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum9_reconcile as rec


class Reconcile(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name)
        folder = self.base / "verification"
        folder.mkdir()
        self.folder = folder
        self.row = dict(run="previous", volume="data", bytes=10, manifest_sha256="f"*64)
        self.opening = {k: [self.row] for k in rec.GROUPS}
        self.opening["protected_inventory_sha256"] = rec.PRIOR
        (folder/"HOST_AT_START.json").write_bytes(rec.ev.encode(self.opening))
        (folder/"CONTROL_PASS.json").write_bytes(b"control")
        self.host = dict(counts=dict(finished=1, block_complete=4),
                         control_sha256=rec.ev.sha(b"control"),
                         protected={k: dict(count=1, fingerprint=rec.fingerprint([self.row]), bytes=10)
                                    for k in rec.GROUPS})
        for key, count in (("bindings", 5), ("retirements", 1)):
            path = self.base/key
            path.mkdir()
            for i in range(count):
                (path/f"{i}.json").write_bytes(b"{}")
            self.host[key] = rec.digests(path)

    def test_closing_report_is_compact(self):
        report = rec.match(self.base, self.host)
        self.assertEqual(report["host_receipts_matched"], 1)
        self.assertEqual(report["host_bindings_matched"], 5)
        self.assertNotIn("bindings", report)
        self.host["counts"]["finished"] = 0
        with self.assertRaises(ValueError):
            rec.match(self.base, self.host)

    def test_mismatch(self):
        self.host["retirements"]["0"] = "a"*64
        with self.assertRaises(ValueError):
            rec.match(self.base, self.host)
        self.host["retirements"] = rec.digests(self.base/"retirements")
        self.host["protected"]["private_logiqa"]["fingerprint"] = "b"*64
        with self.assertRaises(ValueError):
            rec.match(self.base, self.host)

    def test_protected_stream_and_prior_sizes(self):
        home = self.base
        path = home / "stage/addendum8-ops/PROTECTED_FULL.json"
        path.parent.mkdir(parents=True)
        work = home / "training/old"
        (work / "checkpoint").mkdir(parents=True)
        (work / "CHECKPOINT_FILES.json").write_bytes(b"[]")
        (work / "checkpoint/model.safetensors").write_bytes(b"OK")
        path.write_bytes(rec.ev.encode({"training/old": dict(files={"CHECKPOINT_FILES.json": rec.ev.sha(b"[]")},
                                       shards={"model.safetensors": [2, rec.ev.sha(b"OK")]})}))
        raw = home/"runs/old/raw.jsonl"
        raw.parent.mkdir(parents=True)
        raw.write_bytes(b"original")
        (raw.parent/"COMPLETE.json").write_text(json.dumps(dict(raw_sha256=rec.ev.sha(b"original"))))
        with patch.object(rec, "PRIOR", rec.sha256_file(path)):
            self.assertEqual(rec.protected(home)["checkpoints"]["bytes"], 2)
            raw.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                rec.protected(home)


if __name__ == "__main__":
    unittest.main()
