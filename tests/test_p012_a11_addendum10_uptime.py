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
