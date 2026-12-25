"""Cumulative A800 ledger and block admission for Addendum 10, independent of Tinker."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

PROTOCOL = "2148643bb16ea609d878d9f5c991c7838e053ecb"
REVISION = "27effac9ae6d74ac5d65e482621fa743a0519352"
PLAN, LIMIT = 55, 62
BASE = {"C1":45.8,"note1":5.3}
FORECAST = {"S1":1.5, "S2":2.4}
ORDER = tuple(FORECAST)
DROP = ORDER[::-1]
COST = {k:Decimal(str(v))*3600 for k,v in FORECAST.items()}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def seconds(value):
    n=Decimal(str(value))
    require(n.is_finite() and n>=0, "Invalid charge")
    return n


def admission(next_block, used_seconds, cancelled=(), excluded=()):
    """At boundaries only. A skipped conditional block contributes zero to the forecast."""
    require(next_block in ORDER and set(cancelled)|set(excluded) <= set(ORDER), "Unknown block")
    prior=seconds(used_seconds)
    dropped=set(cancelled)
    excluded=set(excluded)
    remaining=[x for x in ORDER[ORDER.index(next_block):] if x not in excluded|dropped]
    def projected():
        return prior+sum(COST[x] for x in remaining)
    before=projected()
    new=[]
    for block in DROP:
        if projected()<=LIMIT*3600:
            break
        if block in remaining:
            remaining.remove(block)
            new.append(block)
            dropped.add(block)
    return dict(protocol=PROTOCOL,revision=REVISION, next_block=next_block, used_seconds=str(prior),
                used_hours=float(prior/3600), planned_hours=PLAN, limit_hours=LIMIT,
                before_hours=float(before/3600), after_hours=float(projected()/3600),
                newly_cancelled=new, cancelled=[x for x in DROP if x in dropped],
                excluded=[x for x in ORDER if x in excluded], remaining=remaining,
                admit=next_block in remaining, in_flight_stop=False)


def ledger(root: Path, *, strict=True):
    """Count each accelerator subprocess once, including all failed attempts and controls.

    Wall time is measured by the trainer/generator launcher. CPU scoring, transfers,
    queue waits and repeated snapshot metadata are excluded. No success-only filter.
    """
    require(not strict or (root/"training").is_dir(), "Training volume unavailable")
    groups=defaultdict(list)
    seen=set()
    patterns={"C1":("training/a11_c1_*","evaluations/*"),
              "note1":("training/note1_control/*","training/note1_replay/*","note1/jobs/*/*"),
              "A10":("training/a10/*","a10/jobs/*/*")}
    for block,patterns_for_block in patterns.items():
        for pattern in patterns_for_block:
            for folder in sorted(root.glob(pattern)):
                path=folder/"TIMING.json"
                if not path.is_file():
                    signs=("GPU_MEMORY.csv","STATUS.json","DONE.json","FAILURE.json","training.log",
                           "generation.log","teacher_forcing.log")
                    if strict and not (pattern.startswith("training/") and re.search(r"_step(128|256|512)$",folder.name)):
                        require(not any((folder/s).exists() for s in signs),
                                "Missing accelerator timing at block boundary")
                    continue
                stat=path.stat()
                key=(stat.st_dev,stat.st_ino)
                require(not path.is_symlink() and key not in seen,"Duplicated timing")
                seen.add(key)
                kind=block
                if block=="A10":
                    label=(folder.parent if pattern.startswith("a10/") else folder).name
                    m=re.match(r"a11_a10_(s1|s2)_",label)
                    require(m,"Unregistered training label")
                    kind=m[1].upper()
                raw=path.read_bytes()
                j=json.loads(raw,parse_float=Decimal)
                require(j["device_index"]==0 and type(j["success"]) is bool and
                        j["phase"] in ("training","generation","teacher_forcing","validation","test","train","validate"),
                        "Unknown GPU subprocess")
                groups[kind].append(dict(unit=folder.relative_to(root).as_posix(),phase=j["phase"],
                                         seconds=str(seconds(j["wall_seconds"])),success=j["success"],
                                         sha256=sha256(raw).hexdigest()))
    by_block={}
    total=Decimal(0)
    for block in (*BASE,*ORDER):
        jobs=groups[block]
        cost=sum((seconds(job["seconds"]) for job in jobs),Decimal(0))
        total+=cost
        by_block[block]=dict(seconds=str(cost),hours=float(cost/3600),timings=len(jobs),
                             failed=sum(not job["success"] for job in jobs),cumulative_hours=float(total/3600))
    return dict(protocol=PROTOCOL,revision=REVISION,plan_hours=PLAN,cap_hours=LIMIT,used_seconds=str(total),
                used_hours=float(total/3600),by_block=by_block,accelerator_processes=dict(groups))


def examples():
    return dict(protocol=PROTOCOL,revision=REVISION,plan_hours=PLAN,cap_hours=LIMIT,baseline_hours=BASE,
                estimates=FORECAST,drop_order=DROP,units="A800 hours, all attempts",
                protected=["C1","note1"],excluded_permanently=["D1","D2"],synthetic=[
                    admission(b,Decimal(h)*3600,**opts) for b,h,opts in [
                      ("S1","51.1",{}),("S1","58.1",{}),("S1","58.10001",{}),
                      ("S1","60.5",{}),("S1","60.6",{}),("S1","62.2",{}),
                      ("S2","59.6",{}),("S2","60",{"excluded":["S2"]}),
                      ("S2","59.7",{}),("S2","59",{"cancelled":["S2"]})]])


if __name__ == "__main__":
    import sys
    data=examples() if sys.argv[1:]==["examples"] else ledger(Path("/p012/a9"),strict="partial" not in sys.argv)
    print(json.dumps(data, indent=2))
