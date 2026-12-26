"""Install the single-item publication check at a completed C1 endpoint.

Run from the existing deployment with the reviewed training revision.
The old worker finishes generation, scoring and evidence before giving
up the device lock. No process receives a termination signal.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import traceback

from operations.p012 import a11_addendum9_heading_policy as policy
from operations.p012 import a11_addendum9_math_handoff as handoff

h = handoff.h
q, s, root = h.q, h.s, h.root
ev = q.ev
MODULE = "operations.p012.a11_addendum9_heading_controller"
HANDOFF = "8ec9e52d92a5620848946a0bf3bf931d124c69106a7157417b87d98c4fa9ed52"


def checks():
    s.check(root)
    control = q.tr.read(root/"CONTROL_PASS.json")
    ev.require(control["pass"] is True and control["code_commit"] == q.execution_commit() == s.B2,
               "Paired control changed")
    ev.require((root/"note1/REQUIRED").is_file() and not (root/"note1/deferred").exists(),
               "Unexpected measurement state")
    ev.require(ev.sha(Path(ev.__file__).read_bytes()) == policy.SCANNER and
               ev.sha(Path(handoff.__file__).read_bytes()) == HANDOFF and
               any(item["event"] == "rule_e_active" for item in h.events()), "Unverified scheduler")
    q.gate.check()
    q.note.check()


def active(previous, endpoint):
    latest = h.events()[-1]
    ev.require(previous > 1 and int((root/"queue.pid").read_text()) == previous and
               latest["event"] == "generating" and latest["endpoint"] == endpoint and
               endpoint.startswith("a11_c1_det_") and policy.C1.fullmatch(endpoint) and
               not (root/"completed"/(endpoint+".json")).exists(), "Wrong handover point")
    os.kill(previous, 0)
    ev.require(not (root/"HOLD").exists() and not (root/"REVIEW_HOLD").exists(), "Pending review")
    ev.require((root/"evaluations"/endpoint/"validation/generation/GENERATION_COMPLETE.json").is_file(),
               "Validation generation still active")
    raw = ev.blob(root/"evaluations"/endpoint/policy.MEMBER)
    ev.require(not policy.ORIGINAL.search(raw), "Choose an unflagged validation boundary")


@contextmanager
def marker(previous):
    path = root/"HOLD"
    tag = ("Finish this C1 endpoint before updating evidence checks " + str(os.getpid()) + "\n").encode()
    with path.open("xb") as out:
        out.write(tag)
        out.flush()
        os.fsync(out.fileno())
        original = os.fstat(out.fileno())
    try:
        yield
    finally:
        current = path.lstat()
        ev.require((original.st_dev, original.st_ino, original.st_mtime_ns) ==
                   (current.st_dev, current.st_ino, current.st_mtime_ns) and ev.blob(path) == tag and
                   int((root/"queue.pid").read_text()) == previous and not (root/"REVIEW_HOLD").exists(),
                   "New hold or new worker")
        path.unlink()


def finished_boundary(endpoint):
    before, last = h.events()[-2:]
    ev.require(last["event"] == "stopped" and "C1 admission closed" in last["detail"] and
               before["event"] == "evidence_ready" and before["endpoint"] == endpoint, "Unexpected exit")
    record = q.tr.read(root/"completed"/(endpoint+".json"))
    ev.require(record["name"] == endpoint and record["code_commit"] == s.B2 and
               record["row_sha256"] == ev.sha(ev.blob(root/"evaluations"/endpoint/"row.json")) and
               not (root/"note1/ready"/(endpoint+".json")).exists() and
               not (root/"receipts"/(endpoint+".json")).exists(), "Unexpected evidence state")
    ev.check_zip(ev.blob(root/"archive"/(endpoint+".zip")), record)
    ev.require(not subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"]).strip(), "GPU busy")


def run(endpoint, log_path):
    pid = str(os.getpid())
    tmp = root/("queue.pid." + pid)
    ev.publish(tmp, (pid + "\n").encode())
    tmp.replace(root/"queue.pid")
    try:
        with log_path.open("x") as log:
            child = subprocess.Popen([sys.executable, "-uB", "-m", MODULE, "standby", pid],
                                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                     start_new_session=True)
        (root/"note1/standby.pid").write_text(str(child.pid) + "\n")
        q.announce("math_heading_check_active", endpoint=endpoint, protocol=h.e.PROTOCOL,
                   training_commit=s.B2, measurement_commit=s.B3, review=policy.REVIEW,
                   policy_sha256=ev.sha(Path(policy.__file__).read_bytes()), handoff_sha256=HANDOFF)
        with policy.packager(), h.e.scheduler():
            handoff.run()
    except BaseException:
        q.announce("stopped", detail=traceback.format_exc()[-1700:])
        raise


def takeover(previous, endpoint):
    checks()
    log = root/"logs"/("standby_heading_" + str(os.getpid()) + ".log")
    ev.require(not log.exists(), "Standby log already present")
    with (root/"gpu0.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise RuntimeError("No active C1 scheduler")
        active(previous, endpoint)
        with marker(previous):
            print("Waiting for the current C1 generation, score and evidence.", flush=True)
            fcntl.flock(lock, fcntl.LOCK_EX)
            finished_boundary(endpoint)
        s.check(root)
        run(endpoint, log)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["check"]:
        checks()
    elif len(sys.argv) == 4 and sys.argv[1] == "adopt":
        takeover(int(sys.argv[2]), ev.safe_name(sys.argv[3]))
    elif len(sys.argv) == 3 and sys.argv[1] == "standby":
        with policy.packager(), h.e.scheduler():
            s.standby(int(sys.argv[2]))
    else:
        raise SystemExit("Expected check, adopt or standby")
