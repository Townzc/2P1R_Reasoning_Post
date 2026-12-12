"""Authenticate the B3 references and compare every B4 candidate without model execution."""
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from experiments.p012 import a11_b4 as b4, a11_logiqa as b3
from experiments.p012.evaluation import sha256_file
from operations.p012.a11_addendum7_b4_exec import MODULE, cell_args, adam
from operations.p012.a11_addendum7_exec import DEVICES, TRANSPORT, TRANSPORT_SHA
from operations.p012.a11_addendum7_review import write, record

ROOT = b4.REVIEW_B
B3_HEAD = "085f5ffcce3604ed25d5574d0760fc6c6021a50d"


def equivalent_source():
    old = subprocess.check_output(["git", "show", B3_HEAD + ":experiments/p012/a11_logiqa.py"])
    def funcs(raw):
        return {n.name: n for n in ast.parse(raw).body if isinstance(n, ast.FunctionDef)}
    before, after = funcs(old), funcs(Path(b3.__file__).read_bytes())
    def compare(a, b):
        if ast.dump(a) != ast.dump(b):
            raise ValueError("B3 evaluation or serialization changed")
        return sha256(ast.dump(a).encode()).hexdigest()
    names = ("read_examples", "model_spec", "template_tokenizer", "full_lengths", "inputs", "pilot_scorer",
             "frozen_classifier", "screen", "extension", "tolerant_correct", "counts", "checked_snapshot")
    same = {name: compare(before[name], after[name]) for name in names}
    def call(fn, target):
        node, = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == target]
        return node
    for target in ("LLM", "SamplingParams", "termination_tokens"):
        same[target] = compare(call(before["generate"], target), call(after["generate"], target))
    for name in ("choice_rows", "outcomes"):
        # Exclude only the result-directory wiring and forwarding of the B4 cell identity.
        start = 2 if name == "outcomes" else 1
        def core(fn):
            return ast.Module([n for n in fn.body[start:] if not (isinstance(n, ast.Assign)
                              and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "directory")], [])
        same[name] = compare(core(before[name]), core(after[name]))
    if sha256_file(adam.SCRIPT) != b4.ADAPTER or sha256_file(TRANSPORT) != TRANSPORT_SHA:
        raise ValueError("Adapter changed")
    return {"baseline": B3_HEAD, "matching_ast_sha256": same, "adam_adapter_sha256": b4.ADAPTER,
            "generation_transport_sha256": TRANSPORT_SHA, "classifier_sha256": b3.CLASSIFIER_SHA256}


def sources():
    refs = {}
    for arm in (*b4.MAIN, "S4"):
        folder = "amendment11_b3_addendum5_v1/seed17" if arm == "S4" else "amendment11_b3_corrected_qwen_s17_v1"
        path = b3.REPORT / folder / (arm + ".zip")
        with ZipFile(path) as z:
            raw = z.read("training/MANIFEST.json")
            m = json.loads(raw)
            results = json.loads(z.read("RESULTS.json"))
            complete = json.loads(z.read("evaluation/COMPLETE.json"))
            if (m["model"] != b3.model_spec("qwen") or results["training_file_sha256"] != m["dataset"]["sha256"]
                    or m["config"]["learning_rate"] != 1e-5 or m["config"]["seed"] != 17
                    or complete["input_sha256"] != results["eval_input_sha256" if arm == "S4" else "test_input_sha256"]):
                raise ValueError("B3 evidence binding differs")
            refs[arm] = {**record(path, b3.REPORT), "data_sha256": m["dataset"]["sha256"],
                         "training_manifest_sha256": sha256(raw).hexdigest(), "config": m["config"], "dose": m["dose"],
                         "length_report": m["length_report"], "evaluation_sha256": complete["input_sha256"],
                         "strict_correct": results["scores"]["strict_correct"], "private_raw_sha256": complete["raw_sha256"]}
    return refs


def verify_export():
    from operations.p012 import a11_b3_addendum5_analysis as previous
    released = b3.read(ROOT / "B3_EXPORT_REPLAY.json")
    if not released["matched"] or released["responses"] != 7*1572:
        raise ValueError("Incorrect native B3 replay scope")
    expected = {}
    for arm in (*b4.MAIN, "S4"):
        for seed in ((17, 29) if arm != "S4" else (17,)):
            ep = previous.endpoint(previous.ROOT, arm, seed)
            expected[f"{arm}_s{seed}"] = {k: ep[k] for k in ("choices_sha256", "scores", "private_raw_sha256")}
    if released["endpoints"] != expected:
        raise ValueError("Private re-extraction and published B3 choices differ")


def main():
    verify_export()
    write(ROOT, "LOGIQA_SOURCES.json", sources())
    checks = []
    for c in b4.registered():
        cmd = [sys.executable, "-B", "-m", MODULE, "check", *cell_args(c)]
        row = json.loads(subprocess.check_output(cmd))
        if row != c.check():
            raise ValueError("B4 CLI differs from the registered receipt")
        checks.append(row)
    counts = Counter(r["block"] for r in checks)
    if counts != {"b4_1": 6, "b4_2": 2, "b4_3": 3, "b4_4": 9}:
        raise ValueError("Unexpected B4 candidate count")
    write(ROOT, "LOGIQA_CHECKS.json", {"candidate_counts": dict(counts), "conditional_maximum": 3,
          "devices": DEVICES, "source_comparison": equivalent_source(), "checks": checks})


if __name__ == "__main__":
    main()
