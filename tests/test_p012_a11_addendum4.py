import hashlib
import json
from dataclasses import replace
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from zipfile import ZipFile

from experiments.p012 import a11_addendum4_data as data
from experiments.p012 import a11_grid as grid
from experiments.p012 import a11_v1 as sampled
from experiments.p012.evaluation import EvalConfig
from experiments.p012.training_config import grid_dose, training_config


class Addendum4Tests(unittest.TestCase):
    def test_grid_rows_doses_and_unchanged_main_grid_baselines(self):
        arms = grid.arms().values()
        p1 = [a for a in arms if a.group == "p1"]
        h2 = [a for a in arms if a.group == "h2"]
        self.assertEqual((len(p1), sum(a.p > 0 for a in p1), len(h2)), (18, 15, 8))
        self.assertEqual({(a.p, a.k, a.e, a.lr) for a in h2}, {
            (p,k,e,lr) for p,k,e in ((512,1,2),(4096,1,2),(512,8,2),(512,1,16))
            for lr in ((3e-6,1e-5,3e-5) if (p,e)==(512,2) else (1e-5,))})
        for a in p1:
            if a.p:
                cell = grid.SHAPES[a.p, a.k, a.e]
                self.assertEqual(grid_dose(cell)["expected_updates"], a.p // 4)
                def config(c):
                    return training_config("model","revision",a.family,"rows","in","out",17,c)
                self.assertEqual(config(cell), config("L"))
                continue
            cfg, raw = grid.eval_request(a, None, grid.REPORT)
            ref = grid.read(grid.REVIEW / "EVALUATION_SOURCES.json")[a.model + "_" + a.task]
            with ZipFile(grid.REPORT / ref["path"]) as z:
                original = json.loads(z.read("evaluation/generation/MANIFEST.json"))
                self.assertEqual(original["input_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertEqual(original["chat_template_sha256"], grid.sha256_file(Path(cfg["chat_template_file"])))
                exclusions = {"model","training_run_id","checkpoint_manifest_sha256","chat_template_file"}
                self.assertEqual({k:v for k,v in cfg.items() if k not in exclusions},
                                 {k:v for k,v in original["config"].items() if k not in exclusions})
                self.assertEqual(cfg["model"], grid.MODEL_IDS[a.model])
                self.assertIsNone(cfg["training_run_id"])

    def test_exact_prefixes_original_k8_and_v1_bindings(self):
        files = grid.read(data.REVIEW / "DATA.json")
        for task, packet in (("gsm8k","llama_base"),("math","qwen_instruct")):
            with ZipFile(grid.REPORT / f"tier1_{packet}_{task}_s17_v1/L_evidence.zip") as z:
                original = z.read("training/inputs/examples.jsonl")
            self.assertEqual(hashlib.sha256(original).hexdigest(), files["prefixes"][task]["source"]["sha256"])
            for n in data.SIZES:
                path, spec = grid.dataspec(grid.Arm("p1",packet,task,n), Path("/unused"), None)
                self.assertEqual(spec["rows"],n)
                self.assertEqual(path.read_bytes(),b"".join(original.splitlines(keepends=True)[:n]))
        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            spec = files["h2_k8"]
            with ZipFile(grid.checked(grid.REPORT / spec["original_archive"], spec["archive_sha256"])) as z:
                original = z.read(spec["member"])
            path = private / "c6_frozen_v1/gsm8k/K8.jsonl"
            path.parent.mkdir(parents=True)
            path.write_bytes(original)
            arm = grid.Arm("h2","llama_instruct","gsm8k",512,8)
            self.assertEqual(grid.dataspec(arm,private,None),(path,spec))
            path.write_bytes(original[:-1])
            with self.assertRaises(ValueError):
                grid.dataspec(arm,private,None)
            data.freeze_checkpoints(grid.REPORT,private)
            self.assertEqual((private/"V1_CHECKPOINTS.json").read_bytes(),(data.REVIEW/"V1_CHECKPOINTS.json").read_bytes())

    def test_all_sampled_configs_preserve_the_original_greedy(self):
        specs = grid.read(data.REVIEW / "V1_CHECKPOINTS.json")
        self.assertEqual(sum(s["questions"] * s["draws"] for s in specs.values()),156072)
        for spec in specs.values():
            with ZipFile(grid.REPORT / spec["archive"]) as z:
                raw=z.read("evaluation/inputs.jsonl")
            cfg=sampled.sampled_config(spec,raw)
            self.assertEqual(set(k for k in cfg if cfg[k] != spec["greedy_config"][k]) - {"chat_template_file"},
                             {"temperature","n"})
            self.assertEqual((cfg["temperature"],cfg["top_p"],cfg["n"]),(0.7,1.0,spec["draws"]))
            with self.assertRaises(ValueError):
                sampled.sampled_config(spec,raw[:-1])

    def test_sampled_worker_passes_distinct_per_request_seeds_to_engine(self):
        rows = [{"id":"z"},{"id":"a"},{"id":"m"}]
        prompts = [{"prompt_token_ids":[i]} for i in range(3)]
        class Engine:
            def generate(self, inputs, params, use_tqdm):
                return [SimpleNamespace(prompt_token_ids=p["prompt_token_ids"], outputs=[
                    SimpleNamespace(index=0,token_ids=[q.seed,7],text="answer",finish_reason="stop",stop_reason=7)])
                    for p,q in zip(inputs,params,strict=True)]
        base=EvalConfig("test","rev","omi2","gsm8k","qwen",temperature=0.7)
        for draws in (4,8):
            with tempfile.TemporaryDirectory() as temp:
                out=Path(temp)
                sampled.generate_draws(replace(base,n=draws),rows,prompts,Engine(),SimpleNamespace,{"stop_token_ids":[7]},out)
                actual=[json.loads(s) for s in (out/"raw.jsonl").read_bytes().splitlines()]
                self.assertEqual(len(actual),3*draws)
                self.assertEqual({r["sampling_seed"] for r in actual},set(range(20261203,20261203+3*draws)))
                for r in actual:
                    i=r["question_position"];j=r["draw"]
                    self.assertEqual((r["id"],r["token_ids"],r["stopped_on_terminator"]),
                                     (rows[i]["id"],[20261203+i*draws+j,7],True))
                ids=[r["id"] for r in rows]
                labels=[{**r,"correct":r["draw"]%2==0} for r in reversed(actual)]
                self.assertEqual([r["p"] for r in sampled.question_scores(ids,labels,draws)],[0.5]*3)
                with self.assertRaises(ValueError):
                    sampled.question_scores(ids,labels[:-1],draws)
                with self.assertRaises(ValueError):
                    sampled.question_scores(ids,labels[:-1]+[labels[0]],draws)


if __name__ == "__main__":
    unittest.main()
