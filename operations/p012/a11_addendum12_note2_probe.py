"""Rehearse an over-USD-3 evaluation with two simulated interruptions and no provider access."""

from __future__ import annotations

import json
from contextlib import ExitStack, redirect_stdout
from datetime import datetime
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12_note2_plan as plan
from operations.p012 import a11_addendum12_note2_runtime as rt
from operations.p012.a11_addendum11_pilot_data import PRICES, Stop, check, fingerprint


def run():
    from test_p012_a11_addendum11_t3_resume import NEW, Double

    class Longer(Double):
        def sample(self, *args, **kwargs):
            future = super().sample(*args, **kwargs)
            future.result().sequences[0].tokens = [200001, 200004] + [42] * 6300 + [200010, 200006]
            return future

    cap, base = D("288"), D("281")
    policy = {"limit_usd": "288", "totals_sha256": "0" * 64, "reconciliation_commit": "a" * 40}
    with patch.object(io.pilot, "connect", side_effect=AssertionError("Service unavailable in CPU replay")):
        bundle = rt.patch.original.data.build()
        jobs, roster, cards = rt.patch.original.check_execution(bundle, rt.patch.ORIGINAL)
    inventory = plan.inventory(jobs)
    req = inventory["t3_long_l_s29"]
    ledger = io.ledger
    now = datetime(2026, 12, 25, 17, tzinfo=ledger.PST)
    rates = {rt.d.STUDENT: PRICES["student"], rt.d.TEACHER: PRICES["teacher"]}
    quote = dict(
        day="20261225",
        sha256="0" * 64,
        rates={k: {m: str(c) for m, c in v.items()} for k, v in rates.items()},
    )
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        root = Path(tmp)
        for module, key, value in [(io, "BASE", root), (io, "WORK", root / "jobs"), (ledger, "ROOT", root)]:
            stack.enter_context(patch.object(module, key, value))
        for module, key, value in [
            (ledger, "now", now),
            (io.pilot, "now", now),
            (ledger, "t0", (base, D(0))),
            (ledger, "price_record", quote),
        ]:
            stack.enter_context(patch.object(module, key, return_value=value))

        def start():
            rt.account.reserve(*plan.bounds(req), cap, fingerprint(req))

        def attempt(client, recover):
            with patch.object(io.pilot, "connect", return_value=client):
                return rt.run(
                    bundle,
                    req,
                    NEW,
                    policy=policy,
                    live=True,
                    recover=recover,
                    admit=(lambda: None) if recover else start,
                )

        def replay(recover):
            with patch.object(
                io.pilot, "connect", side_effect=AssertionError("Unexpected replay connection")
            ):
                return rt.run(bundle, req, NEW, policy=policy, recover=recover)

        first = Double(step=100)
        try:
            attempt(first, False)
        except ConnectionError:
            pass
        else:
            raise AssertionError("Expected failure at update 100")
        before = rt.account.snapshot(cap)
        with patch.object(io.pilot, "connect", side_effect=ConnectionError("Offline")):
            try:
                rt.run(bundle, req, NEW, policy=policy, live=True, recover=True, admit=lambda: None)
            except ConnectionError:
                pass
            else:
                raise AssertionError("Expected unavailable service")
        check(
            rt.account.snapshot(cap) == before and len(rt.backend.lineage(req["id"])[1]) == 1,
            "Failed handshake changed the admission or journal",
        )
        second = Longer(samples={500})
        try:
            attempt(second, True)
        except Stop as exc:
            check("Unresolved" in str(exc), "Unexpected synthetic failure")
        else:
            raise AssertionError("Expected missing response")
        last = Longer()
        output = attempt(last, True)
        check(
            output == replay(True) == replay(False)
            and last.calls[0] == second.calls[499]
            and len(last.calls) == 489
            and not last.updates,
            "Recovery failed to preserve evidence",
        )
        folder = root / "evidence"
        rt.patch.original.publishable(folder, output)
        rt.cell(req["id"], (inventory, roster, cards), NEW, published=False, folder=folder, policy=policy)
        receipt = json.loads(output["RESULT.json"])
        history = json.loads(output["RECOVERY.json"])
        balances = rt.account.snapshot(cap)
        check(
            D(balances["jobs"][0][1]) == D(req["training"]["train_upper_usd"]) + 3
            and all(D(h) == D("1.5") * D(p) for _, h, p in balances["jobs"][1:]),
            "Incorrect cell or interruption hold multiplier",
        )
        check(
            len(balances["jobs"]) == 3
            and D(balances["reserved_usd"]) == 0
            and D(balances["uncached_completed_and_t0_usd"]) - base
            == D(receipt["total_including_interruptions_uncached_upper_usd"]),
            "Failed SQLite reconciliation",
        )
        check(
            D(receipt["sampling_uncached_upper_usd"]) > 3
            and bool(receipt["admission"]["extensions"])
            and D(balances["available_usd"]) >= 0
            and history["count"] == 2,
            "No simulated increase or unaccounted overrun",
        )
        return dict(
            simulated_cap=str(cap),
            simulated_initial_paid=str(base),
            additional_holds=len(receipt["admission"]["extensions"]),
            evaluation_usd=receipt["sampling_uncached_upper_usd"],
            request=req["id"],
            training_steps=receipt["steps"],
            no_network=True,
            provider_calls=0,
            replies="synthetic",
            registered_questions=len(cards),
            offline_replay=True,
            failed_handshake_unchanged=True,
            successful_recoveries=history["count"],
            reissued=1,
            retained=511,
            new_after_recovery=488,
            checkpoints_evaluated_during_training=0,
            simulated_reservations=[h for _, h, _ in balances["jobs"]],
            simulated_debits=[p for _, _, p in balances["jobs"]],
            simulated_usd=balances["uncached_completed_and_t0_usd"],
        )


if __name__ == "__main__":
    with redirect_stdout(StringIO()):
        report = run()
    print(json.dumps(report, sort_keys=True))
