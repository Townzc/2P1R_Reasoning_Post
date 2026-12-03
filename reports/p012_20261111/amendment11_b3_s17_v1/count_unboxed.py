"""Count identifiable unboxed choices on the private B3 test outputs; emit aggregates."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata


CUE = re.compile(
    r"(?i:\b(?:the\s+)?(?:(?:most\s+likely|correct|best|final)\s+)?(?:answer|option|choice)"
    r"\s*(?:is\b|would\s+be\b|must\s+be\b|should\s+be\b|:|=)\s*"
    r"|(?:\bi\s+(?:would\s+)?(?:choose|select|pick)|\bmy\s+(?:answer|choice)\s+is)\s+)"
)
LETTER = re.compile(
    r"(?i:(?:option|choice|answer)\s+)?[\(\[]?([A-D])[\)\]]?"
    r"(?=$|[.,:!)\]–—-]|\s+(?i:because|since|as\s+it)\b)"
)
BARE = re.compile(r"^[\(\[]?([A-D])[\)\]]?[.!]?$")
OPTION = re.compile(r"(?ms)^\s*([A-D])[.)]\s+(.+?)(?=^\s*[A-D][.)]\s+|\Z)")


def normalized(text):
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[*_\x60]", "", text).strip()


def words(text):
    return tuple(re.findall(r"\w+", text.casefold()))


def options(prompt):
    tail = re.split(r"(?im)^\s*Options:\s*$", prompt)[-1]
    parsed = {key: words(value) for key, value in OPTION.findall(tail)}
    assert tuple(parsed) == tuple("ABCD") and all(parsed.values())
    return parsed


def classify(text, choices):
    lines = [line.strip() for line in normalized(text).splitlines() if line.strip()]
    if not lines:
        return "unresolved", None
    candidates = defaultdict(set)
    last = lines[-1]
    bare = BARE.fullmatch(last)
    if bare:
        candidates["explicit_letter"].add(bare[1])
    # Use the final three nonempty lines, capped at the final 500 characters.
    tail = "\n".join(lines[-3:])[-500:]
    for cue in CUE.finditer(tail):
        rest = tail[cue.end():].lstrip().lstrip("'\"").strip()
        match = LETTER.match(rest)
        if match and not re.match(r"^[\s,;/]*(?:or\b|and\b|/|[A-D]\b)", rest[match.end():], re.I):
            candidates["explicit_letter"].add(match[1])
        option_words = words(rest)
        for key, choice in choices.items():
            if option_words == choice:
                candidates["exact_option_text"].add(key)
    # A complete, unlabelled option on its own last line is also identifiable.
    # Exclude a copied list of options or a preceding standalone option.
    prev = lines[-2] if len(lines) > 1 else ""
    if not re.match(r"^[A-D][.)]\s+", prev) and words(prev) not in choices.values():
        for key, choice in choices.items():
            if words(last) == choice and len(choice) >= 2:
                candidates["exact_option_text"].add(key)
    found = set().union(*candidates.values())
    if len(found) != 1:
        return ("conflicting" if found else "unresolved"), None
    kind = "explicit_letter" if candidates["explicit_letter"] else "exact_option_text"
    return kind, found.pop()


def rows(raw):
    return [json.loads(line) for line in raw.splitlines()]


def analyze(root):
    input_blob = (root / "private/evaluation1572.jsonl").read_bytes()
    input_digest = sha256(input_blob).hexdigest()
    inputs = {row["id"]: options(row["messages"][-1]["content"]) for row in rows(input_blob)}
    assert len(inputs) == 1572
    result = {}
    for family, expected in (("qwen", 741), ("llama3", 1235)):
        directory = root / "runs" / f"a11_b3_{family}_base_test_s17"
        manifest = json.loads((directory / "COMPLETE.json").read_bytes())
        blobs = {name: (directory / (name + ".jsonl")).read_bytes() for name in ("raw", "labels")}
        assert input_digest == manifest["input_sha256"]
        for name, blob in blobs.items():
            assert sha256(blob).hexdigest() == manifest[name + "_sha256"]
        counts, matches, unfinished = Counter(), Counter(), Counter()
        seen = set()
        for raw, label in zip(rows(blobs["raw"]), rows(blobs["labels"]), strict=True):
            key = label["id"]
            assert key == raw["id"] and key not in seen and raw["draw"] == label["draw"] == 0
            seen.add(key)
            if label["missing_box"]:
                category, letter = classify(raw["text"], inputs[key])
                counts[category] += 1
                matches[category] += int(letter == label["gold"])
                unfinished[category] += int(label["unfinished"])
        assert seen == inputs.keys() and sum(counts.values()) == expected
        categories = ("explicit_letter", "exact_option_text", "conflicting", "unresolved")
        result[family] = {
            "test_responses": len(seen), "missing_box": expected,
            "categories": {k: counts[k] for k in categories},
            "agrees_with_gold_among_identified": {k: matches[k] for k in categories[:2]},
            "unfinished_by_category": {k: unfinished[k] for k in categories},
            "private_raw_sha256": manifest["raw_sha256"], "official_labels_sha256": manifest["labels_sha256"],
        }
    return {"scope": "Descriptive post-screen format diagnostic on unboxed greedy test outputs, seed 17",
            "private_test_input_sha256": input_digest, "students": result}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("execution_root", type=Path)
    print(json.dumps(analyze(cli.parse_args().execution_root), indent=2))
