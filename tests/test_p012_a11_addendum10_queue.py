"""CPU-only state-machine, publication and safe retirement checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum10_queue as q

run, sha, encode = q.run, q.sha, q.encode


class Flow(unittest.TestCase):
    def test_full_flow_and_no_test_leakage(self):
        report = q.simulate()
        for block, expected in zip(run.BLOCKS, ((12,0,12), (27,27,9)), strict=True):
            result = report["blocks"][block]
            stats = result["counts"]
            self.assertEqual(tuple(stats.get(k,0) for k in ("train","validation","test")), expected)
            self.assertEqual(stats["retire"], expected[0])
            self.assertEqual(result["peak_live_models"], 1 if block == "S1" else 2)
            if block != "S1":
                tested = {e["run_id"] for e in result["events"] if e["event"] == "test"}
                self.assertEqual(tested, {d["winner"] for d in result["decisions"]})
                self.assertIn("lr1em06", result["decisions"][0]["winner"])
                self.assertIn("lr3em06", result["decisions"][1]["winner"])
                self.assertIn("lr1em05", result["decisions"][2]["winner"])

    def test_pending_gate_never_calls_backend(self):
        self.assertEqual(q.run_block("S2", object())["rows"], [])
        with self.assertRaises(ValueError):
            q.run_block("unregistered", object())

    def test_single_infrastructure_retry_across_phases(self):
        req, attempts = run.requests()[0], {}
        with patch.object(q.Simulation, "train", side_effect=[q.InfrastructureError(), "ok"]) as train:
            self.assertEqual(q.invoke(q.Simulation(), "train", req, attempts), "ok")
            self.assertEqual([c.args[1] for c in train.call_args_list], [1,2])
        with patch.object(q.Simulation, "test", side_effect=q.InfrastructureError) as test:
            with self.assertRaises(q.InfrastructureError):
                q.invoke(q.Simulation(), "test", req, attempts)
            test.assert_called_once_with(req, 2)
        with patch.object(q.Simulation, "train", side_effect=ValueError) as train:
            with self.assertRaises(ValueError):
                q.invoke(q.Simulation(), "train", req, {})
            train.assert_called_once_with(req, 1)

    def test_equal_first_loss_across_rates_and_epochs(self):
        rows, seen = run.requests()[12:18], {}
        q.check_loss(rows[0], .3, seen)
        for req in rows[1:]:
            with self.assertRaisesRegex(ValueError, "different first-step"):
                q.check_loss(req, .3001, seen)


class Publication(unittest.TestCase):
    """A synthetic validation loser. The registered coordinates and recipe are real."""
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)/"a10"
        for name in ("archive", "completed", "receipts"):
            (root/name).mkdir(parents=True)
        self.code = "2"*40
        rows = run.requests()
        self.req = req = rows[13]
        self.name = req["run_id"]
        req["data_sha256"] = sha(b"private")
        inputs = b"".join(encode(dict(id=str(i))) for i in range(500))
        cfg, file, count, _ = run.endpoint(req,"validation")
        for p in (patch.object(run, "requests", return_value=rows),
                  patch.object(run, "endpoint", return_value=(cfg,file,count,sha(inputs)))):
            p.start()
            self.addCleanup(p.stop)
        proof = run.decision(rows[12:14], {r["run_id"]:250 for r in rows[12:14]})
        self.proof = proof
        self.row = dict(run.coordinates(req), val_correct=250, greedy=None, boxed=None)
        for cell in rows[12:14]:
            out = run.path_for(root,cell,"validation",1)
            out.mkdir(parents=True)
            (out/"RESULT.json").write_bytes(encode({"val_correct":250}))
            self.finished(out,cell,"validation","RESULT.json")
        work = run.path_for(root,req,"train",1)
        (work/"inputs").mkdir(parents=True)
        (work/"inputs/examples.jsonl").write_bytes(b"private")
        self.ckpt = work/"checkpoint"
        self.ckpt.mkdir()
        state = dict(max_steps=8, global_step=8, log_history=[dict(step=i+1,loss=.3) for i in range(8)])
        (self.ckpt/"trainer_state.json").write_bytes(encode(state))
        for item in ("model.safetensors","config.json","tokenizer_config.json","tokenizer.json"):
            (self.ckpt/item).write_bytes(item.encode())
        run.save(work/"CHECKPOINT_FILES.json",run.tr.inventory(self.ckpt))
        run.save(work/"STATUS.json",dict(run_id=work.name,success=True))
        run.save(work/"SMOKE.json",run.first_step(req,.3))
        run.save(work/"MANIFEST.json",dict(run_id=work.name, request=req, model=run.model_for(req),
            code_commit=self.code, requests_sha256=run.sha256_file(run.REQUESTS),
            source_sha256=run.sha256_file(Path(run.__file__)), versions=run.tr.VERSIONS,
            llamafactory_commit=run.tr.LI_COMMIT, deterministic_env=run.tr.DETERMINISTIC_ENV,
            maximum_full_tokens=256, sum_full_tokens=4000, intermediate_steps=[]))
        self.finished(work,req,"train","CHECKPOINT_FILES.json")
        ck = run.sha256_file(work/"CHECKPOINT_FILES.json")
        verified = run.verify_checkpoint(str(self.ckpt),work.name,ck,work.parent)
        gen, scores = out/"generation", out/"scores"
        gen.mkdir()
        scores.mkdir()
        (out/"inputs.jsonl").write_bytes(inputs)
        raw = b"".join(encode(dict(id=str(i),draw=0,prompt_token_ids=[1],text=r"\boxed{2}",
                                  token_ids=[42],finish_reason="stop")) for i in range(500))
        labels = b"".join(encode(dict(id=str(i),draw=0,answer="2",correct=i<250)) for i in range(500))
        (gen/"raw.jsonl").write_bytes(raw)
        (gen/"timing.jsonl").write_bytes(b"{}\n")
        (scores/"labels.jsonl").write_bytes(labels)
        run.save(gen/"GENERATION_COMPLETE.json",dict(requests=500,draws=500,raw_sha256=sha(raw)))
        run.save(gen/"MANIFEST.json",dict(config=dict(run.asdict(cfg), training_run_id=work.name,
            checkpoint_manifest_sha256=ck), phase="validation", code_commit=self.code, input_sha256=sha(inputs),
            input_rows=500,versions=run.grid.EVAL_VERSIONS,source_sha256=run.sha256_file(Path(run.__file__)),
            chat_template_sha256=run.sha256_file(Path(cfg.chat_template_file)),checkpoint_verification=verified))
        run.save(scores/"MANIFEST.json",dict(input_sha256=sha(inputs), raw_sha256=sha(raw),
            code_commit=self.code, labels_sha256=sha(labels), scorer_sha256=run.sha256_file(Path(run.__file__).with_name("scoring.py")),
            extraction_sha256=run.sha256_file(Path(run.__file__).with_name("evaluation.py")),
            generation_manifest_sha256=run.sha256_file(gen/"MANIFEST.json")))
        run.save(scores/"SUMMARY.json",dict(accuracy=.5,questions=500))
        self.sig = q.package(root,req,self.row,self.proof)
        self.archive = (root/"archive"/(self.name+".zip")).read_bytes()
        self.args = (root,self.name,"1"*40,self.sig["zip_sha256"],self.sig["row_sha256"])

    def finished(self,folder,req,phase,output):
        run.save(folder/"REQUEST.json",req)
        run.save(folder/"DONE.json",dict(phase=phase,code_commit=self.code,attempt=1,
                 output_sha256=run.sha256_file(folder/output)))
        run.save(folder/"TIMING.json",dict(wall_seconds=1.2,peak_gpu_memory_MiB_sampled=123,
                 code_commit=self.code,device_index=0,success=True))

    def test_public_packet_and_idempotent_verified_retirement(self):
        self.assertEqual(q.verify_packet(self.archive,self.sig), self.row)
        self.assertEqual(self.sig["endpoints"], ["validation"])
        self.assertEqual(self.sig["gpu_seconds"], 2.4)
        with self.assertRaises(ValueError):
            q.retire(*self.args[:-1],"0"*64)
        self.assertTrue((self.ckpt/"model.safetensors").is_file())
        receipt = q.retire(*self.args)
        self.assertEqual(q.retire(*self.args),receipt)
        self.assertFalse((self.ckpt/"model.safetensors").exists())
        self.assertTrue((self.ckpt/"tokenizer.json").is_file())
        with self.assertRaises(ValueError):
            q.retire(self.root,self.name,"9"*40,*self.args[-2:])

    def test_corruption_blocks_retirement(self):
        with self.assertRaises(ValueError):
            q.verify_packet(self.archive+b"x",self.sig)
        shard = self.ckpt/"model.safetensors"
        shard.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            q.retire(*self.args)
        self.assertTrue(shard.is_file())

    def test_changed_native_evidence_keeps_weights(self):
        (self.ckpt/"trainer_state.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            q.retire(*self.args)
        self.assertTrue((self.ckpt/"model.safetensors").is_file())


if __name__ == "__main__":
    unittest.main()
