"""Verify both tokenizers against the same private B3 examples on CPU."""
import json

from experiments.p012 import a11_logiqa as b3
from experiments.p012.evaluation import sha256_file
from operations.p012.a11_addendum7_b4_native import native_data


def data():
    prior = native_data()
    report = b3.REPORT / "amendment11_addendum7_review_b_v1"
    if prior != b3.read(report / "LOGIQA_DATA.json"):
        raise ValueError("B3 archive, Qwen tokenizer or test bytes differ")
    result = {"protocol": "9a5e80486c38bc9c796adfd2612bea408f902f61", "cpu_only": True,
              "evaluation_sha256": prior["evaluation_sha256"], "questions": prior["questions"],
              "prior_data_sha256": sha256_file(report / "LOGIQA_DATA.json"), "models": {}, "files": {}}
    for family in ("llama3", "qwen"):
        model = b3.model_spec(family)
        index = b3.REPORT / "c1" / (model["repo"].replace("/", "__") + "_FILES.json")
        result["models"][family] = {"repo": model["repo"], "revision": model["revision"],
                                    "files_checked": len(model["files"]), "manifest_sha256": sha256_file(index)}
        tok = b3.template_tokenizer(b3.checked_snapshot(family), family)
        files = result["files"][family] = {}
        for name in (("p512_k1", "p4096_k1") if family == "llama3" else ("p512_k1",)):
            path, rows = b3.read_examples(b3.ROOT / "private", name)
            spec = prior["files"][name]
            if (sha256_file(path), len(rows)) != (spec["sha256"], spec["rows"]):
                raise ValueError("Training hashes or counts differ")
            files[name] = dict(spec, length_report=b3.full_lengths(rows, tok))
    return result


if __name__ == "__main__":
    print(json.dumps(data(), indent=2))
