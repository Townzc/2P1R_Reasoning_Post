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
    now = dt.datetime.now(dt.timezone.utc).timestamp()
    boot = boot_epoch(proc, hz)
    end = timestamp(end) if end is not None else now
    start = timestamp(previous) if previous else boot
    if not (boot <= start <= end <= now+2) or not math.isfinite(end-start):
        raise ValueError("Timing interval crosses an instance restart or invalid clock")
    def utc(epoch):
        return dt.datetime.fromtimestamp(epoch,dt.timezone.utc).isoformat()
    return dict(instance_hours=(end-boot)/3600, instance_seconds=end-boot, observed_utc=utc(end),
                instance_started_utc=utc(boot), block_started_utc=utc(start),
                block_wall_hours=(end-start)/3600, block_wall_seconds=end-start,
                method="Container PID 1 start, with host boot epoch and process ticks. Includes waits.",
                deferred=deferred(root))


def boundary_clock(root, previous_block):
    if previous_block == "C1":
        # C1 and Note 1 are interleaved. Both use this single elapsed interval.
        event = json.loads((root/"events.jsonl").read_bytes().splitlines()[-1])
        if event["event"]!="finished":
            raise ValueError("C1 not complete")
        return observe(root,end=event["time"])
    if previous_block not in ("S1","S2"):
        raise ValueError("Unknown timing boundary")
    done = root/"a10/dispatch"/(previous_block+"_DONE.json")
    return json.loads(done.read_bytes())["ledger"]["uptime"]


def timed_ledger(root, block, raw):
    previous = {"S1":"C1", "S2":"S1"}[block]
    start = boundary_clock(root,previous)
    return dict(raw,uptime=observe(root,previous=start["observed_utc"]))


def summary(clock):
    if not clock:
        return ""
    return ("本块含等待 %.4f 小时，实例自开机累计 %.4f 小时。"
            % (clock["block_wall_hours"], clock["instance_hours"]))


def unresolved(clock):
    if not clock:
        return ""
    names = clock["deferred"]
    return "附注 1 尚缺 " + "、".join(names) + "。" if names else "附注 1 无待补测量。"
