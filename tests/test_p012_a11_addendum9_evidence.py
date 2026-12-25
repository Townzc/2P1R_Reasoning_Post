"""CPU-only publication and destructive-boundary tests in private temp folders."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from operations.p012 import a11_addendum9_evidence as ev

CODE = "b"*40
PUSHED = "d"*40
TIMING = dict(wall_seconds=3.7, peak_gpu_memory_MiB_sampled=71110, code_commit=CODE, success=True,
              hardware="private host", python="private runtime")


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(ev.encode(data))
    return ev.sha(path.read_bytes())


def stage(folder, task, run, stage, train_hash, ck_hash, n):
    g = folder / stage / "generation"
    s = folder / stage / "scores"
    size = 500 if stage == "validation" else (1319 if task == "gsm8k" else 5000)
    ids = [f"x{i}" for i in range(size)]
    path = g.parent / "inputs.jsonl"
    g.mkdir(parents=True)
    s.mkdir()
    path.write_bytes(b"".join(ev.encode(dict(id=key, problem="private problem")) for key in ids))
    input_hash = ev.sha256_file(path)
    cfg = dict(task=task, n=n, chat_template_file="experiments/p012/templates/qwen.jinja", protocol="omi2", max_tokens=4096, temperature=.7 if n==8 else 0,
               model="/p012/a9/training/private" if run else "Qwen/model", training_run_id=run,
               checkpoint_manifest_sha256=ck_hash)
    proof = dict(training_run_id=run, training_manifest_sha256=train_hash, checkpoint_manifest_sha256=ck_hash)
    gen_hash = write(g/"MANIFEST.json", dict(code_commit=CODE, config=cfg, input_sha256=input_hash,
                                            checkpoint_verification=proof))
    write(g/"timing.jsonl", {"seconds": 1})
    with (g/"raw.jsonl").open("wb") as raw, (s/"labels.jsonl").open("wb") as labels:
        for j in range(n):
            for i, key in enumerate(ids):
                raw.write(ev.encode(dict(id=key, draw=j, text="sample answer", token_ids=[3],
                                         prompt_token_ids=[5, 6, 4], sampling_seed=20261203+i*n+j)))
                labels.write(ev.encode(dict(id=key, draw=j, correct=True)))
    raw_hash = ev.sha256_file(g/"raw.jsonl")
    write(g/"GENERATION_COMPLETE.json", dict(requests=size, draws=size*n, raw_sha256=raw_hash))
    write(s/"SUMMARY.json", dict(accuracy=1.0))
    write(s/"MANIFEST.json", dict(input_sha256=input_hash, raw_sha256=raw_hash,
                                  generation_manifest_sha256=gen_hash, code_commit=CODE,
                                  labels_sha256=ev.sha256_file(s/"labels.jsonl")))
    return dict.fromkeys(ids, n)


def example(root, epoch):
    model, task = "qwen_instruct", "gsm8k"
    req = dict(model=model, task=task, epoch=epoch)
    run, mh, ch = None, None, None
    if epoch:
        req.update(arm="R", draw=20261204, lr=1e-5, attempt=1)
        source = ev.train.run_id(model, task, req["draw"], "R", req["lr"])
        run = source if epoch == 16 else source+f"_step{epoch*64}"
        parent, work = root/"training"/source, root/"training"/run
        data = write(parent/"inputs/examples.jsonl", {"problem": "private problem"})
        spec = dict(model=model, task=task, seed=17, lr=req["lr"], draw=req["draw"], cell="R",
                    data={"sha256": data}, is_control_pair=False)
        m = dict(run_id=source, protocol=ev.train.PROTOCOL, code_commit=CODE, c1=spec,
                 package_a_sha256=ev.train.DATA_SHA, control_only=False,
                 effective_config={"output_dir": "/p012/a9/private"})
        mh = write(parent/"MANIFEST.json", m)
        if source != run:
            mh = write(work/"MANIFEST.json", dict(m, run_id=run, source_run=source,
                       source_manifest_sha256=mh, step=epoch*64))
        write(parent/"SMOKE.json", dict(observed=.4641, passed=True))
        write(parent/"TIMING.json", TIMING)
        write(parent/"checkpoint/trainer_state.json", dict(global_step=1024,
              log_history=[dict(step=i+1, loss=.4641) for i in range(1024)]))
        write(work/"STATUS.json", {"run_id": run, "success": True})
        for name in ("model-00001-of-00002.safetensors", "model-00002-of-00002.safetensors",
                     "config.json", "tokenizer.json", "tokenizer_config.json"):
            write(work/"checkpoint"/name, {})
        ch = write(work/"CHECKPOINT_FILES.json", ev.train.inventory(work/"checkpoint"))
    out = root / "evaluations" / (run or f"base_{model}_{task}")
    write(out/"TIMING.json", TIMING)
    write(out/"REQUEST.json", req)
    row = dict(req, val_correct=sum(stage(out, task, run, "validation", mh, ch, 1).values()))
    if epoch:
        row["greedy"] = stage(out, task, run, "greedy", mh, ch, 1)
        if epoch == 16:
            row["sampled"] = stage(out, task, run, "sampled", mh, ch, 8)
    write(out/("row.json" if run else "baseline.json"), row)
    (out/"generation.log").write_text("private host")
    return out, run


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_public_baseline_private_inputs_and_ack(self):
        out, run = example(self.root, 0)
        info = ev.package(self.root, out, run)
        self.assertEqual(info, ev.package(self.root, out, run))
        archive = self.root/"archive"/(out.name+".zip")
        row = (out/"baseline.json").read_bytes()
        with ZipFile(archive) as z:
            self.assertEqual(z.read("baseline.json"), row)
            self.assertIn(b"sample answer", z.read("validation/generation/raw.jsonl"))
            for name in z.namelist():
                self.assertNotIn("inputs", name)
                self.assertNotIn(b"private", z.read(name))
                self.assertNotIn(b"prompt_token_ids", z.read(name))
        with patch.object(ev.subprocess, "check_output", side_effect=[archive.read_bytes(), row]):
            ack = ev.verify_public(self.root, PUSHED, "file.zip", "row.json", info)
        with self.assertRaises(ValueError):
            ev.retire(self.root, **ack)
        with patch.object(ev.subprocess, "check_output", side_effect=[archive.read_bytes(), b"changed"]):
            with self.assertRaises(ValueError):
                ev.verify_public(self.root, PUSHED, "file.zip", "row.json", info)

    def test_intermediate_ack_then_immutable_receipt(self):
        out, run = example(self.root, 2)
        info = ev.package(self.root, out, run)
        self.assertEqual(info["endpoints"], ["validation", "greedy"])
        args = self.root, out.name, PUSHED, info["zip_sha256"], info["row_sha256"]
        work = self.root/"training"/run/"checkpoint"
        with self.assertRaises(ValueError):
            ev.retire(*args[:-1], "c"*64)
        native = out/"greedy/generation/raw.jsonl"
        old = native.read_bytes()
        native.write_bytes(old + b" ")
        with self.assertRaises(ValueError):
            ev.retire(*args)
        native.write_bytes(old)
        weights = sorted(work.glob("*.safetensors"))
        old = weights[-1].read_bytes()
        weights[-1].write_bytes(b"changed")
        with self.assertRaises(ValueError):
            ev.retire(*args)
        self.assertTrue(weights[0].exists())
        weights[-1].write_bytes(old)
        receipt = ev.retire(*args)
        self.assertEqual(receipt, ev.retire(*args))
        self.assertEqual(len(receipt["shards"]), 2)
        self.assertEqual(receipt, json.loads((self.root/"receipts"/(run+".json")).read_text()))
        self.assertFalse(list(work.glob("*.safetensors")))
        self.assertTrue((work/"config.json").is_file())
        self.assertEqual(len(receipt["tokenizers_kept_by_digest"]), 2)
        for entry in receipt["tokenizers_kept_by_digest"]:
            self.assertFalse((work/entry["path"]).exists())
            self.assertEqual(ev.sha256_file(self.root/"retired_tokenizer_blobs"/entry["sha256"]),entry["sha256"])

    def test_native_stream_roundtrip_and_replay(self):
        out, run = example(self.root, 2)
        signal = ev.package(self.root, out, run)
        gen = out/"greedy/generation"
        raw = (gen/"raw.jsonl").read_bytes()
        receipt = ev.retire(self.root, run, PUSHED, signal["zip_sha256"], signal["row_sha256"])
        self.assertEqual(len(receipt["native_streams"]), 2)
        self.assertFalse((gen/"raw.jsonl").exists())
        self.assertEqual(ev.native_raw(gen), raw)
        self.assertEqual(ev.package(self.root, out, run), signal)
        self.assertEqual(ev.retain_streams(self.root, run, signal["endpoints"]), receipt["native_streams"])

    def test_bad_compressed_stream_preserves_shards_and_native_bytes(self):
        out, run = example(self.root, 2)
        signal = ev.package(self.root, out, run)
        gen = out/"greedy/generation"
        raw = (gen/"raw.jsonl").read_bytes()
        (gen/"raw.jsonl.gz").write_bytes(ev.gzip.compress(b"other"))
        with self.assertRaisesRegex(ValueError, "Bad compressed stream"):
            ev.retire(self.root, run, PUSHED, signal["zip_sha256"], signal["row_sha256"])
        self.assertEqual((gen/"raw.jsonl").read_bytes(), raw)
        self.assertEqual(len(list((self.root/"training"/run/"checkpoint").glob("*.safetensors"))), 2)
        self.assertFalse((self.root/"receipts"/(run+".json")).exists())

    def test_final_complete_sampling_and_shard_alias(self):
        out, run = example(self.root, 16)
        info = ev.package(self.root, out, run)
        self.assertEqual(info["endpoints"], ["validation", "greedy", "sampled"])
        work = self.root/"training"/run/"checkpoint"
        shard = sorted(work.glob("*.safetensors"))[0]
        outside = self.root/"protected"
        shard.rename(outside)
        shard.symlink_to(outside)
        with self.assertRaises(ValueError):
            ev.retire(self.root, run, PUSHED, info["zip_sha256"], info["row_sha256"])
        self.assertTrue(outside.is_file())
        self.assertEqual(len(list(work.glob("*.safetensors"))), 2)

    def test_only_authorized_split_volume(self):
        target = self.root/"volume"/"training"
        target.mkdir(parents=True)
        (self.root/"training").symlink_to(target)
        with patch.object(ev.train, "ROOT", self.root), patch.object(ev, "TRAINING_TARGET", target):
            self.assertEqual(ev.directory(self.root, "training"), target.resolve())
            (target/"alias").symlink_to(self.root)
            with self.assertRaises(ValueError):
                ev.directory(self.root, "training", "alias")
            out, run = example(self.root, 2)
            info = ev.package(self.root, out, run)
            with self.assertRaises(FileNotFoundError):
                ev.retire(self.root, run, PUSHED, info["zip_sha256"], info["row_sha256"])
            self.assertTrue(list((target/run/"checkpoint").glob("*.safetensors")))
            with patch("operations.p012.a11_note1_evidence.verify_ack",return_value={"name":run}):
                receipt = ev.retire(self.root, run, PUSHED, info["zip_sha256"], info["row_sha256"])
            self.assertEqual(receipt["note1"]["name"],run)
            self.assertEqual(receipt["run"], run)

    def test_reject_cross_scope_and_sensitive_material(self):
        for bad in ("../../../", "qwen:token", "/etc"):
            with self.assertRaises(ValueError):
                ev.safe_name(bad)
        out, run = example(self.root, 0)
        write(out/"validation/generation/timing.jsonl", {"location": "/home/example/private"})
        with self.assertRaises(ValueError):
            ev.package(self.root, out, run)
        alias = self.root/"training"
        alias.symlink_to(out)
        with self.assertRaises(ValueError):
            ev.directory(self.root, "training")


if __name__ == "__main__":
    unittest.main()
