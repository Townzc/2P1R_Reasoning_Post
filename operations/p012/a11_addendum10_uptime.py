"""A800 active instance time is distinct from accelerator subprocess time.

Use the instance's init process, never the host kernel's uptime. The predecessor
boundary includes the entire interval between blocks, including scoring, queue
start and receipt waits. All elapsed times refer to this running instance.
"""
from __future__ import annotations
import datetime as dt
import json
import math
import os
from pathlib import Path
import re


def boot_epoch(proc=Path("/proc"), hz=None):
    ticks = os.sysconf("SC_CLK_TCK") if hz is None else hz
    # Fields after the final ')' begin with field 3. Field 22 is starttime.
    parts = (proc/"1/stat").read_bytes().rsplit(b")",1)[1].split()
    kernel, = [int(x.split()[1]) for x in (proc/"stat").read_text().splitlines()
               if x.startswith("btime ")]
    if kernel <= 0 or ticks <= 0 or int(parts[19]) < 0:
        raise ValueError("Invalid instance clock")
    return kernel + int(parts[19]) / ticks


def deferred(root):
    """Exclude a delayed measurement only once its verified ACK has been recorded."""
    folder = root/"note1"
    names = []
    for f in sorted((folder/"deferred").glob("*.json")):
        if f.is_symlink() or not re.fullmatch("[a-z0-9_]+",f.stem):
            raise ValueError("Invalid deferred record")
        ack = folder/"acks"/f.name
        if not ack.is_file() or ack.is_symlink():
            names.append(f.stem)
    return names


def timestamp(text):
    value = dt.datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return value.timestamp()


def observe(root, previous=None, end=None, *, proc=Path("/proc"), hz=None):
    return _interval(root, previous, end, proc, hz, strict=True)


def _interval(root, previous=None, end=None, proc=Path("/proc"), hz=None, *, strict=False,
              first_event=None):
    """Only the wall clock is optional. Validate deferred measurements separately."""
    pending = deferred(root)
    now = dt.datetime.now(dt.timezone.utc).timestamp()

    def utc(epoch):
        return dt.datetime.fromtimestamp(epoch,dt.timezone.utc).isoformat() if epoch is not None else None

    finish = boot = start = None
    missing = None
    try:
        stamp = timestamp(end) if end is not None else now
        if not math.isfinite(stamp) or stamp > now+2:
            raise ValueError("Invalid end time")
        finish = stamp
        epoch = boot_epoch(proc, hz)
        if not math.isfinite(epoch) or epoch > finish:
            raise ValueError("Instance boot is later than the recorded boundary")
        boot = epoch
        beginning = timestamp(previous) if previous is not None else boot
        if first_event is not None and timestamp(first_event)<boot:
            raise ValueError("Block spans a restart")
        if not boot <= beginning <= finish:
            raise ValueError("Timing interval crosses an instance restart or invalid clock")
        start = beginning
    except (OSError, IndexError, ValueError, TypeError, OverflowError, ZeroDivisionError):
        if strict:
            raise
        missing = "restart_or_unavailable_clock"
    elapsed = None if boot is None else finish-boot
    wall = None if start is None else finish-start
    out = dict(instance_hours=None if elapsed is None else elapsed/3600, instance_seconds=elapsed,
               observed_utc=utc(finish), instance_started_utc=utc(boot), block_started_utc=utc(start),
               block_wall_hours=None if wall is None else wall/3600, block_wall_seconds=wall,
               method="Container PID 1 start, with host boot epoch and process ticks. Includes waits.",
               deferred=pending)
    if missing:
        out["timing_missing"] = missing
    return out


def boundary_clock(root, previous_block):
    if previous_block == "C1":
        # C1 and Note 1 are interleaved. Both use this single elapsed interval.
        events = (root/"events.jsonl").read_bytes().splitlines()
        event = json.loads(events[-1])
        if event["event"]!="finished":
            raise ValueError("C1 not complete")
        return _interval(root,end=event.get("time", ""),first_event=json.loads(events[0]).get("time"))
    if previous_block not in ("S1","S2"):
        raise ValueError("Unknown timing boundary")
    done = root/"a10/dispatch"/(previous_block+"_DONE.json")
    return json.loads(done.read_bytes())["ledger"]["uptime"]


def timed_ledger(root, block, raw):
    previous = {"S1":"C1", "S2":"S1"}[block]
    start = boundary_clock(root,previous)
    return dict(raw,uptime=_interval(root,previous=start.get("observed_utc") or ""))


def summary(clock):
    if not clock:
        return ""
    def hours(key):
        return "缺失" if clock[key] is None else f"{clock[key]:.4f} 小时"
    detail = "实例重启或计时不可用，卡时另计。" if clock.get("timing_missing") else ""
    return f"本块含等待 {hours('block_wall_hours')}，实例自开机累计 {hours('instance_hours')}。" + detail


def unresolved(clock):
    if not clock:
        return ""
    names = clock["deferred"]
    return "附注 1 尚缺 " + "、".join(names) + "。" if names else "附注 1 无待补测量。"
