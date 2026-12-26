"""Keep the original C1 queue moving during a single held MATH publication.

A held file still requires separate, exact, manually verified publication.
This scheduling adapter cannot release the file, authorize retirement or
change a row. It executes at most one following, independent registered
work item before requiring the missing completion record.
"""
from __future__ import annotations

import json

from operations.p012 import a11_addendum10_handover as h

q, root = h.q, h.root
UID = "math/df9d11570aed022fd2baba1755edd9fd1710a5c09506763079760f76be341893"
FIELD = "validation/generation/raw.jsonl"
REASON = "Potential private material in numeric evidence"


def heading(files):
    """Recognize a held heading for scheduling only. No text or tokens leave the host."""
    raw = files.get(FIELD)
    if not raw or any(q.ev.SENSITIVE.search(b) for key, b in files.items() if key != FIELD):
        return False
    lines = raw.splitlines()
    if len(lines) != 500:
        return False
    matches = list(q.ev.SENSITIVE.finditer(raw))
    if len(matches) != 1 or matches[0].group().lower() != b"password:":
        return False
    record = json.loads(lines[130])
    text = record.get("text", "")
    return (record.get("id") == UID and record.get("draw") == 0
            and text.lower().count("password:\n") == 1 and "digit" in text.lower()
            and q.ev.encode(record) == lines[130] + b"\n")


def follow(req, name):
    """Only the next R epoch or next original-grid fit in the same draw."""
    if (req.get("task") != "math" or req.get("model") not in q.tr.FAMILIES
            or req.get("draw") not in q.tr.DRAWS or req.get("attempt") != 1):
        return None
    grid = q.base_grid("math", req["model"], req["draw"])
    item = req["model"], "math", req["draw"], req["arm"], req["lr"]
    if item not in grid:
        return None
    epochs = (2, 4, 8, 16) if item[3] == "R" else (2,)
    if req["epoch"] not in epochs:
        return None
    index = epochs.index(req["epoch"])
    run = q.tr.run_id(*item)

    def endpoint(epoch):
        return run if epoch == epochs[-1] else run + f"_step{epoch * 64}"

    if name != endpoint(req["epoch"]):
        return None
    if index + 1 < len(epochs):
        next_epoch = epochs[index+1]
        return "evaluate", endpoint(next_epoch), dict(req, epoch=next_epoch)
    j = grid.index(item) + 1
    if j == len(grid):
        return None
    next_item = grid[j]
    return "fit", q.tr.run_id(*next_item), next_item


def held(exc):
    if str(exc) != REASON:
        return None
    tb = exc.__traceback__
    while tb and tb.tb_frame.f_code is not q.ev.members.__code__:
        tb = tb.tb_next
    if not tb:
        return None
    state = tb.tb_frame.f_locals
    name, req = state["name"], state["req"]
    next_work = follow(req, name)
    if not next_work or not heading(state["files"]):
        return None
    return name, q.ev.sha(state["files"]["row.json"]), next_work


def independent(work):
    name, digest, (mode, following, args) = work
    required = 0 if mode == "evaluate" else (32 if args[3] == "R" else 10)
    ev = q.ev
    h.s.check(root)
    q.gate.admit(required)
    ev.require(not (root/"completed"/(name+".json")).exists()
               and not (root/"receipts"/(name+".json")).exists()
               and not (root/"evaluations"/following).exists()
               and (mode != "fit" or not (root/"training"/following).exists())
               and not (root/"completed"/(following+".json")).exists(), "Unexpected endpoint state")
    ev.require(ev.sha(ev.blob(root/"evaluations"/name/"row.json")) == digest, "Changed score")
    q.announce("evidence_review_pending", endpoint=name, next_run=following, row_sha256=digest)
    if mode == "evaluate":
        q.evaluate(args, following, False)
    else:
        fit = q.train

        def checked(*a, **kw):
            result = fit(*a, **kw)
            h.s.conditions.smoke.verify_host(root, result[0], minimum=1)
            return result

        q.train = checked
        try:
            q.fit(args)
        finally:
            q.train = fit
    path = root/"completed"/(name+".json")
    ev.require(path.is_file(), "Awaiting exact review for " + name)
    signal = json.loads(ev.blob(path))
    ev.require(signal["row_sha256"] == digest and signal["code_commit"] == h.s.B2
               and signal["name"] == name and signal["run"] == name, "Unverified held row")
    ev.check_zip(ev.blob(root/"archive"/(name+".zip")), signal)


def run():
    """Called inside the existing worker's exclusive GPU lock and E context."""
    examined = set()
    while True:
        try:
            return h.s.conditions.run_queue()
        except ValueError as exc:
            work = held(exc)
            if work is None or work[0] in examined:
                raise
        examined.add(work[0])
        independent(work)
