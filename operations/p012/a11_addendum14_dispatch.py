"""A14 local and host dispatch. No S2 entry. No power commands."""

from __future__ import annotations

import base64
import fcntl
import json
import os
import re
import shlex
import subprocess as sp
import sys
import time
import traceback
from contextlib import contextmanager
from pathlib import Path

from operations.p012 import a11_addendum10_dispatch as d
from operations.p012 import a11_addendum14 as b
from operations.p012 import a11_addendum14_budget as budget
from operations.p012 import a11_addendum14_evidence as evidence
from operations.p012 import a11_addendum14_queue as queue
from operations.p012.a11_addendum10_dispatch import clock, pub
from operations.p012.a11_addendum14 import c, encode, ev, gate, require, sha, tr

MODULE = "operations.p012.a11_addendum14_dispatch"
HERE = pub.HERE / "a14"


def state_file(block, kind):
    require(
        block in budget.ORDER and kind in ("START", "BEFORE", "DONE", "PID", "FAILED", "LOG"),
        "Unexpected block or state",
    )
    if block == "S1":
        return d.state_file("S1", kind)
    return b.STATE / ("B_" + kind + ".json")


def prior(block):
    if block == "B":
        d.finished()
        return None, clock.boundary_clock(tr.ROOT, "C1")
    require(block == "S1", "S2 cancelled")
    result = tr.read(state_file("B", "DONE"))
    require(
        len(result["result"]["completed"]) == 30
        and not result["result"]["failures"]
        and not queue.pending(),
        "GSM8K B unfinished",
    )
    return tr.read(state_file("B", "START"))["admission"], result["ledger"]["uptime"]


def snapshot(block):
    start = state_file(block, "START")
    if not start.exists():
        previous, timer = prior(block)
        raw = budget.ledger()
        return dict(
            status="ready", ledger=raw, uptime=timer, decision=budget.boundary(block, raw, previous)
        )
    ticket = tr.read(start)
    folder = b.ROOT if block == "B" else d.q.ROOT
    prefix = "a11_a14_" if block == "B" else "a11_a10_s1_"
    pid = tr.read(state_file(block, "PID"))
    active = d.worker_alive(pid)
    ready = sorted(p.stem for p in (folder / "completed").glob(prefix + "*.json"))
    for status in ("DONE", "FAILED"):
        path = state_file(block, status)
        if path.is_file():
            return dict(status=status.lower(), ticket=ticket, completed=ready, **tr.read(path))
    return dict(status="running" if active else "failed", ticket=ticket, completed=ready)


def check_audit(ticket, release):
    a = ticket["audit"]
    require(
        a["target_commit"] == release
        and a["verdict"] == "accepted"
        and re.fullmatch(r"audit/claude/[0-9a-z]+/VERDICT_ADDENDUM14\.json", a["path"])
        and re.fullmatch("[a-f0-9]{40}", a["revision"]),
        "Missing exact B review",
    )
    body = base64.b64decode(ticket["verdict_blob"], validate=True)
    require(sha(body) == a["sha256"], "Wrong verdict bytes")
    c.check_verdict(json.loads(body), release)
    if ticket["block"] == "S1":
        require(
            d.accepted(ticket["s1_audit"]) and ticket["s1_checks"] == d.check() and d.TARGET == b.S1,
            "S1 checks failed",
        )


def worker(ticket, log, previous_clock):
    block = ticket["block"]
    try:
        os.setsid()
        with open(os.devnull, "rb") as null:
            os.dup2(null.fileno(), 0)
        for fd in (1, 2):
            os.dup2(log.fileno(), fd)
        for _ in range(200):
            if state_file(block, "START").is_file():
                break
            time.sleep(0.05)
        require(tr.read(state_file(block, "START")) == ticket, "Launch receipt mismatch")
        if block == "B":
            result = queue.run()
        else:
            require(block == "S1" and not d.state_file("S2", "START").exists(), "Only S1 can follow B")
            os.chdir(tr.ROOT / "code")
            os.environ["P012_CODE_COMMIT"] = b.S1
            require(d.check(host=True) == ticket["s1_checks"], "Packet C source mismatch")
            result = d.q.run_block("S1", d.q.HostBackend())
            require(len(result["rows"]) == 12, "Incomplete S1")
        ev.publish(
            state_file(block, "DONE"), encode(dict(result=result, ledger=budget.timed(previous_clock)))
        )
    except BaseException as error:
        traceback.print_exc()
        try:
            ev.publish(
                state_file(block, "FAILED"),
                encode(dict(error=type(error).__name__, ledger=budget.ledger(strict=False))),
            )
        finally:
            os._exit(1)
    os._exit(0)


def start(ticket):
    release = tr.execution_commit()
    block = ticket["block"]
    require(
        block in budget.ORDER and ticket["checks"] == b.check_host(release),
        "Unregistered block or revision",
    )
    check_audit(ticket, release)
    with gate.lock():
        d.finished()
        gate.admit(10)
        previous, timer = prior(block)
        require(
            not timer["deferred"]
            and not state_file(block, "START").exists()
            and not d.state_file("S2", "START").exists(),
            "Duplicate or deferred work",
        )
        ledger = budget.ledger()
        expected = budget.boundary(block, ledger, previous)
        require(
            all(ticket[k] == v for k, v in expected.items()) and ticket["admission"]["admit"],
            "Block admission changed",
        )
        if block == "B":
            queue.devices()
            require(not b.ROOT.exists() or not any(b.ROOT.iterdir()), "Existing B work")
        else:
            ev.directory(d.q.ROOT, "dispatch", create=True)
        ev.publish(state_file(block, "BEFORE"), encode(ledger))
        with (b.STATE / (block + ".log")).open("xb") as log:
            pid = os.fork()
            if not pid:
                worker(ticket, log, timer)
            ev.publish(state_file(block, "PID"), encode(pid))
            ev.publish(state_file(block, "START"), encode(ticket))
            return dict(pid=pid)


def remote(cmd):
    ssh = shlex.split(os.environ["C1_SSH"])
    return sp.check_output(
        [*ssh, "cd " + pub.HOST + " && " + cmd],
        stdin=sp.DEVNULL,
        stderr=sp.DEVNULL,
        timeout=600 if "/archive/" in cmd else 180,
    )


def rpc(release, action, *args):
    command = [
        "env",
        "P012_CODE_COMMIT=" + c.full(release),
        gate.PY["train"],
        "-uB",
        "-m",
        MODULE,
        action,
        *args,
    ]
    return json.loads(pub.remote("cd a14/code && " + shlex.join(command)))


def audit(release, decision, checks):
    c.refresh()
    proof = c.approval(14, release)
    body = c.git("cat-file", "blob", proof["revision"] + ":" + proof["path"])
    item = dict(
        **decision,
        checks=checks,
        audit=dict(proof, target_commit=release, verdict="accepted"),
        verdict_blob=base64.b64encode(body).decode(),
    )
    if decision["block"] == "S1":
        item.update(s1_audit=d.audit(), s1_checks=d.check())
    check_audit(item, release)
    return item


def launch(ticket):
    release = ticket["checks"]["release"]

    def start_or_adopt():
        state = rpc(release, "snapshot", ticket["block"])
        if state["status"] == "ready":
            rpc(release, "start", base64.urlsafe_b64encode(encode(ticket)).decode())
            return rpc(release, "snapshot", ticket["block"])
        return state

    return d.retry(start_or_adopt)


@contextmanager
def connections():
    original = pub.release

    def protected(files, subject):
        with (pub.HERE / "release.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return original(files, subject)

    with b.replace(pub, "remote", remote), b.replace(pub, "release", protected):
        yield


def release(files, subject):
    with b.replace(d, "BASE", b.OUT):
        return d.release(files, subject)


def collect(name, ticket):
    ev.safe_name(name)
    require(name.startswith("a11_a14_"), "Unknown evidence")
    code = ticket["checks"]["release"]
    root = shlex.quote(str(b.ROOT))
    signal = pub.json_remote(f"{root}/completed/{name}.json")
    require(signal["name"] == name, "Mismatched ready signal")
    archive = b.OUT / "evidence" / (name + ".zip")
    data = ev.blob(archive) if archive.is_file() else pub.remote(f"cat {root}/archive/{name}.zip")
    record = evidence.verify(data, signal, code, sha(encode(ticket)), pub.HERE / "data")
    blob = encode(record["row"])
    require(sha(blob) == signal["row_sha256"], "Noncanonical score row")
    row = b.OUT / "rows" / (name + ".json")
    proof = b.OUT / "bindings" / row.name
    summary = b.OUT / "measurements" / row.name
    retired = b.OUT / "retirements" / row.name
    receipts = HERE / "published" / row.name
    files = [
        pub.store(archive, data),
        pub.store(row, blob),
        pub.store(proof, encode(signal)),
        pub.store(summary, encode(record)),
    ]
    if not retired.is_file():
        head = release(files, "Publish additional GSM8K evidence with M1 for " + name)
        head = pub.git("log", "-1", "--format=%H", head, "--", archive)
    else:
        head = tr.read(HERE / "ack" / row.name)["commit"]
    actual = pub.git("ls-remote", "origin", pub.BRANCH).split()[0]
    require(pub.git("merge-base", head, actual) == head, "Unpublished evidence")
    check = ev.verify_public(Path("."), head, str(archive), str(row), signal)
    c.anchored(head, [proof, summary])
    pub.store(HERE / "ack" / row.name, encode(check))
    ack = rpc(code, "retire", name, head, check["zip_sha256"], check["row_sha256"])
    require(
        all(ack[k] == v for k, v in check.items())
        and all(
            ack[k] == signal[k] for k in ("run", "checkpoint_manifest_sha256", "training_manifest_sha256")
        )
        and {p["path"]: p["sha256"] for p in ack["shards"]} == record["shards"]
        and ack["retired_bytes"] == sum(x["bytes"] for x in ack["shards"])
        and not ev.SENSITIVE.search(encode(ack)),
        "Unbound retirement",
    )
    tail = release([pub.store(retired, encode(ack))], "Verify additional GSM8K retirement for " + name)
    pub.store(receipts, encode(dict(evidence=head, retirement=tail)))
    pub.log("A14 published", name, head)


def report_b(state):
    result, ledger, ticket = state["result"], state["ledger"], state["ticket"]
    require(
        result["block"] == "B"
        and len(result["completed"]) == len(set(result["completed"])) == 30
        and not result["failures"]
        and ledger["by_block"]["B"]["timings"] >= 72
        and not ledger["by_block"]["S2"]["timings"],
        "Incomplete B result",
    )
    rows = []
    for name in result["completed"]:
        file = name + ".json"
        sig = tr.read(b.OUT / "bindings" / file)
        row = tr.read(b.OUT / "rows" / file)
        record = tr.read(b.OUT / "measurements" / file)
        receipt = tr.read(b.OUT / "retirements" / file)
        require(
            tr.read(HERE / "published" / file)["evidence"] == receipt["commit"]
            and record["row"] == row
            and sig["row_sha256"] == sha(encode(row))
            and sig["admission_sha256"] == sha(encode(ticket))
            and sig["code_commit"] == ticket["checks"]["release"],
            "Host and published rows differ",
        )
        rows.append(row)
    return rows


def summarize_b(state, next_ticket):
    from operations.p012 import a11_addendum14_analysis as analysis

    rows = report_b(state)
    ledger = state["ledger"]
    items = analysis.analyze(rows, ledger)
    items.update(
        {
            "LEDGER.json": encode(ledger),
            "BLOCK.json": encode(
                dict(
                    ticket=state["ticket"],
                    result=state["result"],
                    next_admission=next_ticket["admission"],
                )
            ),
        }
    )
    require(not any(ev.SENSITIVE.search(x) for x in items.values()), "Sensitive A14 summary")
    release(
        [pub.store(b.OUT / "analysis" / k, v) for k, v in items.items()],
        "Report GSM8K expansion and the frozen MATH predictions pending independent review",
    )


def summarize_s1(state):
    rendered = d.reporting.render

    def current(*args, **kwargs):
        files = rendered(*args, **kwargs)
        files["README.md"] = files["README.md"].replace(
            b"All S1 and S2 analyses await independent review of each run.",
            b"The S1 analysis awaits independent review of each run. Addendum 14 cancelled S2.",
        )
        return files

    with b.replace(d.reporting, "render", current):
        result = state["result"]
        d.summarize("S1", result["rows"], result, state["ledger"], state["ticket"])


def watch(revision):
    checks = b.verify(revision)
    require(checks == d.retry(rpc, revision, "check"), "Deployment differs from the submission")
    d.wait_for_c1()
    pending = None
    for block in budget.ORDER:
        state = d.retry(rpc, revision, "snapshot", block)
        if state["status"] == "ready":
            ledger, timer = state["ledger"], state["uptime"]
            if block == "B":
                v = ledger["by_block"]
                d.notify(
                    f"C1 和附注 1 已完成，分别用时 {v['C1']['hours']:.4f}、{v['note1']['hours']:.4f} 卡时，累计 {ledger['used_hours']:.4f} 卡时。"
                    + clock.summary(timer)
                )
            decision = budget.boundary(block, ledger, pending["ticket"]["admission"] if pending else None)
            require(
                decision == state["decision"] and not timer["deferred"], "Boundary mismatch or pending M1"
            )
            pub.store(HERE / (block + "_BEFORE.json"), encode(ledger))
            if not decision["admission"]["admit"]:
                pub.store(HERE / (block + "_STOP.json"), encode(decision))
                d.notify(block + " 超过卡时上限，已无可运行任务，请负责人立即关机。")
                if pending:
                    summarize_b(pending, decision)
                return
            ticket = d.retry(audit, revision, decision, checks)
            state = launch(ticket)
        item = state["ticket"]
        check_audit(item, revision)
        require(
            item["checks"] == checks and item["block"] == block and item["admission"]["admit"],
            "Unknown adopted worker",
        )
        pub.store(HERE / (block + "_START.json"), encode(item))
        if block == "S1":
            pub.store(d.HERE / "S1_START.json", encode(item))
            pub.store(d.HERE / "S1_BEFORE.json", ev.blob(HERE / "S1_BEFORE.json"))
        while True:
            require(state["ticket"] == item, "Worker changed")
            for name in state["completed"]:
                if block == "B":
                    if not (HERE / "published" / (name + ".json")).exists():
                        d.retry(collect, name, item)
                else:
                    require(d.q.registration(name)["block"] == "S1", "Unexpected S2 job")
                    if not (d.HERE / "published" / (name + ".json")).exists():
                        d.retry(d.collect, name, publishing=True)
            if state["status"] == "done":
                break
            if state["status"] == "failed":
                pub.store(HERE / (block + "_FAILED.json"), encode(state))
                raise RuntimeError("Host stopped. Keep all pending evidence.")
            require(state["status"] == "running", "Unexpected host state")
            time.sleep(4)
            state = d.retry(rpc, revision, "snapshot", block)
        pub.store(HERE / (block + "_DONE.json"), encode(state))
        if block == "B":
            report_b(state)
            pending = state
            d.notify(budget.report(state["ledger"], block))
        else:
            d.notify(budget.report(state["ledger"], block) + "已无可运行任务，请负责人立即关机。")
            d.reported("S1", state["result"], state["ledger"])
            pub.store(d.HERE / "S1_DONE.json", encode(state))
            summarize_b(pending, item)
            summarize_s1(state)


def entry(args):
    action, *values = args
    if action == "math":
        from operations.p012 import a11_addendum14_analysis as analysis

        (rev,) = values
        b.verify(rev)
        source = {
            m: c.published(b.C1 / "analysis" / ("math_" + m) / "ANALYSIS.json") for m in tr.FAMILIES
        }
        result = analysis.math_panel()
        out = b.OUT / "analysis" / "MATH_N.json"
        pub.store(out, encode(dict(release=rev, original=source, review="pending", **result)))
        return dict(decisions=result["decisions"], mae=result["mae_pp"])
    if action in ("watch", "verify"):
        (rev,) = values
        if action == "verify":
            return b.verify(rev)
        HERE.mkdir(parents=True, exist_ok=True)
        with (d.HERE / "dispatcher.lock").open("a+") as lock, connections():
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                watch(rev)
            except Exception:
                d.notify("补充 14 调度需要核对。检查任务和回执，若已无可运行任务请立即关机。")
                raise
        return dict(complete=True)
    require(Path.cwd().resolve() == (b.STATE / "code").resolve(), "Use the isolated deployment")
    if action == "check":
        queue.devices(check_idle=False)
        return b.check_host(tr.execution_commit())
    if action == "snapshot":
        return snapshot(*values)
    if action == "start":
        (encoded,) = values
        return start(json.loads(base64.urlsafe_b64decode(encoded)))
    if action == "retire":
        return evidence.retire(*values)
    raise ValueError("Unknown action")


if __name__ == "__main__":
    os.umask(0o077)
    print(json.dumps(entry(sys.argv[1:]), allow_nan=False))
