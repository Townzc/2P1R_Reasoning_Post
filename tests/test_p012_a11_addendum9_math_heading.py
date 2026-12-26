"""False-positive adjudication preserves the original privacy and retirement checks."""
from unittest.mock import patch
import pytest

from operations.p012 import a11_addendum9_math_heading as review

ev = review.ev


def sample():
    row = ev.encode(dict(id=review.UID, draw=0, text=review.HEADING)).rstrip(b"\n")
    stream = b"{}\n"*review.INDEX + row + b"\n" + b"{}\n"*(499-review.INDEX)
    return stream


def fixture(data):
    return patch.multiple(review, STREAM=ev.sha(data), ROW=ev.sha(data.splitlines()[review.INDEX]),
                          TEXT=ev.sha(review.HEADING.encode()))


def test_accept_exact_stream_and_restore():
    raw = sample()
    scanner = ev.SENSITIVE
    assert scanner.search(raw)
    with fixture(raw), review.review(review.NAME) as checked:
        assert not ev.SENSITIVE.search(raw) and checked.confirmations == 1
        for changed in (raw + b"\n", raw[:-1], raw.replace(b"digit", b"letter"),
                        raw.replace(b"{}", b"[]", 1), raw.replace(b"first", b"fourth")):
            assert ev.SENSITIVE.search(changed)
    assert scanner is ev.SENSITIVE and scanner.search(raw)


@pytest.mark.parametrize("extra", [b"password=", b"authorization:", b"api_key=", b"access_token:"])
def test_extra_finding_even_with_matching_fixture_hash(extra):
    raw = sample().replace(b"{}", extra, 1)
    with fixture(raw), review.review(review.NAME):
        assert ev.SENSITIVE.search(raw)
        assert ev.SENSITIVE.search(extra)


def test_failure_closed_for_changed_question_or_unreviewed_run():
    raw = sample()
    with review.review(review.NAME):
        assert ev.SENSITIVE.search(raw)
    for other in (raw.replace(review.UID.encode(), b"another"), raw.replace(b'"draw":0', b'"draw":1'),
                  raw.replace(b"possible first", b"other") + b"{}\n"):
        with fixture(other), review.review(review.NAME):
            assert ev.SENSITIVE.search(other)
    with pytest.raises(ValueError):
        with review.review(review.NAME+"_retry"):
            pass


def test_restore_after_exception_and_preserve_retirement_guard():
    scanner = ev.SENSITIVE
    with patch.object(ev, "retire", side_effect=ValueError("missing receipt")) as retire:
        with pytest.raises(ValueError, match="missing receipt"):
            review.main(["retire", review.NAME, "commit", "zip", "row"])
        retire.assert_called_once_with(ev.train.ROOT, review.NAME, "commit", "zip", "row")
    assert ev.SENSITIVE is scanner
    for args in (["retire", "other", "commit", "zip", "row"], ["skip"], ["package", "other"]):
        with pytest.raises(ValueError):
            review.main(args)
