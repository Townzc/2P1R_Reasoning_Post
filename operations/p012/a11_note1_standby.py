"""Stand by for a failed Note 1 child. Never retry it or issue a retirement receipt.

The live controller owns the GPU lock. This process waits for it to exit and
only adopts a confirmed measurement subprocess failure. The original queue
still checks disk, holds, code identities, completed work and smoke traces.
"""
from __future__ import annotations

import ast
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import traceback

from operations.p012 import a11_addendum9_queue as q, a11_note1_conditions as conditions

ev, tr = q.ev, q.tr
B2 = conditions.replay.B2
B3 = "c3e5de696306aa9ddc0a64a247a16afb23a7a6c8"
MODES = {"note1_m1": ("teacher_forcing",), "note1_m2": ("m2_val", "m2_test"), "note1_m3": ("m3",)}


def evidence(root, events):
    """Match a failed child to its own job, timing, log, phase and C1 source."""
    try:
        return child_evidence(root, events)
    except (SyntaxError, ValueError, KeyError, TypeError, FileNotFoundError):
        return None


def child_evidence(root, events):
    if len(events) < 2 or events[-1]["event"] != "stopped" or events[-2]["event"] not in MODES:
        return None
    stage, detail = events[-2]["event"], events[-1].get("detail", "")
    match = re.search(r"subprocess\.CalledProcessError: Command '?(\[.*\])'? "
                      r"(?:returned non-zero exit status -?[1-9]\d*|died with <Signals\.[^>]+>)\.$", detail)
    if not match:
        return None
    cmd = ast.literal_eval(match[1])
    if not isinstance(cmd, list) or not all(isinstance(i, str) for i in cmd) or "-m" not in cmd:
        return None
    args = cmd[len(cmd) - cmd[::-1].index("-m"):]
    name = ev.safe_name(events[-2]["endpoint"])
    note = root/"note1"
    if any((note/k/(name+".json")).exists() for k in ("ready","acks")):
        return None
    source = ev.directory(root, "completed")/(name+".json")
    ev.require(source.is_file() and not source.is_symlink(), "Missing or aliased main evidence")
    sig = tr.read(source)
    ev.require(sig["name"] == name and sig["code_commit"] == B2, "Unbound C1 job")
    job = note/"jobs"/name
    if stage == "note1_m1":
        if args[:2] != [q.note.M1,"forward"] or args.count("--out") != 1 or (
                args + [None])[args.index("--out")+1] != str(job/"m1"):
            return None
        mode, phase = "teacher_forcing", "teacher_forcing"
    else:
        if len(args) != 3 or args[0] != q.note.EVAL or args[1] not in ("generate","score"):
            return None
        mode, phase = Path(args[2]).name, "generation"
        if mode not in MODES[stage] or args[2] != str(job/mode):
            return None
    folder = ev.directory(root, "note1", "jobs", name, mode)
    timer = folder/"TIMING.json"
    scoring = args[1] == "score"
    log = folder/("score.log" if scoring else phase+".log")
    ev.require(all(p.is_file() and not p.is_symlink() for p in (timer, log)), "Missing failed child logs")
    stamp = tr.read(timer)
    ev.require(stamp["code_commit"] == B3 and stamp["phase"] == phase and stamp["device_index"] == 0
               and stamp["success"] is scoring and not (folder/"row.json").exists(),
               "Child timing or output conflicts with failure")
    return dict(endpoint=name, event=stage, mode=mode, action=args[1], code_commit=B3,
                log_sha256=ev.sha256_file(log), timing_sha256=ev.sha256_file(timer),
                error_sha256=ev.sha(detail.encode()), retained=True, measurement_complete=False)


class DeferReplays(Exception):
    """A retained replay must be dealt with before acquiring another replay."""


def record(root, proof):
    ev.require(proof is not None, "Not a Note 1 child failure")
    folder = ev.directory(root, "note1", "deferred", create=True)
    ev.publish(folder/(proof["endpoint"]+".json"), ev.encode(proof))
    q.announce("note1_deferred", endpoint=proof["endpoint"], mode=proof["mode"])


def resume(root, first):
    """Skip only the exact failed measurement. An unresolved replay parks the replay group."""
    record(root, first)
    blocked = {first["endpoint"]}
    measure, recover = q.note.measure, q.note.recover

    def guarded(name, announce, replay_path=None, replay=None):
        if name in blocked:
            return
        try:
            return measure(name, announce, replay_path, replay)
        except subprocess.CalledProcessError:
            last = json.loads((root/"events.jsonl").read_bytes().splitlines()[-1])
            if last.get("endpoint") != name or last["event"] not in MODES:
                raise
            proof = evidence(root, [last, dict(event="stopped", detail=traceback.format_exc())])
            if not proof:
                raise
            check(root)
            record(root, proof)
            blocked.add(name)
            if replay is not None:
                raise DeferReplays

    def guarded_recover(announce, hold):
        if blocked.isdisjoint(q.note.notes.pre_note()):
            try:
                return recover(announce, hold)
            except DeferReplays:
                pass
        announce("note1_replays_deferred")

    q.note.measure, q.note.recover = guarded, guarded_recover
    try:
        conditions.run_queue()
    finally:
        q.note.measure, q.note.recover = measure, recover


def check(root):
    ev.require(q.execution_commit()==B2 and q.note.revision()==B3 and not (root/"REVIEW_HOLD").exists(),
               "Source or review status changed")
    q.gate.admit(0)


def standby(previous):
    root = q.ROOT
    pid = root/"queue.pid"
    with (root/"gpu0.lock").open("a+") as lock:
        ev.require(int(pid.read_text())==previous and previous>1, "Wrong scheduler")
        os.kill(previous, 0)  # Existence check only. Delivers no signal.
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise RuntimeError("No active scheduler")
        print("Waiting for the existing GPU lock. No changes to the active queue.", flush=True)
        fcntl.flock(lock, fcntl.LOCK_EX)
        if int(pid.read_text()) != previous:
            return
        events = [json.loads(line) for line in (root/"events.jsonl").read_bytes().splitlines()[-2:]]
        proof = evidence(root, events)
        if proof is None:
            return
        check(root)
        q.gate.check()
        q.note.check()
        ev.require(not (root/"note1/deferred").exists(), "Earlier measurement requires inspection")
        check(root)
        own = root/"note1"/("owner."+str(os.getpid()))
        ev.publish(own, (str(os.getpid())+"\n").encode())
        own.replace(pid)
        try:
            resume(root, proof)
        except BaseException:
            q.announce("stopped", detail=traceback.format_exc()[-1700:])
            raise


if __name__ == "__main__":
    os.umask(0o077)
    standby(int(sys.argv[1]))
