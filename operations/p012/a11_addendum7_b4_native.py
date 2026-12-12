"""CPU-only native verification of private B3 inputs and historical releases. Output contains no source text."""
import argparse
import json
from types import SimpleNamespace

from experiments.p012 import a11_logiqa as b3
from experiments.p012.evaluation import sha256_file


def native_data():
    private = b3.ROOT / "private"
    inputs, draws, maximum, seed, testsha = b3.inputs(private, "test")
    result = {"task": "logiqa", "questions": len(inputs), "evaluation_sha256": testsha, "draws": draws,
              "max_tokens": maximum, "seed_base": seed, "models": {}, "files": {}, "references": {}, "cpu_only": True}
    model = b3.model_spec("qwen")
    tok = b3.template_tokenizer(b3.checked_snapshot("qwen"), "qwen")
    index = b3.REPORT / "c1" / (model["repo"].replace("/", "__") + "_FILES.json")
    result["models"][model["repo"]] = {"revision": model["revision"], "files_checked": len(model["files"]),
                                       "manifest_sha256": sha256_file(index)}
    for arm in ("L", "P", "R", "S4"):
        _, name = b3.ARMS[arm]
        if name not in result["files"]:
            path, rows = b3.read_examples(private, name)
            length = b3.full_lengths(rows, tok)
            if length["over_training_cutoff"]:
                raise ValueError("LogiQA training data would be truncated")
            result["files"][name] = {"sha256": sha256_file(path), "rows": len(rows), "length_report": length,
                                     "identities_sha256": sha256_file(b3.A10 / "data" / (name+"_identities.json"))}
        path = b3.training_dir("qwen", arm) / "MANIFEST.json"
        m = b3.read(path)
        if (m["dataset"]["sha256"] != result["files"][name]["sha256"]
                or m["length_report"] != result["files"][name]["length_report"]):
            raise ValueError("Original B3 receipt differs from the current file or tokenizer")
        result["references"][arm] = {"training_manifest_sha256": sha256_file(path), "evaluation_input_sha256": testsha}
    return result


def replay():
    from operations.p012.a11_addendum7_b4_evidence import public_choices
    evidence = {}
    for arm in ("L", "P", "R", "S4"):
        for seed in ((17, 29) if arm != "S4" else (17,)):
            directory = b3.ROOT / "runs" / f"a11_b3_qwen_{arm.lower()}_test_s{seed}"
            blob, scores = public_choices(b3.ROOT / "private", SimpleNamespace(arm=arm, result_dir=directory))
            evidence[f"{arm}_s{seed}"] = {"choices_sha256": b3.digest(blob), "scores": scores,
                                          "private_raw_sha256": sha256_file(directory / "raw.jsonl")}
    return evidence


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("data", "replay"))
    args = p.parse_args()
    print(json.dumps(native_data() if args.mode == "data" else replay(), indent=2))
