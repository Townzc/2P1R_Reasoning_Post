"""Offline M1 tests with synthetic token IDs, no checkpoint or training data."""
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from experiments.p012 import a11_note1_m1 as m1


class Tokenizer:
    pad_token_id = 6

    def apply_chat_template(self, messages, chat_template, tokenize, add_generation_prompt):
        assert len(messages) == 1 and messages[0]["role"] == "user"
        assert chat_template and tokenize and add_generation_prompt
        return [1, 2, 3]

    def encode(self, text, add_special_tokens):
        assert not add_special_tokens
        end = "<|im_end|>\n" if text.endswith("\n") else "<|eot_id|>"
        assert text.endswith(end)
        return [4] * len(text[:-len(end)]) + ([5, 6] if end.endswith("\n") else [5])


class Native:
    def __init__(self, family="qwen", corrupt=None):
        self.family, self.corrupt = family, corrupt

    def preprocess_dataset(self, examples):
        assert examples["_prompt"][0][0]["content"] == "private problem"
        answer = examples["_response"][0][0]
        assert answer["role"] == "assistant"
        target = [4] * len(answer["content"]) + [5] + ([6] if self.family == "qwen" else [])
        result = dict(input_ids=[[1, 2, 3] + target], labels=[[-100] * 3 + target],
                      attention_mask=[[1] * (3 + len(target))])
        if self.corrupt:
            result[self.corrupt][0][-1] = 0
        return result


def raw(text="xy", **kwargs):
    return json.dumps(dict(problem="private problem", solution=text, **kwargs)).encode() + b"\n"


def example(index, text):
    return m1.encode(raw(text), index, "qwen", Tokenizer(), Native(), "template")


class MaskTest(unittest.TestCase):
    def test_both_terminators_and_hashes(self):
        for family, end in (("qwen", [5, 6]), ("llama3", [5])):
            line = raw(training_tokens={family: 5 + len(end)})
            e = m1.encode(line, 0, family, Tokenizer(), Native(family), "template")
            self.assertEqual(e.labels, [-100] * 3 + [4, 4] + end)
            self.assertEqual(e.record["target_tokens"], 2 + len(end))
            self.assertEqual(e.record["row_sha256"], sha256(line).hexdigest())

    def test_native_disagreement_is_fatal(self):
        for field in ("input_ids", "labels", "attention_mask"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "LLaMA-Factory"):
                m1.encode(raw(), 0, "qwen", Tokenizer(), Native(corrupt=field), "template")

    def test_no_truncation_or_changed_lengths(self):
        with self.assertRaisesRegex(ValueError, "truncate"):
            example(0, "x" * 4092)
        self.assertEqual(len(example(0, "x" * 4091).ids), 4096)
        with self.assertRaisesRegex(ValueError, "length"):
            m1.encode(raw(training_tokens={"qwen": 6}), 0, "qwen", Tokenizer(), Native(), "template")

    def test_safe_names(self):
        for invalid in (["x=x"], ["../x=/test"], ["x=/a", "x=/b"], ["=test"]):
            with self.assertRaises(ValueError):
                m1.data_paths(invalid)

    def test_batch_budget(self):
        examples = [example(i, "x" * n) for i, n in enumerate((3, 1, 4, 2, 3))]
        self.assertEqual([[e.record["index"] for e in b] for b in m1.batches(examples, 3, 16)],
                         [[1, 3], [0, 4], [2]])
        with self.assertRaisesRegex(ValueError, "budget"):
            list(m1.batches(examples, 3, 8))

    def test_check_no_weights_or_sensitive_fields(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "config.json").write_text('{"model_type":"qwen2"}')
            (root / "tokenizer.json").write_text("private vocabulary")
            (root / "data.jsonl").write_bytes(raw("private solution"))
            args = SimpleNamespace(mode="check", data=[f"{n}={root}/data.jsonl" for n in ("train", "held")],
                                   family="qwen", model=root, tokenizer=None, out=root / "output",
                                   batch_size=32, max_batch_tokens=16384, chunk_tokens=1024)
            origin = json.dumps({"vcs_info": {"commit_id": m1.LI_COMMIT}})
            with patch.object(m1, "verify_versions", return_value={}), \
                    patch.object(m1.metadata, "distribution") as dist, \
                    patch.object(m1, "encoder", return_value=(Tokenizer(), Native())), \
                    patch.object(m1, "load_model") as weights:
                dist.return_value.read_text.return_value = origin
                groups = m1.run(args)["groups"]
                weights.assert_not_called()
                with self.assertRaises(FileExistsError):
                    m1.run(args)
            self.assertEqual(groups["held"], groups["train"])
            self.assertEqual(groups["held"]["mask_sha256"], groups["held"]["output_sha256"])
            for file in args.out.iterdir():
                text = file.read_text()
                self.assertNotIn(temp, text)
                self.assertNotIn("private", text)
                self.assertNotIn('"input_ids"', text)
                self.assertNotIn('"labels"', text)

    def test_token_pooling_and_check_equality(self):
        examples = [example(0, "x"), example(1, "xxxx")]
        metrics = [dict(correct=3, loss_sum=1.0), dict(correct=0, loss_sum=17.0)]
        with TemporaryDirectory() as temp:
            check = m1.write_group(Path(temp) / "check", "abc", examples, None)
            measured = m1.write_group(Path(temp) / "rows", "abc", examples, metrics)
            self.assertEqual(measured["mask_sha256"], check["output_sha256"])
            self.assertEqual(measured["accuracy"], 1 / 3)
            self.assertEqual(measured["mean_loss"], 2)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "Requires CPU torch")
    def test_causal_shift_right_padding_and_chunking(self):
        import torch
        from torch.nn.functional import cross_entropy

        # Each hidden state predicts the successor of the token at that position.
        # A prompt has three tokens. Padding shares ID 6 with the real final target.
        calls = []

        def decoder(input_ids, attention_mask, use_cache, return_dict):
            self.assertFalse(use_cache)
            self.assertTrue(return_dict)
            self.assertFalse(torch.is_grad_enabled())
            self.assertEqual(attention_mask.sum(1).tolist(), [6, 7, 9])
            return SimpleNamespace(last_hidden_state=input_ids.unsqueeze(-1))

        def project(hidden):
            calls.append(hidden.shape[0])
            return torch.nn.functional.one_hot((hidden.squeeze(-1) + 1) % 8, 8).float()

        model = SimpleNamespace(base_model=decoder, get_output_embeddings=lambda: project)
        examples = [example(i, text) for i, text in enumerate(("xxxx", "x", "xx"))]
        rows = m1.forward(model, examples, 6, 3, 27, 2, device="cpu")
        self.assertEqual(calls, [2] * 6 + [1])
        for ex, r in zip(examples, rows):
            labels = torch.tensor(ex.labels[1:])
            logits = project(torch.tensor(ex.ids[:-1]).unsqueeze(-1))
            ref = cross_entropy(logits, labels, ignore_index=-100, reduction="none")
            self.assertEqual(r["correct"], 3)
            self.assertAlmostEqual(r["loss_sum"], math.fsum(ref.tolist()), places=6)


if __name__ == "__main__":
    unittest.main()
