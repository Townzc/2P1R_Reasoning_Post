"""Serialized Tinker admissions. Keep all receipts and accounts outside the public tree."""
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from zoneinfo import ZoneInfo

ROOT = Path(".local/p012_20261111/a11/addendum11")
URL = "https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/"
PST = ZoneInfo("America/Los_Angeles")
CAP = D("280")
M4, M9, INK = "Qwen/Qwen3.5-4B", "Qwen/Qwen3.5-9B", "thinkingmachines/Inkling-2-Mini-Base"
RATES = {M4: ("0.10","0.50","0.737"), M9: ("0.30","0.807","1.463"), INK: ("0.15","0.50","0.75")}
PILOT = "a11_11_t3_pilot"


def now():
    return datetime.now(PST)


def price_record():
    day = now().strftime("%Y%m%d")
    path = ROOT / f"tinker-prices-{day}.html"
    if not path.is_file():
        body = subprocess.check_output(["curl","-fsSL","--max-time","45",URL])
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(body)
        tmp.replace(path)
    body = path.read_bytes()
    records = {}
    for row in re.findall(r"<tr[^>]*>.*?</tr>",body.decode(),re.S):
        fields = re.sub(r"<[^>]+>", " ", row).split()
        for name, registered in RATES.items():
            if name not in fields:
                continue
            pre, cache, output, train = re.findall(r"\$([0-9.]+)", " ".join(fields))
            if tuple(map(D,(pre,output,train))) != tuple(map(D,registered)) or name in records:
                raise ValueError("Prices changed or ambiguous. Recompute outstanding forecast.")
            records[name] = dict(prefill=pre,sample=output,train=train)
    if records.keys()!=RATES.keys():
        raise ValueError("Incomplete pricing page")
    return dict(day=day,sha256=sha256(body).hexdigest(),url=URL,rates=records)


def prices(model):
    return price_record()["rates"][model]


def t0():
    """Conservative envelope for the independent T0 runner, including any in-flight wave."""
    from operations.p012.a11_note1_t0_live import status
    s = status()
    progress = s["progress"]
    remaining = D(0)
    for stage, prior, count, limit in (("long",570,5553,4096),("concise",512,3584,2048)):
        p = progress.get(stage,{})
        rows = count - (p.get("processed",prior) - prior)
        if not 0 <= rows <= count:
            raise ValueError("Unexpected T0 offsets")
        if p.get("new_selected",0) < 3584:
            remaining += 4*rows*((8192-limit)*D("0.30")+limit*D("0.807"))/1_000_000
    return D(s["t0_uncached_upper_usd"]), max(remaining,D(s["unresolved_maximum_usd"]))


def connect():
    db = sqlite3.connect(ROOT/"admissions.sqlite",timeout=60)
    db.execute("""CREATE TABLE IF NOT EXISTS jobs(
        id TEXT PRIMARY KEY, opened TEXT, forecast TEXT, held TEXT, prior_paid TEXT,
        prior_reserved TEXT, price_record TEXT, closed TEXT, paid TEXT)""")
    db.execute("BEGIN IMMEDIATE")
    return db


def totals(db):
    spent, held = t0()
    for actual, reserve_usd in db.execute("SELECT paid, held FROM jobs"):
        if actual is None:
            held += D(reserve_usd)
        else:
            spent += D(actual)
    return spent, held


def reserve(run_id, forecast_usd, *, pilot=False):
    forecast = D(str(forecast_usd))
    if not forecast.is_finite() or forecast<=0 or pilot!=(run_id==PILOT):
        raise ValueError("Invalid forecast")
    amount = D(5) if pilot else forecast*D("1.5")
    if pilot and amount < forecast*D("1.5"):
        raise ValueError("Pilot forecast too high")
    with closing(connect()) as db:
        record = price_record()
        if now() >= datetime(2027,1,4,tzinfo=PST):
            return False
        paid, held = totals(db)
        if paid+held+amount>CAP:
            return False
        db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,NULL,NULL)",
                   (run_id,now().isoformat(),str(forecast),str(amount),str(paid),str(held),json.dumps(record)))
        db.commit()
    return True


def settle(run_id,actual_usd):
    actual = D(str(actual_usd))
    if not actual.is_finite() or actual<0:
        raise ValueError("Invalid cost")
    with closing(connect()) as db:
        n = db.execute("UPDATE jobs SET paid=?, closed=? WHERE id=? AND paid IS NULL",
                       (str(actual),now().isoformat(),run_id))
        if n.rowcount!=1:
            raise ValueError("Missing or already settled")
        db.commit()
        if (run_id==PILOT and actual>5) or sum(totals(db))>CAP:
            raise ValueError("Check aggregate usage before proceeding")


def snapshot():
    with closing(connect()) as db:
        paid,held = totals(db)
        jobs = list(db.execute("SELECT id, held, paid FROM jobs ORDER BY opened"))
        return dict(time=now().isoformat(),uncached_completed_and_t0_usd=str(paid),reserved_usd=str(held),
                    available_usd=str(CAP-paid-held),jobs=jobs)


if __name__=="__main__":
    print(json.dumps(snapshot(),indent=2))
