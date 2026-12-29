"""One admission, a private append-only log and a bounded hold per GSM8K run."""

from __future__ import annotations

import datetime as dt
import json
from contextlib import contextmanager
from decimal import Decimal as D
from decimal import InvalidOperation

from operations.p012 import a11_addendum17_v2_plan as p
from operations.p012.a11_addendum17_v2_state import State

check = p.check


def amount(x):
    check(type(x) in (str, D, int), "Missing or nonnumeric cost")
    try:
        y = D(x)
    except InvalidOperation:
        raise p.Stop("Malformed amount") from None
    check(y.is_finite() and y >= 0, "Invalid cost")
    return y


def check_credit(reading, n, revision, now, attempt):
    check(
        reading["source"] == "portal"
        and reading["run_id"] == n
        and reading["release"] == revision
        and reading["attempt"] == attempt,
        "Credit reading for a different admission",
    )
    stamp = dt.datetime.fromisoformat(reading["as_of"])
    check(
        stamp.utcoffset() is not None and 0 <= (now - stamp).total_seconds() <= 900,
        "Stale balance",
    )
    return amount(reading["balance_usd"])


def headroom(n, balance, paid):
    check(n in p.ORDER and min(balance, paid) >= 0, "Invalid funds")
    if n == p.ORDER[0]:
        check(balance - p.forecast() > p.BUFFER, "Insufficient credit for the pair")
    hold = D(p.request(n)["reserve_usd"])
    check(paid + hold <= p.CAP and balance >= hold, "Cannot reserve")
    return hold


@contextmanager
def locked(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def schema(db, private):
    """SQLite commits the two rollback-journal databases in one transaction."""
    check(not db.in_transaction, "Pending ledger transaction")
    db.execute("ATTACH DATABASE ? AS local", (str(private),))
    for base in ("main", "local"):
        check(
            db.execute(f"PRAGMA {base}.journal_mode").fetchone()[0]
            in ("delete", "memory"),
            "A rollback journal is required",
        )
        db.execute(f"PRAGMA {base}.synchronous=FULL")
    with locked(db):
        db.execute("""CREATE TABLE IF NOT EXISTS a17v2(
            name TEXT PRIMARY KEY, header TEXT NOT NULL, seq INTEGER NOT NULL,
            tip TEXT NOT NULL, result TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS local.log(
            name TEXT NOT NULL, i INTEGER NOT NULL, data TEXT NOT NULL,
            PRIMARY KEY(name,i))""")
        db.execute("""CREATE TABLE IF NOT EXISTS local.billing(
            name TEXT NOT NULL, i INTEGER NOT NULL, data TEXT NOT NULL,
            PRIMARY KEY(name,i))""")


def base_totals(db):
    paid, held = p.t6.account.totals(db)
    rows = dict(db.execute("SELECT id,paid FROM jobs"))
    old = [v for k, v in rows.items() if not k.startswith("a11_17_")]
    initial, reserved = p.ledger.t0()
    check(
        not reserved
        and all(v is not None for v in old)
        and initial + sum(D(v) for v in old) == p.g.OPENING
        and {k for k in rows if k.startswith("a11_17_")} <= {p.MATH, *p.ORDER}
        and paid + held <= p.CAP
        and min(paid, held) >= 0,
        "Unexpected opening ledger",
    )
    return paid, held, rows


def close_math(db, prev, stamp):
    """Called only in the same transaction as first admission of the pair."""
    paid, held, rows = base_totals(db)
    req = p.g.template(p.MATH)
    check(
        paid == p.g.OPENING
        and held == D(req["reserve_usd"])
        and rows[p.MATH] is None
        and not set(p.ORDER) & rows.keys(),
        "Wrong interrupted hold",
    )
    f = p.t8.funds
    f.verify_binding(db, req, 0, prev)
    f.prove_row(f.job(db, p.MATH), req, settled=False)
    check(
        db.execute(
            "UPDATE jobs SET closed=?,paid=? WHERE id=? AND paid IS NULL",
            (stamp, str(p.INTERRUPTED), p.MATH),
        ).rowcount
        == 1,
        "Duplicate MATH accounting",
    )
    check(p.t6.account.totals(db) == (p.START, D(0)), "MATH closure did not reconcile")


def new_header(db, gate, req, prev, reading, quote, now, prior):
    """Caller owns the admission lock. An unsuccessful start leaves all old holds intact."""
    n = req["run_id"]
    check(
        gate == p.gate(req, gate["release"], gate["review"]) and now < p.a.DEADLINE,
        "Gate changed or deadline passed",
    )
    check(
        quote["rates"][p.a.M4] == p.PRICES
        and quote["day"] == now.strftime("%Y%m%d")
        and quote["url"] == p.ledger.URL,
        "Tariff changed",
    )
    balance = check_credit(reading, n, gate["release"], now, 0)
    stamp = now.isoformat()
    with locked(db):
        if n == p.ORDER[0]:
            check(prior is None and prev is not None, "Unexpected predecessor")
            close_math(db, prev, stamp)
        paid, held, rows = base_totals(db)
        check(
            rows.get(p.MATH) is not None
            and amount(rows[p.MATH]) == p.INTERRUPTED
            and not held
            and n not in rows,
            "Changed predecessor or hold",
        )
        if n == p.ORDER[1]:
            check(
                prior
                and prior["run_id"] == p.ORDER[0]
                and prior["gate"]["release"] == gate["release"]
                and prior["gate"]["review"] == gate["review"]
                and prior["gate"]["request_sha256"]
                == p.fingerprint(p.request(p.ORDER[0]))
                and rows.get(p.ORDER[0]) is not None
                and amount(rows[p.ORDER[0]]) == amount(prior["accounting"]["upper_usd"])
                and paid == p.START + amount(rows[p.ORDER[0]]),
                "Missing settled R",
            )
            saved = db.execute(
                "SELECT result FROM a17v2 WHERE name=?", (p.ORDER[0],)
            ).fetchone()
            check(
                saved and saved[0] == p.fingerprint(prior),
                "Predecessor evidence mismatch",
            )
        else:
            check(paid == p.START, "Opening amount changed")
        hold = headroom(n, balance, paid)
        header = dict(
            gate=gate,
            prior_result=p.fingerprint(prior) if prior else None,
            prior_paid_usd=str(paid),
            initial_hold_usd=str(hold),
            forecast_usd=req["forecast_usd"],
            price_day=quote["day"],
            price_source_sha256=quote["sha256"],
            opening=stamp,
            balance_verified=True,
            credit_sha256=p.fingerprint(reading),
        )
        db.execute(
            "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,NULL,NULL)",
            (
                n,
                stamp,
                req["forecast_usd"],
                str(hold),
                str(paid),
                "0",
                json.dumps(quote),
            ),
        )
        db.execute(
            "INSERT INTO a17v2 VALUES (?,?,0,?,NULL)",
            (n, p.encode(header).decode(), p.fingerprint(header)),
        )
        db.execute(
            "INSERT INTO local.billing VALUES (?,?,?)",
            (n, 0, p.encode(reading).decode()),
        )
        check(p.t6.account.totals(db) == (paid, hold), "Coincident reservation")
    return header


def verify_header(db, header, req, gate):
    n = req["run_id"]
    row = p.t8.funds.job(db, n)
    initial = amount(req["reserve_usd"])
    quote = json.loads(row[6])
    stamp = dt.datetime.fromisoformat(row[1])
    check(
        stamp < p.a.DEADLINE
        and header["gate"] == gate
        and row[1] == header["opening"]
        and req == p.request(n)
        and row[2] == req["forecast_usd"] == header["forecast_usd"]
        and initial == amount(header["initial_hold_usd"]) <= amount(row[3])
        and amount(row[4]) == amount(header["prior_paid_usd"])
        and D(row[5]) == 0
        and quote["rates"][p.a.M4] == p.PRICES
        and quote["url"] == p.ledger.URL
        and quote["sha256"] == header["price_source_sha256"]
        and quote["day"] == header["price_day"] == stamp.strftime("%Y%m%d"),
        "Admission metadata changed",
    )
    p.a.t.checked(
        p.ledger.ROOT / ("tinker-prices-" + quote["day"] + ".html"), quote["sha256"]
    )
    proof = db.execute(
        "SELECT data FROM local.billing WHERE name=? AND i=0", (n,)
    ).fetchone()
    check(
        proof and p.fingerprint(json.loads(proof[0])) == header["credit_sha256"],
        "Missing portal proof",
    )
    headroom(
        n, check_credit(json.loads(proof[0]), n, gate["release"], stamp, 0), D(row[4])
    )
    return row


def chain(tip, event):
    return p.fingerprint([tip, event])


class Journal:
    """Before a charged call, commit its maximum liability together with any hold extension."""

    def __init__(self, db, layout, gate):
        self.db = db
        self.layout = layout
        self.name = n = layout.req["run_id"]
        self.state = s = State(layout)
        entry = db.execute(
            "SELECT header,seq,tip,result FROM a17v2 WHERE name=?", (n,)
        ).fetchone()
        check(entry, "No approved admission")
        header, self.count, self.tip, self.sealed = entry
        self.header = h = json.loads(header)
        row = verify_header(db, h, layout.req, gate)
        self.cover = amount(row[3])
        self.paid = amount(h["prior_paid_usd"])
        self.ceiling = None
        self.valid = True
        self.extensions = []
        tip = p.fingerprint(h)
        count = 0
        covered = amount(h["initial_hold_usd"])
        for count, (i, b) in enumerate(
            db.execute("SELECT i,data FROM local.log WHERE name=? ORDER BY i", (n,)), 1
        ):
            item = json.loads(b)
            check(i == count and p.encode(item).decode() == b, "Broken journal")
            tip = chain(tip, item)
            s.apply(item["event"])
            next_cover = max(covered, s.cost())
            check(amount(item["hold"]) == next_cover, "Incorrect exposure")
            if next_cover > covered:
                self.extensions.append(dict(event=count, hold_usd=str(next_cover)))
            covered = next_cover
        check(
            (tip, count, covered) == (self.tip, self.count, self.cover)
            and self.paid + covered <= p.CAP
            and s.cost() <= covered,
            "Journal or limit changed",
        )
        check(
            (self.sealed is None) == (row[8] is None) == (row[7] is None),
            "Incorrect settlement state",
        )
        if self.sealed is not None:
            check(s.complete and amount(row[8]) == s.cost(), "Sealed amount differs")
        self.closed = row[7]

    def line_check(self):
        entry = self.db.execute(
            "SELECT seq,tip,result FROM a17v2 WHERE name=?", (self.name,)
        ).fetchone()
        check(
            entry == (self.count, self.tip, None) and not self.sealed,
            "Concurrent, closed or stale journal",
        )

    def enable(self, reading, when):
        """Only a fresh entry can send requests. Resume starts with all prior exposure charged."""
        check(self.sealed is None and when < p.a.DEADLINE, "Closed or expired job")
        s = self.state
        s.ready()
        gate = self.header["gate"]
        balance = check_credit(reading, self.name, gate["release"], when, len(s.tries))
        first = json.loads(
            self.db.execute(
                "SELECT data FROM local.billing WHERE name=? AND i=0", (self.name,)
            ).fetchone()[0]
        )
        # Do not assume that any interrupted charge has posted to the portal yet.
        ceiling = min(amount(first["balance_usd"]), balance, p.CAP - self.paid)
        if self.name == p.ORDER[0]:
            ceiling -= D(p.request(p.ORDER[1])["reserve_usd"])
        check(self.cover <= ceiling, "Current credit no longer covers this job")
        with locked(self.db):
            self.line_check()
            paid, held, rows = base_totals(self.db)
            check(
                (paid, held) == (self.paid, self.cover)
                and rows[self.name] is None
                and amount(rows[p.MATH]) == p.INTERRUPTED,
                "Intervening admissions",
            )
            self.db.execute(
                "INSERT INTO local.billing SELECT ?,MAX(i)+1,? FROM local.billing WHERE name=?",
                (self.name, p.encode(reading).decode(), self.name),
            )

        self.ceiling = ceiling

    def append(self, kind, **args):
        self.record(dict(kind=kind, **args))

    def record(self, e):
        check(
            self.valid and self.ceiling is not None and not self.sealed,
            "No active admission",
        )
        self.valid = False
        new = self.count + 1
        self.state.apply(e)
        cover = max(self.cover, self.state.cost())
        check(
            cover <= self.ceiling and self.paid + cover <= p.CAP,
            "Exposure limit reached before submission",
        )
        item = dict(event=e, hold=str(cover))
        next_tip = chain(self.tip, item)
        with locked(self.db):
            self.line_check()
            if cover > self.cover:
                check(
                    p.t6.account.totals(self.db) == (self.paid, self.cover),
                    "Outside hold",
                )
                check(
                    self.db.execute(
                        "UPDATE jobs SET held=? WHERE id=? AND paid IS NULL",
                        (str(cover), self.name),
                    ).rowcount
                    == 1,
                    "No open reservation",
                )
                check(
                    sum(p.t6.account.totals(self.db)) <= p.CAP, "Extension exceeds cap"
                )
            self.db.execute(
                "INSERT INTO local.log VALUES (?,?,?)",
                (self.name, new, p.encode(item).decode()),
            )
            self.db.execute(
                "UPDATE a17v2 SET seq=?,tip=? WHERE name=?", (new, next_tip, self.name)
            )
        if cover > self.cover:
            self.extensions.append(dict(event=new, hold_usd=str(cover)))
        self.cover = cover
        self.count = new
        self.tip = next_tip
        self.valid = True

    def receipt(self, closed):
        return dict(
            **self.header,
            closed=closed,
            ledger_key=self.name,
            upper_usd=str(self.state.cost()),
            journal_sha256=self.tip,
            covered_usd=str(self.cover),
            extensions=self.extensions,
            settled_after_usd=str(self.paid + self.state.cost()),
            cap_usd=str(p.CAP),
        )

    def seal(self, result):
        check(
            self.state.complete
            and result["run_id"] == self.name
            and result["gate"] == self.header["gate"],
            "Incomplete or different fit",
        )
        closed = result["accounting"]["closed"]
        check(
            self.receipt(closed) == result["accounting"]
            and dt.datetime.fromisoformat(closed)
            >= dt.datetime.fromisoformat(self.header["opening"]),
            "Wrong receipt",
        )
        digest = p.fingerprint(result)
        if self.sealed is not None:
            check(
                digest == self.sealed and closed == self.closed,
                "Settlement replay differs",
            )
            return
        with locked(self.db):
            self.line_check()
            check(
                p.t6.account.totals(self.db) == (self.paid, self.cover),
                "Unexpected concurrent hold",
            )
            check(
                self.db.execute(
                    "UPDATE jobs SET paid=?,closed=? WHERE id=? AND paid IS NULL",
                    (str(self.state.cost()), closed, self.name),
                ).rowcount
                == 1,
                "Already settled",
            )
            self.db.execute(
                "UPDATE a17v2 SET result=? WHERE name=?", (digest, self.name)
            )
            check(
                p.t6.account.totals(self.db) == (self.paid + self.state.cost(), D(0))
                and self.paid + self.state.cost() <= p.CAP,
                "Ending total changed",
            )
        self.sealed = digest
        self.closed = closed
