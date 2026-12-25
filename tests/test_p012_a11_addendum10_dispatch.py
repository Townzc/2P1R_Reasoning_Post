"""Offline state-machine tests. All network, git publication and notification calls are mocked."""
from io import BytesIO
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from operations.p012 import a11_addendum10_dispatch as d


def ledger(used=51, s1=0):
    b = dict(C1=used-5-s1, note1=5, S1=s1, S2=0)
    return dict(revision=d.budget.REVISION, protocol=d.budget.PROTOCOL, used_hours=used,
                used_seconds=str(used * 3600), by_block={k:dict(hours=h, seconds=str(h*3600),
                timings=24 if h else 0) for k, h in b.items()})


def approval():
    return dict(tip="a"*40, path="audit/claude/20261225a/VERDICT_ADDENDUM10.json",
                verdict="accepted", target_commit=d.TARGET, sha256="b"*64)


class Dispatch(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.enterContext(patch.object(d, "HERE", self.base / "private"))
        self.enterContext(patch.object(d, "BASE", self.base / "results"))

    def test_cpu_and_target(self):
        self.assertEqual(d.check()["bindings_sha256"], d.BINDINGS)
        self.assertTrue(d.accepted(approval()))
        for altered in (dict(target_commit=d.TARGET[:9]), dict(verdict="changes_required"),
                        dict(path="audit/claude/foo/VERDICT_ADDENDUM9_B.json"), dict(sha256="")):
            self.assertFalse(d.accepted({**approval(), **altered}))

    def test_latest_rejection_and_deletion(self):
        good = approval()
        v = {"target_commit":d.TARGET, "verdict":"changes_required"}
        calls = ["", good["tip"], good["tip"]+" ref", "c"*40, good["path"], good["path"]]
        with patch.object(d.pub, "git", side_effect=calls), patch.object(d.sp, "check_output",
                    return_value=d.encode(v)):
            self.assertFalse(d.accepted(d.audit()))
        with patch.object(d.pub, "git", side_effect=calls[:-1]+[""]):
            self.assertEqual({}, d.audit())

    def test_cancelled_stays_cancelled(self):
        before = d.boundary("S1", ledger(59))["admission"]
        self.assertEqual(["S2"], before["cancelled"])
        with patch.object(d.q, "block_gate", return_value={"run":True}):
            second = d.boundary("S2", ledger(59.25, .25), before, [{}]*12)
            self.assertFalse(second["admission"]["admit"])
            with self.assertRaises(ValueError):
                d.boundary("S2", ledger(59.25), before, [{}]*12)
        self.assertFalse(d.boundary("S1", ledger(61))["admission"]["admit"])

    def test_no_approval_no_launch(self):
        with patch.object(d.pub, "remote", return_value=b'{"event":"finished"}'), \
                patch.object(d, "rpc", return_value=dict(status="ready", ledger=ledger())) as rpc, \
                patch.object(d, "audit", return_value={}), patch.object(d.sys, "platform", "linux"):
            d.watch()
            rpc.assert_called_once_with("snapshot", "S1")
            self.assertIn("立即关机", (d.HERE / "ACTION.md").read_text())

    def test_approved_handoff_and_conditional_stop(self):
        results, launched = [], {}
        def rpc(command, value):
            if command == "start":
                ticket = json.loads(base64.urlsafe_b64decode(value))
                launched[ticket["block"]] = ticket
                return {}
            if value in launched:
                return dict(status="done", ledger=ledger(52, 1), completed=[],
                            ticket=launched[value], result=dict(rows=[{}]*12))
            return dict(status="ready", ledger=ledger() if value=="S1" else ledger(52, 1))
        with patch.object(d.pub, "remote", side_effect=[b'{"event":"generating"}', b'{"event":"finished"}']), \
                patch.object(d, "rpc", side_effect=rpc), patch.object(d.time, "sleep") as sleep, \
                patch.object(d, "audit", return_value=approval()) as audit, patch.object(d, "notify", results.append), \
                patch.object(d, "check", return_value={}), patch.object(d, "reported"), patch.object(d, "summarize") as summary, \
                patch.object(d.q, "block_gate", side_effect=lambda block, rows: dict(run=block=="S1")):
            d.watch()
            self.assertEqual(["S1"], list(launched))
            sleep.assert_called_once_with(10)
            audit.assert_called_once()
            self.assertFalse(summary.call_args.kwargs["next_decision"]["admission"]["admit"])
            self.assertIn("请负责人立即关机", results[-1])

    def test_collect_git_then_ack(self):
        req = d.q.run.requests()[0]
        name, head = req["run_id"], "d"*40
        row = {"run_id":name}
        shard = dict(path="model.safetensors", bytes=11, sha256="1"*64)
        data = BytesIO()
        with ZipFile(data, "w") as z:
            z.writestr("training/CHECKPOINT_FILES.json", d.encode([shard]))
        proof = dict(name=name, commit=head, zip_sha256=d.sha(data.getvalue()), row_sha256=d.sha(d.encode(row)))
        signal = dict(proof, code_commit=d.TARGET, run=name, block=req["block"],
                      training_manifest_sha256="2"*64, checkpoint_manifest_sha256="3"*64)
        calls = []
        def rpc(*args, **kwargs):
            calls.append("ack")
            return dict(signal, model=req["model"], shards=[shard], retired_bytes=11)
        with patch.object(d.pub, "json_remote", return_value=signal), \
                patch.object(d.pub, "remote", return_value=data.getvalue()), \
                patch.object(d.q, "verify_packet", return_value=row), \
                patch.object(d.pub, "git", return_value=head), \
                patch.object(d.pub, "release", side_effect=lambda *args: calls.append("push") or head), \
                patch.object(d.ev, "verify_public", side_effect=lambda *args: calls.append("verify") or proof), \
                patch.object(d, "rpc", side_effect=rpc):
            d.collect(name)
            self.assertEqual(["push", "verify", "ack", "push"], calls)
            self.assertTrue((d.HERE / "published" / (name+".json")).exists())
            signal["code_commit"] = "0"*40
            with self.assertRaises(ValueError):
                d.collect(name)
            self.assertEqual(4, len(calls))

    def test_39_fit_replay_and_block_analysis(self):
        worker = d.q.Simulation()
        worker.ids = d.tr.read(d.q.REVIEW / "REFERENCES.json")["ids"]
        first = d.q.run_block("S1", worker)
        second = d.q.run_block("S2", worker, s1_rows=first["rows"])
        ledgers = [ledger(), ledger(52, 1), ledger(53, 1)]
        ledgers[-1]["by_block"]["S2"] = dict(hours=1, seconds="3600", timings=63)
        tickets, alerts = {}, []
        calls = []

        def rpc(action, arg):
            if action == "start":
                ticket = json.loads(base64.urlsafe_b64decode(arg))
                tickets[ticket["block"]] = ticket
                return {}
            index = d.budget.ORDER.index(arg)
            if arg not in tickets:
                return dict(status="ready", ledger=ledgers[index])
            result = [first, second][index]
            return dict(status="done", ticket=tickets[arg], ledger=ledgers[index+1], result=result,
                        completed=[r["run_id"] for r in result["rows"]])

        def collect(name):
            result = first if "_s1_" in name else second
            row, = [r for r in result["rows"] if r["run_id"] == name]
            key = name + ".json"
            sig = dict(row_sha256=d.sha(d.encode(row)), code_commit=d.TARGET, gpu_seconds=3600/len(result["rows"]))
            d.pub.store(d.HERE / "published" / key, b"{}")
            d.pub.store(d.BASE / "rows" / key, d.encode(row))
            d.pub.store(d.BASE / "bindings" / key, d.encode(sig))
            calls.append(name)

        with patch.object(d.pub, "remote", return_value=b'{"event":"finished"}'), \
                patch.object(d, "rpc", side_effect=rpc), patch.object(d, "collect", side_effect=collect), \
                patch.object(d, "audit", side_effect=approval) as audit, patch.object(d, "notify", alerts.append), \
                patch.object(d.pub, "release", return_value="9"*40) as release, \
                patch.object(d.q.analysis.c1, "REPLICATES", 20):
            d.watch()
            self.assertEqual(["S1", "S2"], list(tickets))
            self.assertEqual(2, audit.call_count)
            self.assertEqual(2, release.call_count)
            self.assertEqual(39, len(set(calls)))
            self.assertIn("立即关机", alerts[-1])
            aggregate = d.tr.read(d.BASE / "analysis/S2/ANALYSIS.json")
            self.assertTrue(aggregate["gates"]["S2"]["run"])
            self.assertEqual(["S1", "S2"], list(aggregate["blocks"]))
            d.watch()
            self.assertEqual(2, audit.call_count)
            self.assertEqual(39, len(calls))

    def test_release_confined(self):
        with self.assertRaises(ValueError):
            d.release([d.HERE / "tmp"], "blocked")


if __name__ == "__main__":
    unittest.main()
