"""One manual C1 review of two combinatorics equations on a fixed validation row.

The original policy for generic headings continues to reject equals signs.
This separate one-shot process binds a single scored row, one byte-identical
stream and the two independently inspected mathematical expressions.
"""

import json
import sys
from contextlib import contextmanager
from pathlib import Path

from operations.p012 import a11_addendum9_evidence as ev

NAME = "a11_c1_det_qwen_instruct_math_20261204_r_lr3em06_s17_v1_step256"
STREAM = "9c88f32b4980d9cf6e321ee875fa52d543883f33fde4cd13b98e7662d2ad2cc1"
ROW = "71c498b1507821e8a9ca39e9ff814c805cfda8392596e54ea0a4e9f96a4b3593"
TEXT = "3cbd5f60c8872d8afcd555f122791681c3b7b7cd7e5a0f1f1c11d59355b0743a"
SCORE = "c7cd16ccac7a07dd5466059159827a7aee5712befcac073adda8c60372eaab4f"
UID = "math/df9d11570aed022fd2baba1755edd9fd1710a5c09506763079760f76be341893"
SCANNER_SOURCE = "6f95a3e058dd59210a5f921db40c0e78328fe1ab09d1d5a0f1a2f7d35aa54156"
FIELD = "validation/generation/raw.jsonl"
INDEX = 130
ORIGINAL = ev.SENSITIVE
BYTE_OFFSETS = (479535, 479888)
CHAR_OFFSETS = (430, 775)
TERM = "password" + " ="
LINES = (
    "- Total possibilities for a " + TERM + r" $10 \times 26 \times 10 = 2600$.",
    "- Total possibilities for a favorable "
    + TERM
    + r" $5 \times 26 \times 9 = 1170$.",
)


def confirmed(stream, scanner):
    if scanner is not ORIGINAL or ev.sha(stream) != STREAM:
        return False
    lines = stream.splitlines(keepends=True)
    if len(lines) != 500 or not stream.endswith(b"\n"):
        return False
    raw = lines[INDEX]
    if ev.sha(raw[:-1]) != ROW:
        return False
    record = json.loads(raw)
    text = record.get("text")
    if (
        record.get("id") != UID
        or type(record.get("draw")) is not int
        or record["draw"] != 0
        or ev.encode(record) != raw
        or not isinstance(text, str)
        or ev.sha(text.encode()) != TEXT
    ):
        return False
    hits = list(scanner.finditer(stream))
    if len(hits) != 2 or text.count(TERM) != 2:
        return False
    prefix = (
        ev.encode({k: v for k, v in record.items() if k < "text"})[:-2] + b',"text":"'
    )
    if not raw.startswith(prefix + ev.encode(text)[1:-2] + b'"'):
        return False
    first = sum(map(len, lines[:INDEX])) + len(prefix)
    for hit, expected, offset, phrase in zip(
        hits, BYTE_OFFSETS, CHAR_OFFSETS, LINES, strict=True
    ):
        start = offset - phrase.index(TERM)
        if (
            start < 0
            or not text.startswith(phrase, start)
            or text.splitlines().count(phrase) != 1
            or hit.group() != TERM.encode()
            or hit.start() != expected
            or first + len(ev.encode(text[:offset])[1:-2]) != expected
        ):
            return False
    return True


class ReviewedStream:
    """Accept only the two inspected expressions. Other hits retain the original decision."""

    def __init__(self, scanner):
        self.scanner = scanner
        self.confirmations = 0

    def search(self, data):
        finding = self.scanner.search(data)
        if finding is not None and confirmed(data, self.scanner):
            self.confirmations += 1
            return None
        return finding


@contextmanager
def review(name):
    ev.require(
        name == NAME and ev.sha(Path(ev.__file__).read_bytes()) == SCANNER_SOURCE,
        "Wrong run or evidence implementation",
    )
    original = ev.SENSITIVE
    ev.require(original is ORIGINAL, "Already reviewing a publication")
    reviewer = ReviewedStream(original)
    ev.SENSITIVE = reviewer
    try:
        yield reviewer
    finally:
        ev.SENSITIVE = original


def inspect(root):
    with review(NAME) as reviewer:
        files, signal = ev.members(root, NAME, NAME)
    ev.require(
        reviewer.confirmations == 1
        and ev.sha(files[FIELD]) == STREAM
        and signal["members_sha256"][FIELD] == STREAM
        and signal["row_sha256"] == SCORE,
        "Wrong validation stream",
    )
    return {
        "name": NAME,
        "index": INDEX,
        "stream_sha256": STREAM,
        "row_sha256": ROW,
        "text_sha256": TEXT,
        "scored_row_sha256": signal["row_sha256"],
        "source_sha256": SCANNER_SOURCE,
        "byte_offsets": list(BYTE_OFFSETS),
        "character_offsets": list(CHAR_OFFSETS),
        "equation_sha256": [ev.sha(s.encode()) for s in LINES],
        "other_findings": 0,
    }


def main(args):
    root = ev.train.ROOT
    if args == ["inspect"]:
        return inspect(root)
    if args == ["package"]:
        proof = inspect(root)
        with review(NAME) as reviewer:
            signal = ev.package(root, root / "evaluations" / NAME, NAME)
        ev.require(
            reviewer.confirmations == 1
            and signal["row_sha256"] == proof["scored_row_sha256"],
            "Packaged evidence changed",
        )
        return dict(proof, archive_sha256=signal["zip_sha256"])
    if len(args) == 5 and args[:2] == ["retire", NAME]:
        ev.require(args[4] == SCORE, "Unreviewed score")
        with review(NAME):
            return ev.retire(root, *args[1:])
    raise ValueError("Expected inspect, package or an exact publication receipt")


if __name__ == "__main__":
    import os

    os.umask(0o077)
    print(json.dumps(main(sys.argv[1:])))
