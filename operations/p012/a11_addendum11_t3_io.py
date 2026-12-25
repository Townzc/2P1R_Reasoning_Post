"""Private, replayable T3 token journal. All paid work uses the shared admissions ledger."""
from __future__ import annotations

from contextlib import closing, contextmanager, ExitStack
from decimal import Decimal as D
import fcntl
import json
import os
import sqlite3

from operations.p012 import a11_addendum11_pilot as pilot
from operations.p012 import a11_addendum11_ledger as ledger
from operations.p012.a11_addendum11_pilot_data import (BASE, STUDENT, TEACHER, PRICES, LIMIT,
    check, cost, encode, fingerprint, parameters, sha256)

WORK = BASE / "t3"
TEACHER_LIMIT = 10240
WAVE = 64


def rate_check():
    rates = ledger.price_record()["rates"]
    for kind, name in (("teacher", TEACHER), ("student", STUDENT)):
        check(all(D(rates[name][key]) == D(str(rate)) for key,rate in PRICES[kind].items()),
              "T3 price mismatch. Recompute admissions")
    check(ledger.now() < pilot.DEADLINE, "End of Tinker window")


def admit(key, amount):
    rate_check()
    check(ledger.reserve(key,amount), "Insufficient allowance for next T3 job")


def charge(key, forecast, actual, live):
    """Settle once. Verify the original admission also on offline replay."""
    with closing(sqlite3.connect((BASE/"admissions.sqlite").resolve().as_uri()+"?mode=ro", uri=True)) as db:
        record = db.execute("SELECT forecast,held,prior_paid,prior_reserved,paid,opened,price_record "
                            "FROM jobs WHERE id=?", (key,)).fetchone()
    check(record is not None, "T3 job has no admission")
    fc, held, paid, outstanding, receipt, opened, prices = record
    check(D(fc) == forecast and D(held)==D("1.5")*forecast and 0<=actual<=forecast
          and D(paid)+D(outstanding)+D(held)<=ledger.CAP, "Admission arithmetic changed")
    evidence = json.loads(prices)
    check(evidence["day"] == opened[:10].replace("-",""), "Stale admission date")
    for kind, name in (("teacher", TEACHER), ("student", STUDENT)):
        check(all(D(evidence["rates"][name][k]) == D(str(v)) for k,v in PRICES[kind].items()),
              "Unexpected T3 admission rate")
    if receipt is None and live:
        ledger.settle(key,actual)
    else:
        check(receipt is not None and D(receipt)==actual, "T3 settlement mismatch")
    return dict(id=key,forecast_usd=fc,reserved_usd=held,prior_paid_usd=paid,prior_reserved_usd=outstanding,
                uncached_upper_usd=str(actual),priced_on=evidence["day"],price_page_sha256=evidence["sha256"])


@contextmanager
def journal(name, plan, live=False):
    os.umask(0o077)
    path = WORK / (name+".sqlite")
    check(name.replace("_","").isalnum() and not path.is_symlink(), "Invalid journal path")
    with ExitStack() as stack:
        if live:
            WORK.mkdir(mode=0o700,parents=True,exist_ok=True)
            lock = stack.enter_context((WORK/"writer.lock").open("a+"))
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            db = sqlite3.connect(path)
        else:
            check(path.is_file(), "No local journal for offline replay")
            db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
        stack.enter_context(closing(db))
        j = Journal(db,stack,plan,live)
        yield j
        check(j.keys == {r[0] for r in db.execute("SELECT id FROM jobs")}, "Surplus T3 request")


class Journal:
    def __init__(self, db, stack, plan, live):
        self.db, self.stack, self.live = db, stack, live
        self.plan = fingerprint(plan)
        self.client = None
        self.samplers = {}
        self.keys = set()
        if live:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA synchronous=FULL;
                CREATE TABLE IF NOT EXISTS jobs(
                    id TEXT PRIMARY KEY, plan TEXT, request_sha TEXT, created TEXT, response BLOB,
                    response_sha TEXT, actual TEXT);
            """)
        check(not db.execute("SELECT id FROM jobs WHERE plan!=? OR response IS NULL",
                             (self.plan,)).fetchone(), "Changed plan or unknown outcome. Retain reservation")

    def service(self):
        check(self.live, "Replay cannot submit requests")
        if self.client is None:
            self.client = pilot.connect(self.stack)
        return self.client

    def start(self, specs):
        check(self.live and pilot.now() < pilot.DEADLINE, "Inactive T3 launch")
        with self.db:
            self.db.executemany("INSERT INTO jobs VALUES(?,?,?,?,NULL,NULL,NULL)",
                    [(k,self.plan,fingerprint(v),pilot.now().isoformat()) for k,v in specs.items()])

    def finish(self, key, result, amount):
        raw = encode(result)
        with self.db:
            cursor = self.db.execute("UPDATE jobs SET response=?,response_sha=?,actual=? "
                                     "WHERE id=? AND response IS NULL",(raw,sha256(raw).hexdigest(),str(amount),key))
            check(cursor.rowcount==1, "Duplicate or unregistered reply")

    def saved(self, key, spec):
        row = self.db.execute("SELECT request_sha,response,response_sha,actual FROM jobs WHERE id=?", (key,)).fetchone()
        if row is None:
            check(self.live, "Missing offline response")
            return None
        req,raw,digest,amount = row
        check(req==fingerprint(spec) and raw is not None and sha256(raw).hexdigest()==digest,
              "Altered request or response")
        self.keys.add(key)
        return json.loads(raw),D(amount)

    def sample(self, requests, *, teacher=False, adapter=None, reservation=None):
        """Teacher waves are separately reserved. Student waves share one whole-fit admission."""
        check(1<=len(requests)<=WAVE and (reservation is not None)==teacher
              and not (teacher and adapter), "Bad T3 sampling wave")
        model = TEACHER if teacher else STUDENT
        rates = "teacher" if teacher else "student"
        ceiling = TEACHER_LIMIT if teacher else LIMIT
        specs = {key:dict(model=model,prefix_sha256=fingerprint(ids),prefill=len(ids),
                         adapter_sha256=fingerprint(adapter) if adapter else None,
                         parameters=dict(parameters(seed,teacher),max_tokens=ceiling))
                 for key,ids,seed in requests}
        check(len(specs)==len(requests) and not self.keys.intersection(specs), "Repeated sampling id")
        missing = [key for key,spec in specs.items() if self.saved(key,spec) is None]
        bound = cost(rates,sum(s["prefill"] for s in specs.values()),ceiling*len(specs))
        if missing:
            check(len(missing)==len(requests), "Partial wave. Reconcile before continuing")
            if teacher:
                admit(reservation,bound)
            else:
                rate_check()
            if (model,adapter) not in self.samplers:
                args = dict(model_path=adapter) if adapter else dict(base_model=model)
                self.samplers[model,adapter] = self.service().create_sampling_client(**args).result()
            self.submit(specs,requests,self.samplers[model,adapter],rates)
        answers, actual = [], D(0)
        for key,spec in specs.items():
            raw, amount = self.saved(key,spec)
            tokens = raw["tokens"]
            check(raw["stop_reason"] in ("stop","length") and len(tokens)<=ceiling
                  and all(type(t) is int and t>=0 for t in tokens)
                  and amount==cost(rates,spec["prefill"],len(tokens)), "Invalid sampling usage")
            answers.append(raw)
            actual += amount
        receipt = charge(reservation,bound,actual,self.live) if teacher else None
        return answers,actual,receipt

    def submit(self, specs, requests, sampler, rates):
        import tinker
        self.start(specs)
        pending, failed = {}, []
        for key,ids,_ in requests:
            try:
                params = tinker.SamplingParams(**specs[key]["parameters"])
                pending[key] = sampler.sample(tinker.ModelInput.from_ints(ids),num_samples=1,sampling_params=params)
            except Exception:
                failed.append(key)
        for key,future in pending.items():
            try:
                seq, = future.result().sequences
                raw = dict(tokens=seq.tokens,stop_reason=seq.stop_reason,sequence_id=seq.sequence_id)
                self.finish(key,raw,cost(rates,specs[key]["prefill"],len(seq.tokens)))
            except Exception:
                failed.append(key)
        check(not failed, "Unresolved T3 calls. Keep the full reservation and investigate")
