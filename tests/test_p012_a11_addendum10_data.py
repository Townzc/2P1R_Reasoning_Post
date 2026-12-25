"""Offline checks against the public main-grid, P1 and C1 freezes."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from experiments.p012 import a11_addendum10_data as a


class A10Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.requests = a.registered()
        cls.checks = a.c1.read(a.REVIEW/"DATA_CHECKS.json")

    def test_replay_public_registration(self):
        self.assertEqual(a.sha256_file(Path(a.__file__)), self.checks["data_source_sha256"])
        self.assertEqual(a.digest(a.encode(self.requests)), self.checks["requests_sha256"])
        self.assertEqual(self.checks["protocol"], a.PROTOCOL)
        self.assertEqual(self.checks["amendment"], a.AMENDMENT)
        self.assertEqual(self.checks["deterministic_env"], a.c1.DETERMINISTIC_ENV)
        self.assertEqual(self.checks["training_versions"], a.c1.VERSIONS)
        self.assertEqual(self.checks["eval_versions"], a.grid.EVAL_VERSIONS)
        self.assertEqual(Counter(r["block"] for r in self.requests), {"S1":12,"S2":27})
        self.assertEqual(len({r["data_file"] for r in self.requests}), 14)
        for r in self.requests:
            self.assertRegex(r["run_id"], "^[a-z0-9_]+$")
            cfg = r["config"]
            self.assertEqual((cfg["per_device_train_batch_size"],cfg["gradient_accumulation_steps"],
                              cfg["lr_scheduler_type"],cfg["cutoff_len"],cfg["save_strategy"],
                              cfg["seed"],cfg["data_seed"],cfg["num_train_epochs"],cfg["learning_rate"]),
                             (8,1,"cosine",4096,"no",17,17,r["epochs"],r["lr"]))
            self.assertEqual(r["steps"]*8, r["n"]*r["epochs"])
            self.assertEqual(r["first_loss"] is None, r["block"] != "S1")
            receipt = self.checks["training"][r["model"]][r["data_file"]]
            self.assertEqual(receipt["rows"],r["n"])
            self.assertEqual(receipt["byte_identical_rows"],r["n"])
            self.assertEqual(receipt["sha256"],r["data_sha256"])
            self.assertEqual((receipt["holdout_and_demo_overlap"],receipt["over_cutoff_rows"]),(0,0))
            self.assertLessEqual(receipt["max_full_tokens"],4096)
        for blob in (a.encode(self.requests),a.encode(self.checks)):
            for private in (b"/Users/",b"/root/",b".local/",b"raw_problem",b'"gold"',b'"token_ids"'):
                self.assertNotIn(private,blob)

    def test_each_historical_source_and_first_step(self):
        controls = self.checks["s1_controls"]
        self.assertEqual(len(controls),21)
        self.assertEqual(a.digest("".join(x["sha256"] for x in controls).encode()),a.CONTROL_SHA)
        refs = {(r["model"],r["n"]):r for r in self.requests if r["block"]=="S1"}
        for c in controls:
            path = a.archive(c["model"],c["task"],c["n"],c["epochs"])
            self.assertEqual(c["archive"],str(path))
            self.assertEqual(c["sha256"],a.sha256_file(path))
            with ZipFile(path) as z:
                raw = z.read("training/inputs/examples.jsonl")
                state = z.read("training/checkpoint/trainer_state.json")
                self.assertEqual(c["labels_sha256"],a.digest(z.read("scores/labels.jsonl")))
                self.assertEqual(c["test_sha256"],a.digest(z.read("evaluation/inputs.jsonl")))
            self.assertEqual(c["data_sha256"],a.digest(raw))
            self.assertEqual(c["first_loss_sha256"],a.digest(state))
            self.assertEqual(c["first_loss"],json.loads(state)["log_history"][0]["loss"])
            if c["n"] < 512:
                self.assertEqual(raw,(a.PREFIXES/f"prefixes/{c['task']}/p{c['n']}_k1.jsonl").read_bytes())
            if c["n"] <= 128:
                req = refs.pop((c["model"],c["n"]))
                for key in ("data_sha256","first_loss","first_loss_sha256"):
                    self.assertEqual(req[key],c[key])
        self.assertFalse(refs)

    def test_conditional_grid(self):
        by_draw = a.data.read(a.c1.DATA)["tasks"]["math"]["draws"]
        for draw in a.c1.DRAWS:
            group = [r for r in self.requests if r["draw"]==draw]
            self.assertEqual({(r["n"],r["epochs"],r["lr"]) for r in group},
                             {(n,e,lr) for n,e in ((32,2),(32,16),(256,2)) for lr in (1e-6,3e-6,1e-5)})
            for req in group:
                receipt = self.checks["training"]["llama_instruct"][req["data_file"]]
                self.assertEqual(receipt["source_512_sha256"],by_draw[str(draw)]["files"]["p512_k1.jsonl"]["sha256"])

    def test_refuse_changed_request_or_loss_contract(self):
        for index, changes in [(0,dict(epochs=2)),(0,dict(n=256)),(0,dict(first_loss=None)),
                              (12,dict(first_loss=1.0)),(15,dict(draw=20261208)),(-1,dict(steps=1023))]:
            altered = deepcopy(self.requests)
            altered[index].update(changes)
            with self.assertRaises(ValueError):
                a.validate(altered)
        with self.assertRaises(ValueError):
            a.validate(self.requests[:-1])
        altered = deepcopy(self.requests)
        altered[0]["config"]["train_on_prompt"] = True
        with self.assertRaises(ValueError):
            a.validate(altered)

    def test_preserve_raw_whitespace_and_refuse_substitution(self):
        source = b"".join((f"row {i}  \n").encode() for i in range(512))
        self.assertEqual(a.prefix(source,2),b"row 0  \nrow 1  \n")
        with self.assertRaisesRegex(ValueError,"prefix"):
            a.prefix(source,2,b"row 0\nrow 1\n")
        with self.assertRaisesRegex(ValueError,"512-row"):
            a.prefix(source[:-1],2)

    def test_reject_overlength_and_holdout(self):
        row = dict(parent_id="parent", task="math", raw_problem="X", problem=a.prompt_text("X","omi2"),
                   solution="ok ",solution_hash=a.digest(b"ok"),training_tokens={"llama3":4096})
        tok = SimpleNamespace(apply_chat_template=lambda msgs,**kw:"prompt" if len(msgs)==1 else "promptok !",
                              encode=lambda text,**kw:[1]*4095)
        args = (a.encode(row).replace(b"\n",b"")+b"\n","math",1)
        with self.assertRaisesRegex(ValueError,"ineligible"):
            a.check_training(*args, set(), tok, None, "!")
        cfg = SimpleNamespace(template_family="llama3")
        with patch.object(a,"render_prompt_tokens",return_value=[2]):
            self.assertEqual(a.check_training(*args,{"parent"},tok,cfg,"!")["max_full_tokens"],4096)
        with patch.object(a,"render_prompt_tokens",return_value=[2,3]), self.assertRaisesRegex(ValueError,"cutoff"):
            a.check_training(*args,{"parent"},tok,cfg,"!")
