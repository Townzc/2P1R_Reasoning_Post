"""Local tests of the C1 policy handoff. No calls to a real device or network."""
from contextlib import contextmanager
import fcntl
import os

import pytest

from operations.p012 import a11_addendum9_heading_controller as c
from tests.test_p012_a11_addendum9_heading_policy import RUN, ev


@pytest.fixture
def state(monkeypatch, tmp_path):
    for directory in ["logs", "note1", "completed", "archive", "evaluations/"+RUN+"/validation/generation"]:
        (tmp_path/directory).mkdir(parents=True)
    pid = os.getpid()
    (tmp_path/"queue.pid").write_text(str(pid))
    g = tmp_path/"evaluations"/RUN/"validation/generation"
    (g/"GENERATION_COMPLETE.json").touch()
    (g/"raw.jsonl").write_bytes(b"ordinary math\n")
    history = [dict(event="rule_e_active"), dict(event="generating", endpoint=RUN)]
    monkeypatch.setattr(c, "root", tmp_path)
    monkeypatch.setattr(c.h, "events", lambda: history)
    return tmp_path, pid, history


def test_own_marker_cleared_on_failure(state):
    r, pid, _ = state
    with pytest.raises(RuntimeError):
        with c.marker(pid):
            assert (r/"HOLD").is_file()
            raise RuntimeError
    assert not (r/"HOLD").exists()


@pytest.mark.parametrize("what", ["preexisting", "own_changed", "owner_changed", "review", "touch"])
def test_unrelated_holds_preserved(state, what):
    r, pid, _ = state
    path = r/"HOLD"
    if what == "preexisting":
        path.write_text("other")
    with pytest.raises((FileExistsError, ValueError)):
        with c.marker(pid):
            if what == "own_changed":
                path.write_text("other")
            if what == "touch":
                stamp = path.stat().st_mtime_ns + 2_000_000_000
                os.utime(path, ns=(stamp, stamp))
            if what == "owner_changed":
                (r/"queue.pid").write_text(str(pid+1))
            if what == "review":
                (r/"REVIEW_HOLD").touch()
    assert path.exists()


def test_phase_and_owner_checks(state):
    r, pid, events = state
    c.active(pid, RUN)
    with pytest.raises(ValueError):
        c.active(pid+1, RUN)
    with pytest.raises(ValueError):
        c.active(pid, RUN+"_retry")
    (r/"evaluations"/RUN/c.policy.MEMBER).write_bytes(b"password: heading")
    with pytest.raises(ValueError):
        c.active(pid, RUN)
    (r/"evaluations"/RUN/c.policy.MEMBER).unlink()
    events[-1]["event"] = "scoring"
    with pytest.raises(ValueError):
        c.active(pid, RUN)


def test_no_worker_no_marker(state, monkeypatch):
    r, pid, _ = state
    monkeypatch.setattr(c, "checks", lambda: None)
    with pytest.raises(RuntimeError, match="No active"):
        c.takeover(pid, RUN)
    assert not (r/"HOLD").exists()


def test_lock_handoff_standby_and_main(state, monkeypatch):
    r, pid, history = state
    trace = []
    lock = (r/"gpu0.lock").open("a+")
    flock = fcntl.flock
    flock(lock, fcntl.LOCK_EX)
    def transition(file, mode):
        if mode == fcntl.LOCK_EX:
            assert (r/"HOLD").is_file()
            history.extend([dict(event="evidence_ready", endpoint=RUN),
                            dict(event="stopped", detail="C1 admission closed")])
            trace.append("ready")
            lock.close()
        return flock(file, mode)
    def child(argv, **kwargs):
        assert argv[1:] == ["-uB", "-m", c.MODULE, "standby", str(pid)]
        assert kwargs["start_new_session"] and not (r/"HOLD").exists()
        trace.append("standby")
        return type("Standby", (), {"pid": 222})
    def validate(endpoint):
        assert endpoint == RUN and history[-2]["event"] == "evidence_ready"
        assert history[-1]["detail"] == "C1 admission closed"
    @contextmanager
    def scheduler():
        trace.append("rule_e")
        yield
    old = ev.package
    def next_item():
        assert ev.package is not old
        assert (r/"note1/standby.pid").read_text().strip() == "222"
        trace.append("main")
    monkeypatch.setattr(c, "checks", lambda: trace.append("preflight"))
    monkeypatch.setattr(c.s, "check", lambda root: trace.append("check"))
    monkeypatch.setattr(c.h.e, "scheduler", scheduler)
    monkeypatch.setattr(c.q, "announce", lambda event, **kw: trace.append(event))
    monkeypatch.setattr(c.fcntl, "flock", transition)
    monkeypatch.setattr(c, "finished_boundary", validate)
    monkeypatch.setattr(c.subprocess, "Popen", child)
    monkeypatch.setattr(c.handoff, "run", next_item)
    c.takeover(pid, RUN)
    assert trace == ["preflight", "ready", "check", "standby", "math_heading_check_active", "rule_e", "main"]
    assert ev.package is old and not (r/"HOLD").exists()


def test_exact_exit_record_and_unoccupied_device(state, monkeypatch):
    r, _, history = state
    history.append(dict(event="stopped", detail="C1 admission closed"))
    with pytest.raises(ValueError, match="Unexpected exit"):
        c.finished_boundary(RUN)
    history[-2]["event"] = "evidence_ready"
    history[-1]["detail"] = "unexpected failure"
    with pytest.raises(ValueError, match="Unexpected exit"):
        c.finished_boundary(RUN)
    history[-1]["detail"] = "C1 admission closed"
    p = r/"completed"/(RUN+".json")
    (r/"evaluations"/RUN/"row.json").write_bytes(b"row")
    (r/"archive"/(RUN+".zip")).write_bytes(b"data")
    sig = dict(name=RUN, code_commit=c.s.B2, row_sha256=ev.sha(b"row"))
    p.write_bytes(ev.encode(sig))
    monkeypatch.setattr(ev, "check_zip", lambda data, record: ev.require(data == b"data" and record == sig, "bad"))
    monkeypatch.setattr(c.subprocess, "check_output", lambda argv: b"")
    c.finished_boundary(RUN)
    monkeypatch.setattr(c.subprocess, "check_output", lambda argv: b"123")
    with pytest.raises(ValueError, match="GPU busy"):
        c.finished_boundary(RUN)
    p.write_bytes(ev.encode(dict(sig, row_sha256="0"*64)))
    with pytest.raises(ValueError, match="evidence state"):
        c.finished_boundary(RUN)
