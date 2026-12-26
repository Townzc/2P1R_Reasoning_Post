import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from operations.p012 import a11_addendum10_uptime as u


class Uptime(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.proc = self.root/"proc"
        (self.proc/"1").mkdir(parents=True)
        (self.proc/"stat").write_text("cpu 0 0 0\nbtime 1700000000\n")
        # 3600 s after host boot. Include spaces and parentheses in the comm field.
        (self.proc/"1/stat").write_text("1 (init (active)) S "+"0 "*18+"360000 12\n")

    def test_clock_includes_waits_and_excludes_kernel_history(self):
        when = "2023-11-15T01:13:20+00:00"
        previous = "2023-11-15T00:13:20+00:00"
        clock = u.observe(self.root, previous, when, proc=self.proc, hz=100)
        self.assertEqual(2,clock["instance_hours"])
        self.assertEqual(1,clock["block_wall_hours"])
        self.assertIn("2.0000",u.summary(clock))
        with self.assertRaises(ValueError):
            u.observe(self.root,when,previous,proc=self.proc,hz=100)
        with self.assertRaises(ValueError):
            u.observe(self.root,"2023-11-14T22:13:21+00:00",when,proc=self.proc,hz=100)

    def test_deferred_and_ack(self):
        for name in ("deferred","acks"):
            (self.root/"note1"/name).mkdir(parents=True)
        for name in ("one","two"):
            (self.root/"note1/deferred"/(name+".json")).write_text("{}")
        (self.root/"note1/acks/one.json").write_text("{}")
        self.assertEqual(u.deferred(self.root),["two"])
        self.assertIn("two",u.unresolved(dict(deferred=["two"])))
        self.assertIn("无待补",u.unresolved(dict(deferred=[])))

    def test_closed_intervals(self):
        folder=self.root/"a10/dispatch"
        folder.mkdir(parents=True)
        doc={"ledger":{"uptime":{"observed_utc":"2026-12-25T13:00:00+00:00"}}}
        (folder/"S1_DONE.json").write_text(json.dumps(doc))
        self.assertEqual(u.boundary_clock(self.root,"S1"),doc["ledger"]["uptime"])
        (self.root/"events.jsonl").write_text('{"event":"training"}\n')
        with self.assertRaises(ValueError):
            u.boundary_clock(self.root,"C1")

    def test_restart_after_c1_preserves_admission_and_deferred_records(self):
        from unittest.mock import patch
        (self.root/"note1/deferred").mkdir(parents=True)
        (self.root/"note1/deferred/remaining.json").write_text("{}")
        when = "2023-11-15T01:13:20+00:00"
        event = dict(event="finished",time=when)
        (self.root/"events.jsonl").write_text(json.dumps(event)+"\n")
        raw = dict(used_seconds="17034.3",used_hours=17034.3/3600)
        with patch.object(u,"boot_epoch",return_value=u.timestamp(when)+15):
            clock = u.boundary_clock(self.root,"C1")
            self.assertIsNone(clock["instance_hours"])
            self.assertIsNone(clock["block_wall_hours"])
            self.assertIn("缺失",u.summary(clock))
            self.assertIn("remaining",u.unresolved(clock))
            ledger = u.timed_ledger(self.root,"S1",raw)
            self.assertEqual({k:ledger[k] for k in raw},raw)
            self.assertIsNone(ledger["uptime"]["block_wall_hours"])
            self.assertGreater(ledger["uptime"]["instance_hours"],0)
            folder=self.root/"a10/dispatch"
            folder.mkdir(parents=True)
            (folder/"S1_DONE.json").write_text(json.dumps(dict(ledger=ledger)))
            s2 = u.timed_ledger(self.root,"S2",raw)["uptime"]
            self.assertGreaterEqual(s2["block_wall_hours"],0)
            self.assertNotIn("timing_missing",s2)

    def test_missing_proc_and_cross_boot_do_not_mask_invalid_evidence(self):
        from unittest.mock import patch
        first = dict(event="training",time="2023-11-15T00:13:20+00:00")
        last = dict(event="finished",time="2023-11-15T01:13:20+00:00")
        (self.root/"events.jsonl").write_text(json.dumps(first)+"\n"+json.dumps(last)+"\n")
        with patch.object(u,"boot_epoch",side_effect=FileNotFoundError()):
            missing = u.boundary_clock(self.root,"C1")
            self.assertIsNone(missing["instance_hours"])
            self.assertEqual(missing["timing_missing"],"restart_or_unavailable_clock")
        with patch.object(u,"boot_epoch",return_value=u.timestamp(first["time"])+10):
            crossed = u.boundary_clock(self.root,"C1")
            self.assertIsNone(crossed["block_wall_hours"])
            self.assertIsNotNone(crossed["instance_hours"])
        with patch.object(u,"deferred",side_effect=ValueError("Invalid deferred record")):
            with self.assertRaisesRegex(ValueError,"deferred"):
                u.boundary_clock(self.root,"C1")
