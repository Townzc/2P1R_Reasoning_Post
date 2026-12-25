"""Verify the completed T0 journal offline and stage exactly four review files."""
from contextlib import closing
from datetime import datetime
from decimal import Decimal
import fcntl
import json
from pathlib import Path
import re
import sqlite3

from operations.p012 import a11_addendum9_publish as pub, a11_note1_t0_live as live
from operations.p012.a11_addendum9_evidence import require, sha, SENSITIVE

BASE = live.students.REPORT / "amendment11_addendum9_t0_v1"
LIVE_SHA = "dc5481619e0e2ea70c6cd949254f43f743f7fe4f6b5f6cea20ca83c9beea2e9a"
FILES = ("long.jsonl", "concise.jsonl", "REPORT.json")
PRIVATE = re.compile(rb'\.local/|Bearer [^ ]{10,}|"(?:path|api[_-]?key|password|token_ids|'
                     rb'prompt_token_ids|secret|access_token|session_id|credential|authorization)"\s*:', re.I)


def read(path):
    require(path.is_file() and not path.is_symlink(), "Missing or linked T0 artifact")
    return path.read_bytes()


def ledger(db, receipt, report):
    state = live.totals(db)
    require(state["last_run"] and state["last_run"][1] == "complete" and not state["unresolved"]
            and state["t0_uncached_upper_usd"] == report["t0_uncached_upper_usd"]
            and db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
            and not db.execute("PRAGMA foreign_key_check").fetchall(), "Incomplete T0 journal")
    sessions = db.execute("SELECT run,utc,admission,code_sha,forecast,result FROM runs ORDER BY run").fetchall()
    require(1 <= len(sessions) <= 2 and len(sessions) == len(report["sessions"]), "Unexpected T0 runs")
    paid, wave, returned, done = Decimal(0), 0, 0, {}
    for i, (run, stamp, admission, code, forecast, result) in enumerate(sessions, 1):
        when = datetime.fromisoformat(stamp)
        doc = live.admission(json.loads(admission), when)
        require(run == i and when < live.DEADLINE and code == LIVE_SHA and
                (result == "complete" if i == len(sessions) else result in ("running", "interrupted")) and
                json.loads(forecast) == live.projection(receipt, doc, paid, done), "T0 admission mismatch")
        prices = doc["prices_per_million"]
        for w, stage, budget, labels, progress in db.execute(
                "SELECT wave,stage,budget,labels,progress FROM waves WHERE run=? ORDER BY wave", (run,)):
            wave += 1
            require(w == wave and labels and progress and stage in live.PRIOR, "Unfinished or disordered wave")
            raw, subtotal = [], Decimal(0)
            for blob, digest, maximum, cost in db.execute(
                    "SELECT raw,raw_sha,maximum,upper_usd FROM calls WHERE wave=? ORDER BY slot", (wave,)):
                require(sha(blob) == digest, "Corrupt raw record")
                record = json.loads(blob)
                n = len(record["prompt_token_ids"])
                require(Decimal(maximum) == live.t.usage_cost(n, live.t.STAGES[stage][1], prices)
                        and Decimal(cost) == live.t.usage_cost(n, len(record["token_ids"]), prices)
                        and Decimal(cost) <= Decimal(maximum), "Unverified call amount")
                raw.append(record)
                subtotal += Decimal(cost)
            prior = receipt["prefix"][stage]
            m = prior["attempts_replayed"]
            est = (prior["sampled"] * len(raw) + m - 1) // m
            expected = live.t.wave_cost(stage, raw, prices, Decimal(str(doc["charged_usd"])) + paid,
                                        doc["reserved_usd"], est)
            expected.update(t0_paid_before_usd=str(paid), forecast_output_tokens=est)
            require(expected == json.loads(budget), "Wave budget mismatch")
            paid += subtotal
            done[stage] = json.loads(progress)["new_selected"]
            returned += len(raw)
    require(returned == state["returned"] and wave == report["waves"] and
            done == {"long":live.NEW, "concise":live.NEW} and
            paid == Decimal(state["t0_uncached_upper_usd"]) <= 240, "Unreconciled T0 ledger")


def verify(db, complete, report):
    require(sha(read(Path(live.__file__))) == LIVE_SHA, "Changed T0 runner")
    receipt = live.preflight()
    ledger(db, receipt, report)
    # All files and labels must exist first. With no admission, Journal can only
    # consume stored responses. The original runner checks every frozen byte.
    sources, requests = live.source_bank(receipt)
    tokenizer, renderer, _ = live.t.teacher(live.PRIVATE)
    journal = live.Journal(db, receipt, None, None, tokenizer)
    require(live.construct(journal, sources, requests, tokenizer, renderer) == complete,
            "Full selection and student rendering replay failed")


def check_files(files, complete):
    require(set(files) == set(FILES), "Unexpected review files")
    hashes = {k:sha(files[k+".jsonl"]) for k in ("long", "concise")}
    report = json.loads(files["REPORT.json"])
    require(complete == dict(files_sha256=hashes, report_sha256=sha(files["REPORT.json"]),
            t0_uncached_upper_usd=report["t0_uncached_upper_usd"], training_admitted=False)
            and complete["training_admitted"] is False and report["files_sha256"] == hashes
            and report["teacher"] == live.t.TEACHER and report["protocol"] == live.students.PROTOCOL
            and report["rows"] == 4096 and report["reused"] == 512 and report["shared_cap_usd"] == 240
            and report["complete_concise"]["fallback_rows"] <= 26, "Invalid T0 completion binding")
    for stage, (prefix, digest) in live.students.FROZEN.items():
        body = files[stage+".jsonl"]
        require(body.startswith(live.students.checked(prefix, digest).read_bytes()) and
                len(body.splitlines()) == 4096 and report["complete_"+stage][stage+"_sha256"] == hashes[stage],
                "T0 prefix, row count or digest changed")
    require(set(report["student_tokens"]) == {live.students.M4, live.students.M8}, "Missing student")
    for audit in report["student_tokens"].values():
        for stage in ("long","concise"):
            training = audit["training"][stage]
            require(training["target_tokens"]["count"] == training["sequence_tokens"]["count"] == 4096
                    and training["all_generation_and_training_parity"] is True, "Incomplete token audit")
    return report


def readme(report):
    a, b = report["complete_long"], report["complete_concise"]
    lines = ["# Addendum 9 T0 data for independent review", "",
        "Independent review of the paired MATH files, selection rules and test exclusions is pending.",
        "Addendum 11 (27effac9a) allows T1 L and R on the frozen 512-row prefix. T1 P requires review of both files. T2 was cancelled. The historical T0 receipt retains the original USD 240 threshold. The current shared limit is USD 280.", "",
        "Both files preserve the first 512 rows byte for byte. New long answers start at candidate 571. "
        "New concise rewrites start at row 513. The offline replay used the frozen selection and scoring code.", "",
        f"Long answers qualified for 4,096 of {a['processed']:,} candidates ({a['eligible_rate']:.2%}). "
        f"Concise rewrites qualified for {b['eligible_rate']:.2%} of rows. "
        f"{b['fallback_rows']} rows retained their original long answer after four unsuccessful attempts.", "",
        "| File | SHA-256 |", "|---|---|"]
    for stage in ("long","concise"):
        lines.append(f"| [{stage}.jsonl]({stage}.jsonl) | `{report['files_sha256'][stage]}` |")
    lines += ["", "| Student | Long mean supervised tokens | Concise mean supervised tokens |", "|---|---:|---:|"]
    for model, audit in report["student_tokens"].items():
        a, b = [audit["training"][kind]["target_tokens"]["mean"] for kind in ("long","concise")]
        lines.append(f"| {model} | {a:.2f} | {b:.2f} |")
    lines += ["", f"The uncached cost bound for new T0 responses was USD {report['t0_uncached_upper_usd']}. "
              "The [report](REPORT.json) includes both replay summaries and full student token distributions.",
              "", f"The T0 runner had SHA-256 `{LIVE_SHA}`. The reviewed packet was `{live.REVIEWED}`.", ""]
    return "\n".join(lines).encode()


def prepare():
    """Stage only after all source, accounting, replay and disclosure checks pass."""
    root = live.WORK
    require(not root.is_symlink() and not (root/"release").is_symlink(), "Linked T0 directory")
    complete = json.loads(read(root/"COMPLETE.json"))
    with (root/"writer.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        files = {name:read(root/"release"/name) for name in FILES}
        report = check_files(files, complete)
        db_path = root/"journal.sqlite"
        require(db_path.is_file() and not db_path.is_symlink() and
                sha(read(root/"concise_requests.jsonl")) == report["complete_long"]["requests_sha256"],
                "Missing journal or changed rewrite requests")
        with closing(sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            verify(db, complete, report)
        require(all(read(root/"release"/name) == body for name, body in files.items()), "T0 bytes changed")
        files["README.md"] = readme(report)
        require(all(not SENSITIVE.search(b) and not PRIVATE.search(b) for b in files.values()),
                "Private material in T0 release")
        require(not BASE.is_absolute() and not any(p.is_symlink() for p in (BASE,*BASE.parents)),
                "Unsafe public destination")
        for name, body in files.items():
            path = BASE/name
            require(not path.is_symlink() and (not path.exists() or read(path) == body), "Existing public file differs")
        return [pub.store(BASE/name, body) for name, body in files.items()]
