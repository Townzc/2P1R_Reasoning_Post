"""Owner-approved Addendum 17 revision 2. Only run and recover can use a paid client."""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from operations.p012 import a11_addendum17_v2_analysis as analysis
from operations.p012 import a11_addendum17_v2_ledger as book
from operations.p012 import a11_addendum17_v2_plan as p
from operations.p012 import a11_addendum17_v2_runtime as run
from operations.p012 import a11_addendum17_v2_transport as sdk
from operations.p012.a11_addendum17_v2_state import State, safe_error

check = p.check
CODE = [
    Path("operations/p012/a11_addendum17_v2" + s + ".py")
    for s in (
        "",
        "_plan",
        "_ledger",
        "_state",
        "_transport",
        "_runtime",
        "_analysis",
        "_rehearsal",
    )
] + [Path("tests/test_p012_a11_addendum17_v2.py")]
EXTRA = ("README.md", "CPU_TESTS.json", "REHEARSAL.json")
BASIS = ("WIDTHS.json", "ORDER.json")


def packet(source=None):
    """Rebuild only from public files. The first rendering of the widths is private."""
    source = source or p.PACKET
    files = {key: (source / key).read_bytes() for key in BASIS}
    for n in p.ORDER:
        p.layout(n, files["WIDTHS.json"], files["ORDER.json"])
    files.update(
        {
            k: p.rel.encode(v)
            for k, v in {
                "REQUESTS.json": [p.request(n) for n in p.ORDER],
                "DATA.json": p.g.data()["gsm8k"],
                "RULES.json": p.owner_rules(),
                "INTERRUPTION.json": p.math_record(),
                "PREDICTIONS.json": analysis.predictions(),
            }.items()
        }
    )
    return p.c.freeze(
        files,
        CODE
        + list(p.EVIDENCE)
        + p.v1.CODE
        + [p.g.PACKET / "BINDINGS.json", p.g.PACKET / "REQUESTS.json", p.g.ANALYSIS],
        base=p.BASE,
        scope=p.SCOPE,
        proposal=p.PROPOSAL,
        verdict=p.VERDICT,
    )


def verify(rev):
    files = packet()
    p.c.verify_files(p.PACKET, files)
    p.c.anchored(p.SCOPE, p.EVIDENCE)
    p.c.anchored(rev, [*CODE, *(p.PACKET / k for k in (*files, *EXTRA))])
    p.c.git("merge-base", "--is-ancestor", p.SCOPE, rev)
    p.v1.verify(p.BASE)
    p.g.baseline()
    expected = p.c.digest(files["BINDINGS.json"])
    tests = p.c.read(p.PACKET / "CPU_TESTS.json")
    offline = p.c.read(p.PACKET / "REHEARSAL.json")
    check(
        tests["registration_sha256"] == offline["registration_sha256"] == expected
        and tests["passed"] is True
        and tests["total"] > 0
        and tests["failed"] == tests["skipped"] == 0
        and offline["offline"] is True
        and offline["analysis_replayed"] is True
        and offline["paid_calls"] == offline["network_calls"] == 0
        and offline["updates"] == 1152
        and offline["answers"] == 2638
        and offline["replayed"] == list(p.ORDER)
        and offline["held_after_usd"] == "0"
        and offline["math_marker_count"] == 1,
        "Missing or stale verification",
    )
    return dict(revision=rev, order=p.ORDER, cap_usd=str(p.CAP), review=p.VERDICT)


def progress(**kw):
    print(
        json.dumps(
            dict(time=p.ledger.now().isoformat(timespec="seconds"), **kw),
            allow_nan=False,
        ),
        flush=True,
    )


def trace_replay(db, layout):
    """Recheck each interrupted session against its immutable export and event prefix."""
    n = layout.req["run_id"]
    s = State(layout)
    for (raw,) in db.execute(
        "SELECT data FROM local.log WHERE name=? ORDER BY i", (n,)
    ):
        e = json.loads(raw)["event"]
        if e["kind"] == "connect" and s.tries:
            proof = e["proof"]
            path = p.HERE / "traces" / n / (proof["trace_sha256"] + ".bin")
            check(
                not path.is_symlink()
                and sdk.verify_interruption(path.read_bytes(), s) == proof,
                "Interruption proof differs",
            )
        s.apply(e)


def finish(db, layout, gate, data, *, write=False):
    j = book.Journal(db, layout, gate)
    check(j.state.complete, "Missing completion receipts")
    trace_replay(db, layout)
    check(write or j.sealed, "Unsettled journal")
    files, result = run.release(j, data, j.closed or p.ledger.now().isoformat())
    j.seal(result)
    if write:
        p.t8.old.safe(p.OUT / j.name, files)
    p.c.verify_files(p.OUT / j.name, files)
    return files, result


def public(db, n, rev, proof):
    """Require independent replay and exact remote blobs before a dependent launch."""
    layout = p.layout(n)
    gate = p.gate(layout.req, rev, proof)
    folder = p.OUT / n
    files, result = finish(db, layout, gate, sdk.Data(layout))
    check({x.name for x in folder.iterdir()} == set(files), "Unregistered public files")
    p.c.published(
        folder / "RESULT.json", [folder / x for x in files if x != "RESULT.json"]
    )
    return result


def previous(db, n, rev, proof):
    if n == p.ORDER[0]:
        return None
    check(n == p.ORDER[1], "Wrong next request")
    return public(db, p.ORDER[0], rev, proof)


def admit(db, req, gate, prev, prior, reading, action, now, quote):
    n = req["run_id"]
    check(
        n in p.ORDER and action in ("run", "recover") and now < p.a.DEADLINE,
        "No paid admission",
    )
    check(
        quote["rates"][p.a.M4] == p.PRICES
        and quote["day"] == now.strftime("%Y%m%d")
        and quote["url"] == p.ledger.URL,
        "Changed prices",
    )
    check(
        not (p.OUT / n).exists()
        and not (p.g.OUT / n).exists()
        and not (p.a.RUNS / n).exists(),
        "Previously started or published job",
    )
    if action == "run":
        book.new_header(db, gate, req, prev, reading, quote, now, prior)
    else:
        row = db.execute(
            "SELECT header,result FROM a17v2 WHERE name=?", (n,)
        ).fetchone()
        check(
            row
            and row[1] is None
            and json.loads(row[0])["prior_result"]
            == (p.fingerprint(prior) if prior else None),
            "Attempt missing, settled or predecessor changed",
        )


def diagnostic(db, n, rev, proof):
    layout = p.layout(n)
    j = book.Journal(db, layout, p.gate(layout.req, rev, proof))
    check(not j.sealed and not j.state.complete, "Use the completed result")
    result = dict(
        run_id=n,
        status="paused",
        gate=j.header["gate"],
        journal_sha256=j.tip,
        hold_usd=str(j.cover),
        scientific_outcome=None,
        **j.state.report(),
    )
    name = j.tip + ".json"
    p.t8.old.safe(p.OUT / "interruptions" / n, {name: p.rel.encode(result)})
    return dict(
        run_id=n,
        receipt=name,
        attempts=len(j.state.tries),
        answers=len(j.state.answers),
        steps=j.state.step,
        blocked=j.state.blocked or any(x["stop"] for x in j.state.overlap(True)),
        upper_usd=str(j.state.cost()),
    )


def process(db, action, n, rev, proof):
    check(n in p.ORDER, "Unknown job")
    layout = p.layout(n)
    req = layout.req
    gate = p.gate(req, rev, proof)
    if action == "public":
        return public(db, n, rev, proof)
    if action == "diagnostic":
        return diagnostic(db, n, rev, proof)
    prior = previous(db, n, rev, proof)
    data = sdk.Data(layout)
    if action in ("run", "recover"):
        prev = p.math_source()
        check(bool(os.environ.get("TINKER_API_KEY")), "Missing service credential")
        quote = p.ledger.price_record()
        reading = p.c.read(p.HERE / "credit" / (n + ".json"))
        p.c.refresh()
        check(p.review(rev) == proof, "Approval changed")
        with p.t6.reviewed.serial():
            admit(db, req, gate, prev, prior, reading, action, p.ledger.now(), quote)
            j = book.Journal(db, layout, gate)
            trace_replay(db, layout)
            j.enable(reading, p.ledger.now())
        progress(
            phase="authorized",
            name=n,
            attempt=len(j.state.tries),
            held_usd=str(j.cover),
        )
        run.execute(j, sdk.Transport(layout, data), progress)
    else:
        check(action in ("finish", "replay"), "Unknown command")
    _, result = finish(db, layout, gate, data, write=action != "replay")
    return result


def main(action, rev=None, name=None):
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    if action == "packet":
        files = packet(p.HERE)
        p.t8.old.safe(p.PACKET, files)
        return dict(registration_sha256=p.c.digest(files["BINDINGS.json"]))
    if action == "verify":
        return verify(rev)
    check(
        action
        in ("run", "recover", "replay", "finish", "analyze", "public", "diagnostic"),
        "Invalid mode",
    )
    if action in ("run", "recover"):
        p.c.refresh()
    verify(rev)
    proof = p.review(rev)
    check(
        not any(
            x.is_symlink()
            for x in (
                p.HERE,
                *p.HERE.parents,
                p.HERE / "journal.sqlite",
                p.g.HERE / "serial.lock",
            )
        ),
        "Linked private storage",
    )
    p.HERE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (p.g.HERE / "serial.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        writable = action in ("run", "recover", "finish")
        path = p.ledger.ROOT / "admissions.sqlite"
        private = p.HERE / "journal.sqlite"
        check(path.is_file() and not path.is_symlink(), "No original budget ledger")
        mode = "rw" if writable else "ro"
        with closing(
            sqlite3.connect(
                path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=60
            )
        ) as db:
            if writable:
                book.schema(db, private)
            else:
                db.execute(
                    "ATTACH DATABASE ? AS local",
                    (private.resolve().as_uri() + "?mode=ro",),
                )
                db.execute("PRAGMA query_only=ON")
            if action == "analyze":
                receipts = {k: public(db, k, rev, proof) for k in p.ORDER}
                result = analysis.compare(p.OUT, receipts)
                p.t8.old.safe(
                    p.OUT / "analysis",
                    {
                        "ANALYSIS.json": p.rel.encode(result),
                        "README.md": analysis.document(result),
                    },
                )
                return result
            return process(db, action, name, rev, proof)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "action",
        choices=(
            "packet",
            "verify",
            "run",
            "recover",
            "finish",
            "replay",
            "public",
            "analyze",
            "diagnostic",
        ),
    )
    cli.add_argument("--revision")
    cli.add_argument("--name", choices=p.ORDER)
    args = cli.parse_args()
    try:
        print(json.dumps(main(args.action, args.revision, args.name), allow_nan=False))
    except BaseException as exc:
        progress(phase="stopped", **safe_error(exc))
        raise SystemExit(1) from None
