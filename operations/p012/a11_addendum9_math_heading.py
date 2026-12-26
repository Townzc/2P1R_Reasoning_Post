"""Review one false alarm in the C1 MATH validation archive.

The word naming the combinatorics problem is followed by a colon and a list
of possible digits. The single inspected match is fixed by the hashes of the
entire public stream, its row, and the full model output. The original scanner
still examines every byte. The archive is identical to the source projection.
Use the context only in the one-shot packager, publisher or receipt process.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import sys

from operations.p012 import a11_addendum9_evidence as ev

NAME = "a11_c1_det_llama_instruct_math_20261203_l_lr1em06_s17_v1"
STREAM = "d4451637ce3bff24ee98caa04b80d0e0c62d067242dcdaead787df50673cfe0c"
ROW = "34b4293834cfffe80ad23dafb481b9d59323a395f8e7c9f27161fb9c2840e976"
TEXT = "13f7d9d053d22b8817ebd3fbee0273eafc89841274e2184b88271f102de69256"
UID = "math/df9d11570aed022fd2baba1755edd9fd1710a5c09506763079760f76be341893"
SCANNER_SOURCE = "6f95a3e058dd59210a5f921db40c0e78328fe1ab09d1d5a0f1a2f7d35aa54156"
FIELD = "validation/generation/raw.jsonl"
INDEX = 130
HEADING = "choices for each part of the password:\n- The first digit can be any non-negative single-digit number"


def confirmed(stream, scanner):
    if ev.sha(stream) != STREAM:
        return False
    lines = stream.splitlines()
    if len(lines) != 500 or ev.sha(lines[INDEX]) != ROW:
        return False
    row = json.loads(lines[INDEX])
    text = row["text"]
    if (row["id"] != UID or row["draw"] != 0 or ev.encode(row) != lines[INDEX] + b"\n"
            or ev.sha(text.encode()) != TEXT or text.count(HEADING) != 1):
        return False
    matches = list(scanner.finditer(stream))
    if len(matches) != 1 or matches[0].group() != b"password:":
        return False
    prefix = b"\n".join(lines[:INDEX]) + b"\n"
    return matches[0].start() == len(prefix) + lines[INDEX].index(b"password:")


class ReviewedStream:
    """Accept only one exactly identified match. Other hits retain the original decision."""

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
    ev.require(name == NAME and ev.sha(Path(ev.__file__).read_bytes()) == SCANNER_SOURCE,
               "Wrong run or evidence implementation")
    original = ev.SENSITIVE
    ev.require(not isinstance(original, ReviewedStream), "Already reviewing a publication")
    reviewer = ReviewedStream(original)
    ev.SENSITIVE = reviewer
    try:
        yield reviewer
    finally:
        ev.SENSITIVE = original


def inspect(root):
    with review(NAME) as reviewer:
        files, signal = ev.members(root, NAME, NAME)
    ev.require(reviewer.confirmations == 1 and ev.sha(files[FIELD]) == STREAM
               and signal["members_sha256"][FIELD] == STREAM, "Wrong validation stream")
    return dict(name=NAME, index=INDEX, stream_sha256=STREAM, row_sha256=ROW,
                text_sha256=TEXT, scored_row_sha256=signal["row_sha256"],
                source_sha256=SCANNER_SOURCE, other_findings=0)


def main(args):
    root = ev.train.ROOT
    if args == ["inspect"]:
        return inspect(root)
    if args == ["package"]:
        proof = inspect(root)
        with review(NAME) as reviewer:
            signal = ev.package(root, root/"evaluations"/NAME, NAME)
        ev.require(reviewer.confirmations == 1 and signal["row_sha256"] == proof["scored_row_sha256"],
                   "Packaged evidence changed")
        return dict(proof, archive_sha256=signal["zip_sha256"])
    if len(args) == 5 and args[:2] == ["retire", NAME]:
        with review(NAME):
            return ev.retire(root, *args[1:])
    raise ValueError("Expected inspect, package or an exact publication receipt")


if __name__ == "__main__":
    import os
    os.umask(0o077)
    print(json.dumps(main(sys.argv[1:])))
