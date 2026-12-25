"""Adopt a running B3 queue for E at the next completed C1 GPU job boundary."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

from operations.p012 import a11_addendum10_e as e, a11_note1_standby as s

q = e.q
root = q.ROOT
module = "operations.p012.a11_addendum10_handover"


def events():
    return [json.loads(x) for x in (root/"events.jsonl").read_bytes().splitlines() if x]


def check():
    s.check(root)
    q.gate.check()
    q.note.check()
    e.require(not any((root/"decisions").glob("math_*.json")), "Too late for E")
    e.require(not any((root/"completed").glob("*_math*.json")), "Check the E activation window")


def takeover(previous, endpoint):
    check()
    pid=root/"queue.pid"
    e.require(int(pid.read_text())==previous and endpoint.startswith("a11_c1_det_qwen_instruct_gsm8k_"),
              "Unexpected C1 owner or phase")
    with (root/"gpu0.lock").open("a+") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise RuntimeError("Expected an active C1 scheduler")
        latest=events()[-1]
        e.require(latest["event"]=="generating" and latest["endpoint"]==endpoint,"Wrong handover boundary")
        path=root/"HOLD"
        tag="handover to E at a measurement boundary "+str(os.getpid())+"\n"
        with path.open("x") as out:
            out.write(tag)
        timestamp=path.stat().st_mtime_ns
        print("E ready. Existing generation and scoring will finish first.",flush=True)
        fcntl.flock(lock,fcntl.LOCK_EX)
        history=events()
        e.require(history[-1]["event"]=="stopped" and "C1 admission closed" in history[-1]["detail"]
                  and history[-2]["event"]=="evidence_ready" and history[-2]["endpoint"]==endpoint
                  and (root/"completed"/(endpoint+".json")).is_file(), "Unexpected prior worker exit")
        e.require(path.read_text()==tag and path.stat().st_mtime_ns==timestamp and int(pid.read_text())==previous
                  and not (root/"REVIEW_HOLD").exists(), "New hold or new owner")
        path.unlink()
        check()
        new=root/("queue.pid."+str(os.getpid()))
        q.ev.publish(new,(str(os.getpid())+"\n").encode())
        new.replace(pid)
        q.announce("rule_e_active",endpoint=endpoint,protocol=e.PROTOCOL,
                   training_commit=s.B2,measurement_commit=s.B3,math_completed=0)
        try:
            with (root/"logs/standby_e.log").open("x") as log:
                standby=subprocess.Popen([sys.executable,"-uB","-m",module,"standby",str(os.getpid())],
                    stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            (root/"note1/standby.pid").write_text(str(standby.pid)+"\n")
            with e.scheduler():
                s.conditions.run_queue()
        except BaseException:
            q.announce("stopped",detail=traceback.format_exc()[-1700:])
            raise


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["check"]:
        check()
    elif sys.argv[1]=="standby":
        with e.scheduler():
            s.standby(int(sys.argv[2]))
    elif sys.argv[1]=="adopt":
        takeover(int(sys.argv[2]),q.ev.safe_name(sys.argv[3]))
    else:
        raise SystemExit("Expected check, adopt or standby")
