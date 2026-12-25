"""Three failure cases for the block dispatcher at 1f8a22e0f. All network calls and sleeps are mocked.

    python -B probe_a11_addendum10_dispatch.py       (tree of 2f087bf44 plus the dispatcher file)
Each case prints whether the dispatcher is still running afterwards. All three should be "alive".
"""
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path.cwd()))
from operations.p012 import a11_addendum10_dispatch as d


class Reached(BaseException):
    """The dispatcher got past the disturbance."""


def run(events, **extra):
    calls = iter(events)

    def remote(_):
        x = next(calls, None)
        if x is None:
            raise Reached
        if isinstance(x, Exception):
            raise x
        return b'{"event":"' + x.encode() + b'"}'

    notes = []
    with TemporaryDirectory() as tmp, patch.object(d, "HERE", Path(tmp)/"h"), patch.object(d, "BASE", Path(tmp)/"b"), \
            patch.object(d, "check", return_value={}), patch.object(d.pub, "remote", side_effect=remote), \
            patch.object(d.time, "sleep"), patch.object(d, "notify", notes.append):
        ctx = [patch.object(d, k, v) for k, v in extra.items()]
        for c in ctx:
            c.start()
        try:
            d.watch()
            state = "returned"
        except Reached:
            state = "alive"
        except Exception as e:
            state = "stopped by " + type(e).__name__ + ": " + str(e)[:80]
        finally:
            for c in ctx:
                c.stop()
    return state, notes


drop = sp.CalledProcessError(255, "ssh")
print("1. Four separate one-second SSH drops during 40 hours of C1:")
print("  ", run((["training"]*3000+[drop])*4+["training"]*10))
print("2. One Note 1 child fails, the reviewed standby process takes over and C1 goes on:")
print("  ", run(["note1_m1", "stopped", "note1_deferred", "training"]))

req = d.q.run.requests()[0]
ticket = dict(audit=dict(tip="a"*40, path="audit/claude/20261225e/VERDICT_ADDENDUM10.json", verdict="accepted",
                         target_commit=d.TARGET, sha256="b"*64), checks={}, admission={}, gate={})
turn = []


def collect(name):
    turn.append(name)
    if len(turn) == 1:  # what pub.release raises when another local publisher pushed first
        raise ValueError("Unpublished changes")
    raise Reached


def rpc(*a, **k):
    return dict(status="running", ticket=ticket, completed=[req["run_id"]])


real_store = d.pub.store
with TemporaryDirectory() as tmp:
    f = Path(tmp)/"S1_START.json"
    f.write_bytes(d.encode(ticket))
    read = d.tr.read
    with patch.object(d.tr, "read", lambda p: ticket if str(p).endswith("S1_START.json") else read(p)):
        print("3. One publication collides with another publisher while the GPU worker waits for its receipt:")
        print("  ", run(["finished"]*50, collect=collect, rpc=rpc))
