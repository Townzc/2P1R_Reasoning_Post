"""Only the reviewed arithmetic pair may pass the manual C1 check."""

from contextlib import contextmanager
from unittest.mock import patch

import pytest

from operations.p012 import a11_addendum9_heading_policy as general
from operations.p012 import a11_addendum9_math_counts_256 as case

ev = case.ev
scanner = ev.SENSITIVE


def sample(text=None, draw=0, uid=case.UID, before=b"{}\n", extra=None):
    text = "\n".join(case.LINES) if text is None else text
    row = ev.encode(dict(id=uid, draw=draw, text=text, **(extra or {})))
    return before + b"{}\n" * 129 + row + b"{}\n" * 369


@contextmanager
def bind(data):
    import json

    raw = data.splitlines()[130]
    text = json.loads(raw)["text"]
    with patch.multiple(
        case,
        STREAM=ev.sha(data),
        ROW=ev.sha(raw),
        TEXT=ev.sha(text.encode()),
        BYTE_OFFSETS=tuple(m.start() for m in scanner.finditer(data)),
        CHAR_OFFSETS=tuple(
            text.index(x) + x.index(case.TERM) for x in case.LINES if x in text
        ),
    ):
        yield


def test_exact_and_reset():
    data = sample()
    with bind(data):
        assert scanner.search(data)
        assert case.confirmed(data, scanner)
        with case.review(case.NAME) as c:
            assert ev.SENSITIVE.search(data) is None and c.confirmations == 1
            assert ev.SENSITIVE.search(data + b"\n")
            assert ev.SENSITIVE.search(data.replace(b"2600", b"2601"))
            assert ev.SENSITIVE.search(data.replace(b"1170", b"1171"))
            assert ev.SENSITIVE.search(data[:-1])
            with pytest.raises(ValueError), case.review(case.NAME):
                pass
        assert ev.SENSITIVE is scanner
        with pytest.raises(ValueError):
            general.inspect(case.NAME, {case.FIELD: data})


@pytest.mark.parametrize(
    "field", ["STREAM", "ROW", "TEXT", "BYTE_OFFSETS", "CHAR_OFFSETS", "UID"]
)
def test_changed_digest_or_position(field):
    data = sample()
    with (
        bind(data),
        patch.object(case, field, (0, 0) if field.endswith("OFFSETS") else "0" * 64),
    ):
        assert not case.confirmed(data, scanner)


@pytest.mark.parametrize(
    "data",
    [
        sample(draw=1),
        sample(draw=False),
        sample(uid="other"),
        sample(extra={"extra": case.TERM}),
        sample(text=case.LINES[0]),
        sample(text="\n".join(case.LINES + case.LINES)),
        sample(text="\n".join(case.LINES) + "\n" + case.TERM),
        sample(before=ev.encode({"k": case.TERM})),
        sample() + b"{}\n",
        sample()[:-1],
        sample().replace(b"2600", b"2601"),
        sample().replace(b"1170", b"1171"),
        sample().replace(b'"draw":0', b'"draw": 0'),
        sample().replace(b"password", b"Password"),
        sample().replace(b"password", b"other"),
    ],
)
def test_foreign_findings_rejected_even_with_rebound_stream(data):
    with bind(data):
        if all(x.encode() in data for x in case.LINES):
            assert not case.confirmed(data, scanner)
        else:
            with patch.object(case, "CHAR_OFFSETS", (28, 100)):
                assert not case.confirmed(data, scanner)


def test_guarded_scope():
    assert not case.confirmed(sample(), object())
    for arg in (case.NAME + "_retry", case.NAME[:-3] + "512"):
        with pytest.raises(ValueError), case.review(arg):
            pass
    for arg in (
        ["other"],
        ["retire", case.NAME, "c", "z", "x"],
        ["package", "another"],
    ):
        with pytest.raises(ValueError):
            case.main(arg)
    with patch.object(ev, "retire", side_effect=ValueError("missing ACK")) as fn:
        with pytest.raises(ValueError, match="missing ACK"):
            case.main(["retire", case.NAME, "c", "z", case.SCORE])
        fn.assert_called_once_with(ev.train.ROOT, case.NAME, "c", "z", case.SCORE)
    assert ev.SENSITIVE is scanner
