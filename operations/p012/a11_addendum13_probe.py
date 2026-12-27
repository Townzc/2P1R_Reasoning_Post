"""Offline stress test using the reviewed inputs, a temporary ledger and a fake provider."""

import json
from contextlib import ExitStack, redirect_stdout
from datetime import datetime
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from operations.p012 import a11_addendum13 as a
from operations.p012.a11_addendum11_pilot_data import PRICES, Stop, check, fingerprint


def run():
    from test_p012_a11_addendum11_t3_resume import NEW, Double

    io = a.reviewed.io
    rt = a.rt
    ledger = io.ledger
    jobs, roster, cards, history = a.prior()
    with patch.object(io.pilot, "connect", side_effect=AssertionError("Offline only")):
        bundle = a.original.data.build()
        a.original.check_execution(bundle, a.PLAN.old.patch.ORIGINAL)
    now = datetime(2026, 12, 26, 17, tzinfo=ledger.PST)
    rates = {rt.d.STUDENT: PRICES["student"], rt.d.TEACHER: PRICES["teacher"]}
    quote = dict(
        day="20261226",
        sha256="0" * 64,
        rates={k: {m: str(c) for m, c in v.items()} for k, v in rates.items()},
    )

    def fake(name, release, req, proof=None):
        return dict(id=name, release=release, review={"synthetic": True}, binding=fingerprint(req))

    report = {}
    with TemporaryDirectory() as temporary, ExitStack() as stack:
        root = Path(temporary)
        job_root = root / "jobs"
        job_root.mkdir()
        for mod, k, obj in [
            (io, "BASE", root),
            (io, "WORK", job_root),
            (ledger, "ROOT", root),
            (a, "OUT", root / "output"),
            (a.reviewed.v2, "PRIVATE", root / "temp"),
            (a, "gate", fake),
        ]:
            stack.enter_context(patch.object(mod, k, obj))
        for mod, k, obj in [
            (ledger, "now", now),
            (io.pilot, "now", now),
            (ledger, "t0", (D("239.662012521"), D(0))),
            (ledger, "price_record", quote),
        ]:
            stack.enter_context(patch.object(mod, k, return_value=obj))
        stack.enter_context(redirect_stdout(StringIO()))
        for idx, name in enumerate(a.NAMES):
            req = jobs[name]
            g = fake(name, NEW, req)

            def attempt(client, recover=False):
                with patch.object(io.pilot, "connect", return_value=client):
                    return a.execute_fit(bundle, req, jobs, NEW, live=True, recover=recover, g=g)

            if not idx:
                try:
                    attempt(Double(step=100))
                except ConnectionError:
                    pass
                else:
                    raise AssertionError("Training failure not raised")
                before = a.account.snapshot(a.CAP)
                with patch.object(io.pilot, "connect", side_effect=ConnectionError("Unavailable")):
                    try:
                        a.execute_fit(bundle, req, jobs, NEW, live=True, recover=True, g=g)
                    except ConnectionError:
                        pass
                    else:
                        raise AssertionError("Handshake failure not raised")
                check(
                    before == a.account.snapshot(a.CAP) and len(rt.backend.lineage(name)[1]) == 1,
                    "Consumed a failed handshake",
                )
                partial = Double(samples={500})
                try:
                    attempt(partial, True)
                except Stop as e:
                    check("Unresolved" in str(e), "Unexpected simulated failure")
                else:
                    raise AssertionError("Expected missing response")
                final = Double()
                files = attempt(final, True)
                check(
                    final.calls[0] == partial.calls[499]
                    and len(final.calls) == 489
                    and not final.updates,
                    "Duplicate response or retraining",
                )
            else:
                files = attempt(Double())
            with patch.object(
                io.pilot, "connect", side_effect=AssertionError("Unexpected replay service")
            ):
                check(files == a.execute_fit(bundle, req, jobs, NEW), "Replayed bytes differ")
            a.original.publishable(a.OUT / name, {**files, "GATE.json": a.encode(g)})
            a.cell(name, (jobs, roster, cards, history), NEW, published=False)
            result = json.loads(files["RESULT.json"])
            check(
                result["steps"] == 1024
                and result["summary"]["questions"] == 1000
                and result["admission"]["limit_usd"] == "280",
                "Invalid dose or ceiling",
            )
            report[name] = dict(
                steps=result["steps"],
                questions=result["summary"]["questions"],
                reserve=result["admission"]["reserved_usd"],
                interruptions=json.loads(files["RECOVERY.json"])["count"],
                replayed_identically=True,
            )
        end = a.account.snapshot(a.CAP)
        check(
            len(end["jobs"]) == 4
            and D(end["reserved_usd"]) == 0
            and D(end["uncached_completed_and_t0_usd"]) <= 280,
            "Outstanding temporary hold",
        )
    return dict(fake_provider=True, paid_model_calls=0, failed_handshake_unchanged=True, results=report)


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
