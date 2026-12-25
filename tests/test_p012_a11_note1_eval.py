import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from experiments.p012 import a11_note1_eval as note
from experiments.p012.evaluation import prompt_text
from experiments.p012.scoring import label_response

MODEL = "qwen_instruct"
VAL = dict(mode="m2_val", model=MODEL, task="gsm8k")
TEST = dict(VAL, mode="m2_test", validation_correct={"c": 100, "b": 100, "a": 10})


class Tokenizer:
    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        assert tokenize and add_generation_prompt
        message, = messages
        assert message["role"] == "user"
        return list(message["content"].encode())


class FakeEngine:
    def __init__(self, **kw):
        self.kw = kw

    def get_tokenizer(self):
        return Tokenizer()

    def generate(self, prompts, params, use_tqdm):
        outputs = []
        for i, p in enumerate(prompts):
            cfg = params[i] if isinstance(params, list) else params
            if cfg.temperature == 0.7:
                assert cfg.seed == 20261203 + i
            else:
                assert cfg.temperature == 0 and cfg.seed == 17
            assert cfg.max_tokens == 4096 and cfg.n == 1
            completion = SimpleNamespace(index=0, text=r"\boxed{9} then \boxed{2}",
                                         finish_reason="stop", token_ids=[3, 2], stop_reason=2)
            outputs.append(SimpleNamespace(**p, outputs=[completion]))
        return outputs


class NoteOneTests(unittest.TestCase):
    def test_prompt_bytes_no_double_wrapping(self):
        cfg = SimpleNamespace(protocol="omi2", apply_chat_template=True, template_family="qwen")
        problem = r"{problem} x^{2} + \frac{1}{2}"
        for key, reference in (("a", prompt_text(problem, "omi2")),
                               ("b", prompt_text(problem, "li_release_math")),
                               ("c", problem + "\n" + r"Please reason step by step, and put your final answer within \boxed{}.")):
            self.assertEqual(bytes(note.render(key, dict(problem=problem), Tokenizer(), cfg)), reference.encode())
        self.assertEqual(note.PROMPTS["c"].count("\\"), 1)

    def test_first_max_validation_only(self):
        self.assertEqual(note.stages(VAL), {"b": "b", "c": "c"})
        self.assertEqual(note.stages(TEST), {"test": "b"})
        self.assertEqual(note.select(dict(c=500, b=500, a=500)), "a")
        self.assertEqual(note.select(dict(c=20, a=15, b=10)), "c")
        for bad in [dict(a=5, b=1, c=501), dict(a=5, b=1, c=True), dict(a=5, c=0), dict(a=1, b=2, c=3, d=4)]:
            with self.assertRaises(ValueError):
                note.select(bad)
        for req in [dict(VAL, prompt="b"), dict(TEST, test_accuracy=0), dict(VAL, model="llama_base")]:
            with self.assertRaises(ValueError):
                note.stages(req)

    def test_24_final_math_only(self):
        all_requests = [note.m3_request(m, d, a) for m in note.train.FAMILIES for d in note.train.DRAWS
                        for a in note.train.SHAPES]
        self.assertEqual(len({note.train.run_id(*note.selection(r)) for r in all_requests}), 24)
        for r in all_requests:
            self.assertEqual(note.stages(r), {"sampled": "a"})
            for changes in [dict(task="gsm8k"), dict(arm="K4"), dict(epoch=8), dict(lr=1e-6),
                            dict(epoch=2 if r["arm"] == "R" else 16), dict(draw=20261206), dict(attempt=True)]:
                with self.assertRaises(ValueError):
                    note.stages({**r, **changes})

    def test_frozen_seed_series(self):
        seeds = [note.v1.sample_seed(i, 1, 0) for i in range(5000)]
        self.assertEqual(seeds, list(range(20261203, 20266203)))
        self.assertEqual(note.digest(json.dumps(seeds).encode()),
                         "df2703fa23503484e7e7cd2d19e370d746e793bcf67609514f4644977430df97")

    def test_omi2_scoring_with_li_prompt(self):
        self.assertTrue(label_response(r"\boxed{4} then \boxed{2}", "2", "omi2", "math")["correct"])
        self.assertTrue(label_response(r"\boxed{12\%}", "12", "omi2", "gsm8k")["correct"])
        self.assertFalse(label_response("Final Answer: 2", "2", "omi2", "math")["correct"])

    def test_raw_seed_drift_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "raw.jsonl"
            path.write_text(json.dumps(dict(id="q", draw=0, question_position=0, sampling_seed=17)))
            with self.assertRaisesRegex(ValueError, "sampling seed"):
                note.check_raw(path, [{"id": "q"}], True)

    def test_generate_score_contract(self):
        for req in (VAL, TEST, note.m3_request(MODEL, 20261203, "R")):
            with self.subTest(req), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                endpoint = note.train.read(note.c1.REVIEW / "ENDPOINTS.json")[req["model"]+"_"+req["task"]]
                cfg = note.EvalConfig(**endpoint["greedy_config"])
                rows = [dict(id=str(i), gold=str(i+2), problem="sample") for i in range(2)]
                blob = b"".join((json.dumps(r)+"\n").encode() for r in rows)
                if req["mode"] == "m3":
                    run = note.train.run_id(*note.selection(req))
                    path = out / "training" / run / "CHECKPOINT_FILES.json"
                    path.parent.mkdir(parents=True)
                    path.write_text("[]")
                    cfg = note.replace(cfg, temperature=0.7)
                    effective = note.replace(cfg, model="checkpoint:"+run, training_run_id=run,
                                             checkpoint_manifest_sha256=note.sha256_file(path))
                else:
                    effective = cfg
                vllm = SimpleNamespace(LLM=FakeEngine, SamplingParams=SimpleNamespace)
                transformers = SimpleNamespace(GenerationConfig=SimpleNamespace(
                    from_pretrained=lambda weights: SimpleNamespace(eos_token_id=2)))
                with (patch.dict("sys.modules", vllm=vllm, transformers=transformers),
                      patch.dict("os.environ", P012_CODE_COMMIT="a"*40),
                      patch.object(note, "inputs", return_value=(cfg, blob, rows)),
                      patch.object(note, "weights_for", return_value=(effective, "unused", {})),
                      patch.object(note, "verify_versions", return_value={}),
                      patch.object(note, "termination_tokens", return_value={"stop_token_ids": [2]})):
                    note.evaluate(req, out, out)
                    result = note.score(req, out, out)
                self.assertEqual(result, note.train.read(out / "row.json"))
                if req["mode"] == "m2_val":
                    self.assertEqual(result, dict(req, b=1, c=1))
                elif req["mode"] == "m2_test":
                    self.assertEqual(result, dict(req, selected="b", greedy={"0": 1, "1": 0}))
                else:
                    self.assertEqual(result, dict(req, sampled={"0": 1, "1": 0}))
