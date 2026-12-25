"""Offline only. Fake local prices and both SQLite databases live in a temporary directory."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum11_ledger as book, a11_note1_t0_live as live


PAGE = b"""<table>
<tr><td>Qwen/Qwen3.5-4B</td><td>$0.10</td><td>$0.01</td><td>$0.50</td><td>$0.737</td></tr>
<tr><td>Qwen/Qwen3.5-9B</td><td>$0.30</td><td>$0.02</td><td>$0.807</td><td>$1.463</td></tr>
<tr><td>thinkingmachines/Inkling-2-Mini-Base</td><td>$0.15</td><td>$0.01</td><td>$0.50</td><td>$0.75</td></tr>
</table>"""


def pst(day):
    return datetime.fromisoformat(day).replace(tzinfo=book.PST)


class LedgerChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.object(book, "ROOT", root))
        self.enterContext(patch.object(live, "WORK", root / "T0"))
        self.clock = self.enterContext(patch.object(book, "now", return_value=pst("2026-12-25T05:30")))
        self.fetch = self.enterContext(patch.object(book.subprocess, "check_output", return_value=PAGE))
        live.WORK.mkdir()
        with closing(sqlite3.connect(live.WORK / "journal.sqlite")) as db:
            live.db_setup(db)
            db.execute("INSERT INTO runs(run) VALUES (1)")
            db.commit()
        self.progress("long", 6123, 3584)
        self.progress("concise", 4096, 3584)

    def progress(self, name, processed, selected):
        with closing(sqlite3.connect(live.WORK / "journal.sqlite")) as db:
            info = json.dumps(dict(processed=processed, new_selected=selected))
            db.execute("INSERT INTO waves(stage,run,progress) VALUES (?,1,?)", (name, info))
            db.commit()

    def t0_cost(self, paid, unresolved):
        with closing(sqlite3.connect(live.WORK / "journal.sqlite")) as db:
            db.executemany("INSERT INTO calls(wave,slot,stage,n,attempt,maximum,upper_usd) VALUES(1,?,'long',?,1,?,?)",
                           [(0, 571, str(paid), str(paid)), (1, 572, str(unresolved), None)])
            db.commit()

    def jobs(self):
        with closing(sqlite3.connect(book.ROOT / "admissions.sqlite")) as db:
            return db.execute("SELECT id, forecast, held, prior_paid, prior_reserved, price_record, paid FROM jobs").fetchall()

    def test_prices_daily_and_pinned(self):
        record = book.price_record()
        self.assertEqual(record["sha256"], sha256(PAGE).hexdigest())
        self.assertEqual(record["day"], "20261225")
        self.assertEqual(book.prices(book.M9), dict(prefill="0.30",sample="0.807",train="1.463"))
        self.fetch.assert_called_once()
        self.clock.return_value = pst("2026-12-26T00:01")
        book.price_record()
        self.assertEqual(self.fetch.call_count, 2)
        self.assertTrue(book.reserve("fit", "1.1"))
        self.assertEqual(json.loads(self.jobs()[0][5]), {**record, "day":"20261226"})

    def test_rejects_changed_missing_or_duplicate_price(self):
        for i, page in enumerate([PAGE.replace(b"0.807", b"0.808"), PAGE.replace(b"Qwen/Qwen3.5-9B", b""), PAGE*2]):
            self.clock.return_value = pst(f"2026-12-{26+i}")
            self.fetch.return_value = page
            with self.assertRaises(ValueError):
                book.reserve("blocked", 1)
        self.assertFalse(self.jobs())

    def test_t0_upper_bound_and_outstanding_wave(self):
        self.progress("long", 570, 0)
        self.progress("concise", 512, 0)
        self.t0_cost("8.712", "0.2")
        self.assertEqual(book.t0(), (D("8.712"), D("150.832988160")))
        self.progress("long", 4000, 3584)
        self.progress("concise", 4095, 3583)
        self.assertEqual(book.t0(), (D("8.712"), D("0.2")))
        self.progress("concise", 4097, 3584)
        with self.assertRaises(ValueError):
            book.t0()

    def test_exact_cap_then_settlement_and_next_job(self):
        self.t0_cost(7,3)
        self.assertTrue(book.reserve("first", "180"))
        self.assertFalse(book.reserve("next", "0.0000001"))
        self.assertEqual(D(book.snapshot()["available_usd"]), 0)
        book.settle("first", "12.876")
        self.assertTrue(book.reserve("next", 2))
        self.assertEqual(tuple(map(D, self.jobs()[-1][1:5])), (D(2), D(3), D("19.876"), D(3)))
        self.assertEqual(D(book.snapshot()["available_usd"]), D("254.124"))
        with self.assertRaises(ValueError):
            book.settle("first", 0)
        with self.assertRaises(ValueError):
            book.settle("unknown", 0)
        with self.assertRaises(sqlite3.IntegrityError):
            book.reserve("next", 1)

    def test_malformed_forecasts_and_actuals(self):
        for price in ("-1","0","Infinity","-Infinity","NaN"):
            with self.assertRaises(ValueError):
                book.reserve("bad", price)
        self.assertTrue(book.reserve("a", 1))
        for price in ("-1","Infinity","NaN"):
            with self.assertRaises(ValueError):
                book.settle("a", price)
        self.assertEqual(D(book.snapshot()["reserved_usd"]), D("1.5"))
        book.settle("a", 0)
        self.assertEqual(D(book.snapshot()["reserved_usd"]), 0)

    def test_pilot_held_even_if_forecast_lower(self):
        self.t0_cost("274.999", "0.001")
        for name, flag, price in [(book.PILOT,False,1), ("other",True,1), (book.PILOT,True,"3.334")]:
            with self.assertRaises(ValueError):
                book.reserve(name, price, pilot=flag)
        self.assertTrue(book.reserve(book.PILOT, "3.33", pilot=True))
        self.assertEqual(D(book.snapshot()["available_usd"]), 0)
        with self.assertRaises(ValueError):
            book.settle(book.PILOT, "5.001")
        self.assertEqual(D(self.jobs()[0][-1]), D("5.001"))
        self.assertFalse(book.reserve("after", 1))

    def test_deadline_closes_only_new_admissions(self):
        self.clock.return_value = pst("2027-01-03T23:59:59")
        self.assertTrue(book.reserve("old", 3))
        self.clock.return_value = pst("2027-01-04T00:00")
        self.assertFalse(book.reserve("late", 1))
        book.settle("old", 3)
        self.assertEqual(len(self.jobs()), 1)

    def test_concurrent_admissions_serialize(self):
        # Four reservations of $75 would exceed $280. At most three may succeed.
        barrier = Barrier(10)
        def request(i):
            barrier.wait(10)
            return book.reserve("fit_"+str(i), "50")
        with ThreadPoolExecutor(max_workers=10) as executor:
            granted = list(executor.map(request, range(10)))
        self.assertEqual(sum(granted), 3)
        self.assertEqual(sorted(D(row[4]) for row in self.jobs()), [0,75,150])
        self.assertEqual(D(book.snapshot()["available_usd"]), 55)
        self.fetch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
