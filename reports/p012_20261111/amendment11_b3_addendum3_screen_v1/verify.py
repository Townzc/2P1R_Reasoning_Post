"""Reproduce the corrected B3 screen from the public six-field rows and teacher labels."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / "amendment11_b3_s17_v1"
TEACHER = HERE.parent / "amendment9_logiqa_results_review_v1/a9_t0_logiqa_9b_train_n8_v1/evidence.zip"
FIELDS = {"id", "draw", "gold", "strict_prediction", "recognition_category", "recognized_letter"}
LETTERS = {"A", "B", "C", "D"}
RECOGNIZED = {"explicit_letter", "exact_option_text"}


def verify_split(family, mode, evidence):
    blob = (HERE / family / (mode + ".jsonl")).read_bytes()
    assert sha256(blob).hexdigest() == evidence["choices_sha256"]
    with ZipFile(ORIGINAL / f"a11_b3_{family}_base_{mode}_s17.zip") as z:
        original = json.loads(z.read("evaluation/COMPLETE.json"))
        official = z.read("evaluation/labels.jsonl")
    assert original["labels_sha256"] == evidence["labels_sha256"] == sha256(official).hexdigest()
    assert all(evidence[k] == original[k] for k in ("raw_sha256", "input_sha256"))
    labels = {(r["id"], r["draw"]): r for r in map(json.loads, official.splitlines())}
    seen, totals = set(), Counter()
    for row in map(json.loads, blob.splitlines()):
        assert set(row) == FIELDS and row["gold"] in LETTERS
        key = row["id"], row["draw"]
        assert key not in seen
        seen.add(key)
        old = labels[key]
        assert row["gold"] == old["gold"] and row["strict_prediction"] == old["prediction"]
        category, letter = row["recognition_category"], row["recognized_letter"]
        if old["unfinished"]:
            assert category == "length_limit"
        elif old["missing_box"]:
            assert category in RECOGNIZED | {"unresolved", "conflicting"}
        else:
            assert category == ("valid_box" if old["prediction"] is not None else "invalid_box")
        assert (letter in LETTERS) if category in RECOGNIZED else (letter is None)
        totals[key[0]] += old["correct"] or (category in RECOGNIZED and letter == row["gold"])
    assert seen == labels.keys() and len(seen) == evidence["rows"] == (1572 if mode == "test" else 2400)
    return totals


def verify(family):
    receipt = json.loads((HERE / family / "SCREEN.json").read_bytes())
    assert receipt["rule"] == "P012 A11 B3 Addendum 3 corrected screen"
    assert receipt["classifier_sha256"] == sha256((ORIGINAL / "count_unboxed.py").read_bytes()).hexdigest()
    test, pilot = (verify_split(family, mode, receipt["evidence"][mode]) for mode in ("test", "pilot"))
    with ZipFile(TEACHER) as z:
        teacher = z.read("score/labels.jsonl")
    assert sha256(teacher).hexdigest() == receipt["teacher_pilot_labels_sha256"]
    teacher_hits = Counter()
    for row in map(json.loads, teacher.splitlines()):
        teacher_hits[row["id"]] += row["correct"]
    assert set(teacher_hits) == set(pilot) and len(pilot) == 300
    qualified = [key for key, hits in teacher_hits.items() if hits >= 4]
    difficult = sum(pilot[key] < 4 for key in qualified)
    accuracy = sum(test.values()) / len(test)
    margin = 79.77 - 100 * accuracy
    fraction = difficult / len(qualified)
    checks = {"a_prime": 0.3 <= accuracy <= 0.7, "b_prime": margin >= 15, "c_prime": fraction >= 0.3}
    assert len(qualified) == receipt["teacher_majority"] == 235
    assert difficult == receipt["student_below_majority"] and sum(test.values()) == receipt["test_correct"]
    assert (accuracy, margin, fraction) == (receipt["accuracy"], receipt["teacher_gap_pp"], receipt["fraction"])
    assert checks == receipt["criteria_passed"] and all(checks.values()) == receipt["passed"]
    return {"family": family, "test_correct": sum(test.values()), "test_questions": len(test),
            "difficult": difficult, "teacher_majority": len(qualified), "passed": all(checks.values())}


if __name__ == "__main__":
    print(json.dumps([verify(family) for family in ("qwen", "llama3")], indent=2))
