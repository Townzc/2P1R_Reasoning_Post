"""Use the shared serialized ledger. Change only the hold for positions 7 through 21."""
from __future__ import annotations

from contextlib import closing
from decimal import Decimal as D
import json
import sqlite3

from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12_plan as plan
from operations.p012.a11_addendum11_pilot_data import check, cost, LIMIT


def bounds(req):
    name=req["id"]
    check(name in plan.ORDER and req["questions"]==plan.N and req["samples_per_question"]==1
          and req["sampling"]["max_tokens"]==LIMIT,"Unregistered admission")
    prefill=req["prefill_upper"]
    generation=cost("student",prefill,plan.N*LIMIT)
    training=cost("student",train=req["training"]["sequence_tokens"]) if req["training"] else D(0)
    maximum=generation+training
    hold=maximum*(D("1.5") if name in plan.old.FIRST else D(1))
    check(maximum>0 and generation==D(req["sampling_upper_usd"]) and maximum==D(req["forecast_usd"])
          and hold==D(req["reservation_usd"]),"Reservation differs from full token ceiling")
    return "a11_11_"+name,maximum,hold


def reserve(req):
    key,forecast,hold=bounds(req)
    if req["id"] in plan.old.FIRST:
        return io.admit(key,forecast)
    io.rate_check()
    with closing(io.ledger.connect()) as db:
        # BEGIN IMMEDIATE is already held by the original ledger connection.
        prices=io.ledger.price_record()
        stamp=io.ledger.now()
        check(stamp<io.pilot.DEADLINE and prices["day"]==stamp.strftime("%Y%m%d"),
              "Expired quote or start window")
        paid,held=io.ledger.totals(db)
        check(paid>=0 and held>=0 and paid+held+hold<=io.ledger.CAP,"Budget changed. Check again")
        db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,NULL,NULL)",
                   (key,stamp.isoformat(),str(forecast),str(hold),str(paid),str(held),json.dumps(prices)))
        db.commit()


def verify(req,admission,amount):
    key,forecast,hold=bounds(req)
    paid,pending=D(admission["prior_paid_usd"]),D(admission["prior_reserved_usd"])
    check(admission["id"]==key and D(admission["forecast_usd"])==forecast and
          D(admission["reserved_usd"])==hold and D(admission["uncached_upper_usd"])==amount
          and 0<=amount<=forecast and min(paid,pending)>=0 and paid+pending+hold<=io.ledger.CAP,
          "Admission or usage does not reconcile")


def charge(req,amount,live):
    key,forecast,_=bounds(req)
    if req["id"] in plan.old.FIRST:
        return io.charge(key,forecast,amount,live)
    path=io.ledger.ROOT/"admissions.sqlite"
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        row=db.execute("SELECT forecast,held,prior_paid,prior_reserved,paid,opened,price_record "
                       "FROM jobs WHERE id=?",(key,)).fetchone()
    check(row is not None,"Missing original reservation")
    fc,reserved,paid,outstanding,receipt,opened,prices=row
    evidence=json.loads(prices)
    check(evidence["day"]==opened[:10].replace("-",""),"Stale admission")
    for kind,model in (("teacher",io.TEACHER),("student",io.STUDENT)):
        check(all(D(evidence["rates"][model][k])==D(str(v)) for k,v in io.PRICES[kind].items()),
              "Unregistered admission price")
    public=dict(id=key,forecast_usd=fc,reserved_usd=reserved,prior_paid_usd=paid,
                prior_reserved_usd=outstanding,uncached_upper_usd=str(amount),
                priced_on=evidence["day"],price_page_sha256=evidence["sha256"])
    verify(req,public,amount)
    if receipt is None and live:
        io.ledger.settle(key,amount)
    else:
        check(receipt is not None and D(receipt)==amount,"Changed settlement")
    return public
