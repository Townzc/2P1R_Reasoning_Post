"""T0 only. Run check --admission FILE, then run --admission FILE.

The admission is a same-day snapshot of prices and *other* Addendum 9 charges
and reservations. The journal accounts for this run separately. Only run can
open a service session. status reads the journal. replay rebuilds the review
files offline. All outputs stay private until the operator stages release/.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack, closing
import datetime as dt
from decimal import Decimal
import fcntl
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from experiments.p012 import a11_addendum9_t0 as t, a11_addendum9_t12 as students

PRIVATE = students.PRIVATE
BANK = PRIVATE / "a11/addendum9/t0"
WORK = BANK.with_name("t0_live")
VERDICT = "36f8c56cfc46acee0d1c3e04748445e2227b0bea:audit/claude/20261225a/VERDICT_ADDENDUM9_T.json"
VERDICT_SHA = "51bb68272e8c81ae62567c7113bf2aac7e4cbc0704aa8beab4f5d1a2f32d6a4c"
REVIEWED = "322530b920dafd1dacf8fce74f4a214431a2033d"
CHECKS = students.REVIEW / "T0_CHECKS.json"
CHECKS_SHA = "2a8879803efdfaee615aaf1708e8fc8ae09c369edb8b73922a86f8f5be2ada4a"
PACIFIC = ZoneInfo("America/Los_Angeles")
DEADLINE = dt.datetime(2027, 1, 4, tzinfo=PACIFIC)
NEW = t.TARGET - t.PREFIX
PRIOR = {"long": t.PRIOR_QUESTIONS, "concise": t.PREFIX}


class Stop(Exception):
    """Only controlled messages can reach the console or audit log."""


def require(test, reason):
    if not test:
        raise Stop(reason)


def now():
    return dt.datetime.now(dt.timezone.utc)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def freeze(path, blob):
    """Never change a file from an earlier freeze, including after a crash."""
    if path.exists():
        require(path.read_bytes() == blob, "Frozen output changed")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)


def preflight():
    verdict = subprocess.check_output(["git", "show", VERDICT], stderr=subprocess.DEVNULL)
    require(t.digest(verdict) == VERDICT_SHA and json.loads(verdict)["verdict"] == "accepted",
            "T0 approval missing")
    for name in ("a11_addendum9_t0", "a11_addendum9_t12", "a11_addendum9_data", "a11_grid_data",
                 "a6_length_data", "a7_concise_data", "evaluation", "tinker_lora", "data_pool"):
        path = Path("experiments/p012") / (name + ".py")
        reviewed = subprocess.check_output(["git", "show", f"{REVIEWED}:{path}"], stderr=subprocess.DEVNULL)
        require(path.read_bytes() == reviewed, "Reviewed source changed")
    receipt = t.data.read(t.data.checked(CHECKS, CHECKS_SHA))
    for name, pin in receipt["private_sha256"].items():
        t.data.checked(BANK / name, pin)
    for path, pin in {**t.PINS, t.TEMPLATE: t.a7.TEMPLATE_SHA256}.items():
        t.data.checked(path, pin)
    for package, expected in {**students.VERSIONS, **receipt["versions"]}.items():
        require(version(package) == expected, "Tinker environment drift")
    students.paired_inputs()
    students.asset8()
    students.prior_asset()
    return receipt


def admission(doc, when):
    fields = {"verified_at_utc", "teacher", "prices_per_million", "charged_usd", "reserved_usd",
              "price_source_sha256", "ledger_source_sha256"}
    require(set(doc) == fields and doc["teacher"] == t.TEACHER, "Wrong teacher or admission fields")
    stamp = dt.datetime.fromisoformat(doc["verified_at_utc"].replace("Z", "+00:00"))
    require(stamp.utcoffset() == dt.timedelta(0) and stamp <= when
            and stamp.astimezone(PACIFIC).date() == when.astimezone(PACIFIC).date(),
            "Check current Pacific day prices and ledger")
    for k in ("price_source_sha256", "ledger_source_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", doc[k]), "Missing price or ledger evidence digest")
    prices = doc["prices_per_million"]
    require(set(prices) == {"prefill", "sample"}, "Expected both uncached USD rates per million")
    t.usage_cost(1, 1, prices)
    for k in ("charged_usd", "reserved_usd"):
        n = Decimal(str(doc[k]))
        require(n.is_finite() and n >= 0, "Invalid external ledger")
    return doc


def projection(receipt, doc, paid, done):
    forecast = sum(t.usage_cost(p["prefill"], p["sampled"], doc["prices_per_million"])
                   * (NEW - done.get(stage, 0)) / t.PREFIX for stage, p in receipt["prefix"].items())
    charged = Decimal(str(doc["charged_usd"])) + paid
    reserved = Decimal(str(doc["reserved_usd"]))
    require(charged + reserved <= 240, "Shared ledger exceeds USD 240")
    upper = t.admit(charged, reserved, forecast) if forecast else charged + reserved
    return {"projected_remaining_usd": str(forecast), "ledger_plus_forecast_x1_5_usd": str(upper),
            "t0_uncached_upper_usd": str(paid), "shared_cap_usd": 240}


def db_setup(db):
    db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS runs(
          run INTEGER PRIMARY KEY, utc TEXT, admission TEXT, code_sha TEXT, forecast TEXT,
          result TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS waves(
          wave INTEGER PRIMARY KEY, stage TEXT, run INTEGER REFERENCES runs, utc TEXT,
          requests_sha TEXT, budget TEXT, labels TEXT, progress TEXT);
        CREATE TABLE IF NOT EXISTS calls(
          wave INTEGER REFERENCES waves, slot INTEGER, stage TEXT, n INTEGER, attempt INTEGER,
          maximum TEXT NOT NULL, raw BLOB, raw_sha TEXT, upper_usd TEXT, utc TEXT,
          PRIMARY KEY(wave,slot), UNIQUE(stage,n,attempt));
    """)


def totals(db):
    paid, reserved, returned, missing = Decimal(0), Decimal(0), 0, 0
    for maximum, cost in db.execute("SELECT maximum,upper_usd FROM calls"):
        if cost is None:
            missing += 1
            reserved += Decimal(maximum)
        else:
            returned += 1
            paid += Decimal(cost)
    progress = {s: json.loads(p) for s, p in db.execute(
        "SELECT stage,progress FROM waves WHERE progress IS NOT NULL ORDER BY wave")}
    last = db.execute("SELECT run,result,reason FROM runs ORDER BY run DESC LIMIT 1").fetchone()
    return dict(returned=returned, unresolved=missing, t0_uncached_upper_usd=str(paid),
                unresolved_maximum_usd=str(reserved), progress=progress, last_run=last)


def status():
    path = WORK / "journal.sqlite"
    if not path.exists():
        return {"state": "not started"}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        return totals(db)


def sdk_sample(sdk, sampler, tokenizer, req, attempt):
    cfg = req["attempts"][attempt-1]
    params = sdk.SamplingParams(max_tokens=cfg["max_tokens"], temperature=cfg["temperature"],
                                top_p=cfg["top_p"], top_k=cfg["top_k"], seed=cfg["sampling_seed"],
                                stop=[248046])
    prompt = sdk.ModelInput.from_ints(req["prompt_token_ids"])
    result = sampler.sample(prompt, num_samples=cfg["num_samples"], sampling_params=params).result()
    seq, = result.sequences
    return {**{k: v for k, v in req.items() if k != "attempts"}, **cfg,
            "text": tokenizer.decode(seq.tokens, skip_special_tokens=False),
            "token_ids": seq.tokens, "finish_reason": seq.stop_reason, "sequence_id": seq.sequence_id,
            "prompt_cache_hit_tokens": result.prompt_cache_hit_tokens}


def connect(stack, tokenizer):
    import tinker
    service = stack.enter_context(tinker.ServiceClient(display_name="p012-a11-addendum9-t0"))
    sampler = service.create_sampling_client(base_model=t.TEACHER).result()
    return lambda req, attempt: sdk_sample(tinker, sampler, tokenizer, req, attempt)


class Journal:
    """Commit an intent before dispatch. Unresolved calls stay reserved and block resubmission."""

    def __init__(self, db, receipt, doc, stack, tokenizer):
        self.db, self.receipt, self.doc = db, receipt, doc
        self.stack, self.tokenizer = stack, tokenizer
        state = totals(db)
        require(not state["unresolved"], "Unresolved paid calls. Reconcile before any recovery")
        self.paid = Decimal(state["t0_uncached_upper_usd"])
        self.old, self.wave = db.execute("SELECT count(*) FROM waves").fetchone()[0], 0
        self.run = self.sample = self.pool = None

    def start(self, done):
        require(self.doc is not None, "Offline replay needs more responses")
        admission(self.doc, now())
        require(now() < DEADLINE, "New T0 launches closed")
        last = self.db.execute("SELECT run,result FROM runs ORDER BY run DESC LIMIT 1").fetchone()
        require(not last or (last[0] == 1 and last[1] in ("interrupted", "running")),
                "Scientific stop, completed run or infrastructure retry exhausted")
        forecast = projection(self.receipt, self.doc, self.paid, done)
        with self.db:
            self.run = self.db.execute("INSERT INTO runs(utc,admission,code_sha,result,forecast) "
                "VALUES(?,?,?,'running',?)", (now().isoformat(), encode(self.doc),
                t.sha256_file(Path(__file__)), encode(forecast))).lastrowid
        self.sample = connect(self.stack, self.tokenizer)
        self.pool = self.stack.enter_context(ThreadPoolExecutor(max_workers=16))

    def finish(self, state, reason):
        if self.run is not None:
            with self.db:
                self.db.execute("UPDATE runs SET result=?,reason=? WHERE run=?", (state, reason, self.run))

    def dispatch(self, stage, requests, attempt, digest, done):
        if self.run is None:
            self.start(done)
        p = self.receipt["prefix"][stage]
        prices = self.doc["prices_per_million"]
        estimate = (p["sampled"] * len(requests) + p["attempts_replayed"] - 1) // p["attempts_replayed"]
        charged = Decimal(str(self.doc["charged_usd"])) + self.paid
        budget = t.wave_cost(stage, requests, prices, charged, self.doc["reserved_usd"], estimate)
        budget.update(t0_paid_before_usd=str(self.paid), forecast_output_tokens=estimate)
        key, maximum, _ = t.STAGES[stage]
        with self.db:
            self.db.execute("INSERT INTO waves VALUES(?,?,?,?,?,?,NULL,NULL)",
                (self.wave, stage, self.run, now().isoformat(), digest, encode(budget)))
            for slot, req in enumerate(requests):
                amount = t.usage_cost(len(req["prompt_token_ids"]), maximum, prices)
                self.db.execute("INSERT INTO calls(wave,slot,stage,n,attempt,maximum) VALUES(?,?,?,?,?,?)",
                    (self.wave, slot, stage, req["attempts"][attempt-1][key], attempt, str(amount)))
        futures = {self.pool.submit(self.sample, r, attempt): i for i, r in enumerate(requests)}
        failed = []
        for future in as_completed(futures):
            slot = futures[future]
            try:
                record = future.result()
                blob = t.serialize([record])
                cost = t.usage_cost(len(requests[slot]["prompt_token_ids"]), len(record["token_ids"]), prices)
            except Exception:
                failed.append(slot)
                continue
            with self.db:
                self.db.execute("UPDATE calls SET raw=?,raw_sha=?,upper_usd=?,utc=? WHERE wave=? AND slot=?",
                    (blob, t.digest(blob), str(cost), now().isoformat(), self.wave, slot))
            self.paid += cost
        require(not failed, "Incomplete SDK wave. All returned calls saved. Missing calls remain reserved")

    def responses(self, stage, requests, attempt, done):
        self.wave += 1
        digest = t.digest(t.serialize(requests))
        if self.wave > self.old:
            self.dispatch(stage, requests, attempt, digest, done)
        # Read back the entire wave, even on its first execution, before eligibility.
        row = self.db.execute("SELECT stage,requests_sha,admission FROM waves JOIN runs USING(run) "
                              "WHERE wave=?", (self.wave,)).fetchone()
        require(row and row[:2] == (stage, digest), "Saved wave order or prompt mismatch")
        prices = json.loads(row[2])["prices_per_million"]
        saved = self.db.execute("SELECT n,attempt,raw,raw_sha,upper_usd FROM calls "
                                "WHERE wave=? ORDER BY slot", (self.wave,)).fetchall()
        require(len(saved) == len(requests), "Incomplete journal wave")
        records = []
        for req, (n, a, blob, sha, cost) in zip(requests, saved, strict=True):
            require(blob and t.digest(blob) == sha and a == attempt, "Raw journal hash or attempt drift")
            r = json.loads(blob)
            cfg = t.parameters(stage, n, a)
            require(cfg == req["attempts"][a-1] and all(r[k] == v for k, v in cfg.items())
                    and r["id"] == req["id"] and r["prompt_token_ids"] == req["prompt_token_ids"]
                    and Decimal(cost) == t.usage_cost(len(r["prompt_token_ids"]), len(r["token_ids"]), prices),
                    "Saved call or cost disagrees with request")
            records.append(r)
        return records

    def label(self, labels, progress):
        values = encode(labels), encode(progress)
        old = self.db.execute("SELECT labels,progress FROM waves WHERE wave=?", (self.wave,)).fetchone()
        if old[0] is not None:
            require(old == values, "Eligibility replay diverged")
        else:
            with self.db:
                self.db.execute("UPDATE waves SET labels=?,progress=? WHERE wave=?", (*values, self.wave))
            print(encode(dict(wave=self.wave, **progress, t0_uncached_upper_usd=str(self.paid))), flush=True)

    def records(self, stage):
        result = []
        for blob, sha in self.db.execute("SELECT raw,raw_sha FROM calls WHERE stage=? ORDER BY wave,slot", (stage,)):
            require(t.digest(blob) == sha, "Raw replay hash changed")
            result.append(json.loads(blob))
        return result

    def usage(self, stage, raw):
        """Keep per-session rates if a resumed run crosses a price change."""
        prices = self.db.execute("SELECT admission FROM waves JOIN runs USING(run) "
                                 "WHERE stage=? ORDER BY wave LIMIT 1", (stage,)).fetchone()
        rates = json.loads(prices[0])["prices_per_million"]
        costs = self.db.execute("SELECT upper_usd FROM calls WHERE stage=?", (stage,))
        summary = t.usage(raw, rates)
        summary["uncached_upper_usd"] = str(sum(Decimal(row[0]) for row in costs))
        summary["prompt_cache_hit_tokens"] = sum(r["prompt_cache_hit_tokens"] for r in raw)
        return rates, summary


def generate(journal, stage, sources, requests, tokenizer, renderer):
    """Keep source order even when different attempts complete out of order."""
    key, limit, _ = t.STAGES[stage]
    require(len(sources) == len(requests), "Incomplete source or request bank")
    for i, (source, req) in enumerate(zip(sources, requests, strict=True), PRIOR[stage]+1):
        require(req["id"] == source["parent_id"] and 0 < len(req["prompt_token_ids"]) <= 8192 - limit
                and req["attempts"] == [t.parameters(stage, i, a) for a in range(1, 5)],
                "Request bank violates the frozen schedule")
    selected, fallback, cursor = [], [], 0
    while len(selected) < NEW:
        require(cursor < len(sources), "Insufficient eligible rows. Preserve the thresholds")
        end = min(len(sources), cursor + min(16, NEW - len(selected)))
        pending, accepted = list(range(cursor, end)), {}
        for attempt in range(1, 5):
            if not pending:
                break
            done = {stage: len(selected) + len(accepted)}
            if stage == "concise":
                done["long"] = NEW
            records = journal.responses(stage, [requests[i] for i in pending], attempt, done)
            labels, failed = [], []
            for i, record in zip(pending, records, strict=True):
                row = t.chosen_row(stage, sources[i], requests[i], record, tokenizer, renderer)
                labels.append(dict(n=record[key], attempt=attempt, eligible=row is not None,
                                   raw_sha256=t.digest(t.serialize([record]))))
                if row is None:
                    failed.append(i)
                else:
                    accepted[i] = row
            if stage == "concise" and attempt == 4:
                for i in failed:
                    fallback.append(PRIOR[stage] + i + 1)
                    accepted[i] = dict(sources[i])
            pending = failed
            journal.label(labels, dict(stage=stage, new_selected=len(selected)+len(accepted),
                          processed=PRIOR[stage] + (end if not pending or attempt == 4 else cursor),
                          attempt=attempt, fallback_rows=len(fallback)))
            require(not t.a7.fallback_limit_exceeded(len(fallback)),
                    "More than 26 concise fallbacks. Stop and report")
        selected.extend(accepted[i] for i in sorted(accepted))
        cursor = end
    return selected, fallback


def source_bank(receipt):
    pins = receipt["private_sha256"]
    rows = t.verified_rows(BANK / "sources.jsonl", pins["sources.jsonl"])
    reqs = t.verified_rows(BANK / "long_requests.jsonl", pins["long_requests.jsonl"])
    order = PRIVATE / "c6_frozen_v1/math/PARENT_ORDER.json"
    ids = t.order_ids(t.data.read(t.data.checked(order, receipt["sources"]["order_sha256"])))
    require(ids == [r["parent_id"] for r in rows], "Eligible parent order changed")
    t.check_exclusion(rows, t.verified_rows(*students.MATH[5000]))
    return rows[t.PRIOR_QUESTIONS:], reqs


def construct(journal, sources, reqs, tokenizer, renderer):
    receipt = journal.receipt
    online, _ = generate(journal, "long", sources, reqs, tokenizer, renderer)
    raw = journal.records("long")
    prices, usage = journal.usage("long", raw)
    long, rewrites, ls = t.complete_long(BANK, receipt, raw, tokenizer, renderer, prices)
    require(t.serialize(online) == t.serialize(long[t.PREFIX:]), "Long replay differs from online selections")
    ls.update(new_usage=usage, new_raw_sha256=t.digest(t.serialize(raw)))
    del raw, online
    freeze(WORK / "concise_requests.jsonl", t.serialize(rewrites))
    rewrites = t.verified_rows(WORK / "concise_requests.jsonl", ls["requests_sha256"])
    online, fallback = generate(journal, "concise", long[t.PREFIX:], rewrites, tokenizer, renderer)
    require(journal.wave >= journal.old, "Surplus journal waves")
    raw = journal.records("concise")
    prices, usage = journal.usage("concise", raw)
    concise, cs = t.complete_concise(long, rewrites, ls, raw, tokenizer, renderer, prices)
    require(t.serialize(online) == t.serialize(concise[t.PREFIX:]) and cs["fallback_rows"] == len(fallback),
            "Concise replay differs from online selections")
    attempts = receipt["prefix"]["concise"]["attempts_replayed"] + len(raw)
    cs.update(new_usage=usage, new_raw_sha256=t.digest(t.serialize(raw)), fallback_positions=fallback,
              eligible_rate=(t.TARGET - len(fallback))/t.TARGET,
              attempts_eligible_rate=(t.TARGET - len(fallback))/attempts)
    del raw, online
    require(sum(Decimal(s["new_usage"]["uncached_upper_usd"]) for s in (ls, cs)) == journal.paid,
            "T0 ledger replay mismatch")
    release = WORK / "release"
    release.mkdir(exist_ok=True)
    hashes = {"long": ls["long_sha256"], "concise": cs["concise_sha256"]}
    for stage, rows in (("long", long), ("concise", concise)):
        freeze(release / f"{stage}.jsonl", t.serialize(rows))
    paired = students.paired_inputs(release, hashes)
    audits = {model: students.rendering_audit(model, asset, paired) for model, asset in (
        (students.M4, students.prior_asset()), (students.M8, students.asset8()))}
    sessions = [dict(run=r, utc=utc, admission=json.loads(adm), code_sha256=code, forecast=json.loads(fc))
                for r, utc, adm, code, fc in journal.db.execute(
                    "SELECT run,utc,admission,code_sha,forecast FROM runs ORDER BY run")]
    report = dict(protocol=receipt["protocol"], reviewed_commit=REVIEWED, verdict_sha256=VERDICT_SHA,
        request_checks_sha256=CHECKS_SHA, teacher=t.TEACHER, rows=t.TARGET, reused=t.PREFIX,
        files_sha256=hashes, complete_long=ls, complete_concise=cs, student_tokens=audits,
        sessions=sessions, waves=journal.wave, t0_uncached_upper_usd=str(journal.paid),
        shared_cap_usd=240, review_status="Await independent T0 data review before T1 or T2 training")
    freeze(release / "REPORT.json", (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode())
    complete = dict(files_sha256=hashes, report_sha256=t.sha256_file(release / "REPORT.json"),
                    t0_uncached_upper_usd=str(journal.paid), training_admitted=False)
    freeze(WORK / "COMPLETE.json", t.serialize([complete]))
    return complete


def execute(receipt, doc):
    if doc is None:
        require((WORK / "journal.sqlite").is_file(), "No journal to replay")
    WORK.mkdir(mode=0o700, exist_ok=True)
    with (WORK / "writer.lock").open("a") as lock, closing(sqlite3.connect(WORK / "journal.sqlite")) as db:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        db_setup(db)
        sources, reqs = source_bank(receipt)
        tokenizer, renderer, _ = t.teacher(PRIVATE)
        stack = ExitStack()
        journal = Journal(db, receipt, doc, stack, tokenizer)
        try:
            with stack:
                answer = construct(journal, sources, reqs, tokenizer, renderer)
        except BaseException as exc:
            result = "interrupted" if isinstance(exc, (OSError, KeyboardInterrupt, sqlite3.OperationalError,
                                                       RuntimeError)) else "stopped"
            reason = str(exc) if isinstance(exc, Stop) else type(exc).__name__
            journal.finish(result, reason)
            raise
        journal.finish("complete", "Independent data review pending")
        return answer


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("check", "run", "status", "replay"))
    cli.add_argument("--admission", type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    if args.action == "status":
        return status()
    receipt = preflight()
    if args.action == "replay":
        return execute(receipt, None)
    if not args.admission:
        cli.error("Supply --admission FILE")
    doc = admission(t.data.read(args.admission), now())
    state = status()
    require(now() < DEADLINE, "New T0 launches closed")
    require(not state.get("unresolved"), "Unresolved calls remain reserved")
    done = {k: v["new_selected"] for k, v in state.get("progress", {}).items()}
    forecast = projection(receipt, doc, Decimal(state.get("t0_uncached_upper_usd", 0)), done)
    if args.action == "check":
        source_bank(receipt)
        return dict(teacher=t.TEACHER, verified_at_utc=doc["verified_at_utc"], state=state,
                    prices_per_million=doc["prices_per_million"], **forecast)
    return execute(receipt, doc)


if __name__ == "__main__":
    try:
        print(encode(main()), flush=True)
    except Exception as error:
        # SDK exceptions can include request bodies or private connection details.
        reason = str(error) if isinstance(error, Stop) else type(error).__name__
        raise SystemExit("T0 stopped. " + reason) from None
