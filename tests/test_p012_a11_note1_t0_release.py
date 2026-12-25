"""Synthetic journals and frozen public A6/A7 compatibility checks."""
from contextlib import ExitStack, closing, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from operations.p012 import a11_note1_t0_release as r

l = r.live


class Release(unittest.TestCase):
    def test_public_prefix_privacy_and_wave_shape(self):
        # Frozen inputs from the reviewed packet. No active journal is consulted.
        prices = dict(prefill="0.3", sample="0.807")
        for stage, (path, pin) in self.original.items():
            data = l.students.checked(path,pin).read_bytes()
            self.assertIsNone(r.PRIVATE.search(data))
            self.assertIsNone(r.SENSITIVE.search(data))
            record = l.t.originals(stage)[0][0]
            req = {k:record[k] for k in ("id","prompt_token_ids")}
            self.assertEqual(l.t.wave_cost(stage,[record],prices,1,0,100),
                             l.t.wave_cost(stage,[req],prices,1,0,100))

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(redirect_stdout(StringIO()))
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(dir=".")))
        self.work = self.root/"fixture"
        self.dest = Path(self.root.name)/"review"
        self.stack.enter_context(patch.object(l, "WORK", self.work))
        self.stack.enter_context(patch.object(r, "BASE", self.dest))
        (self.work/"release").mkdir(parents=True)
        (self.work/"writer.lock").touch()
        (self.work/"concise_requests.jsonl").write_bytes(b"test")
        self.db = self.stack.enter_context(closing(sqlite3.connect(self.work/"journal.sqlite")))
        l.db_setup(self.db)
        self.stack.enter_context(patch.object(l, "connect", side_effect=AssertionError("No service allowed")))
        self.files = {s+".jsonl":b'{"row":1}\n'*4096 for s in ("long","concise")}
        prefix = self.root/"prefix.jsonl"
        prefix.write_bytes(b'{"row":1}\n'*512)
        self.original = l.students.FROZEN
        self.stack.enter_context(patch.object(l.students, "FROZEN",
            {s:(prefix,r.sha(prefix.read_bytes())) for s in ("long","concise")}))
        audit = dict(training={s:dict(target_tokens=dict(count=4096, mean=42), sequence_tokens=dict(count=4096),
                          all_generation_and_training_parity=True) for s in ("long","concise")})
        self.report = dict(rows=4096, reused=512, teacher=l.t.TEACHER, protocol=l.students.PROTOCOL,
            shared_cap_usd=240, t0_uncached_upper_usd="0.5", complete_long=dict(processed=4300,
            eligible_rate=4096/4300,requests_sha256=r.sha(b"test")), complete_concise=dict(fallback_rows=0,
            eligible_rate=1), student_tokens={l.students.M4:audit, l.students.M8:audit})

    def save(self):
        hashes = {k:r.sha(self.files[k+".jsonl"]) for k in ("long","concise")}
        self.report["files_sha256"] = hashes
        for stage in hashes:
            self.report["complete_"+stage][stage+"_sha256"] = hashes[stage]
        self.files["REPORT.json"] = l.encode(self.report).encode()
        for name, b in self.files.items():
            (self.work/"release"/name).write_bytes(b)
        complete = dict(files_sha256=hashes, report_sha256=r.sha(self.files["REPORT.json"]),
                        t0_uncached_upper_usd="0.5", training_admitted=False)
        (self.work/"COMPLETE.json").write_bytes(l.encode(complete).encode())

    def test_exact_files_idempotent_and_locked(self):
        self.save()
        (self.work/"release"/"ignore.txt").write_bytes(b"not for review")
        with patch.object(r,"verify") as verify:
            paths = r.prepare()
            self.assertEqual(paths,r.prepare())
            self.assertEqual([p.name for p in paths], [*r.FILES,"README.md"])
            self.assertTrue(all(not p.is_absolute() for p in paths))
            self.assertEqual(len(list(self.dest.iterdir())),4)
            self.assertIn("independent review",paths[-1].read_text())
            self.assertEqual(verify.call_count,2)

    def test_incomplete_and_invalid_journal_never_stage(self):
        with self.assertRaises(ValueError):
            r.prepare()
        self.save()
        with patch.object(l, "preflight", return_value={}), self.assertRaisesRegex(ValueError,"journal"):
            r.prepare()
        self.assertFalse(self.dest.exists())

    def test_tamper_or_extra_private_data(self):
        self.save()
        (self.work/"release/long.jsonl").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "binding"):
            r.prepare()
        self.report["path"] = "private"
        self.save()
        with patch.object(r, "verify"), self.assertRaisesRegex(ValueError,"Private"):
            r.prepare()
        self.assertFalse(self.dest.exists())

    def test_prefix_student_fallback_or_replay_failure(self):
        with patch.object(r,"verify",side_effect=ValueError("replay")):
            self.save()
            with self.assertRaisesRegex(ValueError,"replay"):
                r.prepare()
            self.files["long.jsonl"] = self.files["long.jsonl"].replace(b"1", b"2", 1)
            self.save()
            with self.assertRaisesRegex(ValueError,"prefix"):
                r.prepare()
            self.files["long.jsonl"] = self.files["concise.jsonl"]
            self.report["student_tokens"].pop(l.students.M8)
            self.save()
            with self.assertRaisesRegex(ValueError,"student"):
                r.prepare()
            self.report["complete_concise"]["fallback_rows"]=27
            self.save()
            with self.assertRaisesRegex(ValueError,"binding"):
                r.prepare()
        self.assertFalse(self.dest.exists())

    def test_reconcile_real_journal_format_with_fake_calls(self):
        now = datetime(2026,12,25,15,tzinfo=timezone.utc)
        receipt = l.t.data.read(l.CHECKS)
        doc = dict(teacher=l.t.TEACHER, verified_at_utc=now.isoformat(), prices_per_million=dict(
                   prefill="0.3",sample="0.807"), charged_usd="0",reserved_usd="1",
                   price_source_sha256="a"*64, ledger_source_sha256="b"*64)
        def sample(req, a):
            return dict(id=req["id"], prompt_token_ids=[1], token_ids=[2], **req["attempts"][a-1])
        with patch.object(l,"NEW",1), patch.object(l,"now",return_value=now), patch.object(l,"connect",return_value=sample):
            j = l.Journal(self.db, receipt, doc, self.stack, None)
            for stage, n in (("long",571),("concise",513)):
                j.responses(stage,[dict(id="x", prompt_token_ids=[1], attempts=[l.t.parameters(stage,n,1)])],1,{})
                j.label([dict(eligible=True)],dict(new_selected=1))
            j.finish("complete","done")
            rep=dict(sessions=[{}],waves=2,t0_uncached_upper_usd=str(j.paid))
            r.ledger(self.db, receipt, rep)
            self.db.execute("UPDATE waves SET budget='{}' WHERE wave=2")
            with self.assertRaisesRegex(ValueError,"budget"):
                r.ledger(self.db,receipt,rep)
