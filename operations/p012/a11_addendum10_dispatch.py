"""Local single-card handoff. Run 'watch' from the repo root with C1_SSH set.

'check' does only offline CPU checks. The two host RPCs require the C1 root.
No power commands. The local publisher may wrap pub.release in a shared lock.
"""
from __future__ import annotations

import base64
import fcntl
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
import time
from zipfile import ZipFile

from operations.p012 import (a11_addendum9_publish as pub, a11_addendum10_queue as q,
                              a11_addendum10_budget as budget)
from operations.p012.a11_addendum9_evidence import encode, require, sha
from operations.p012.a11_addendum10_queue import tr, ev

TARGET = "2f087bf449b8df74b1822b4b87e29d2460efd248"
BINDINGS = "0b7592e6de407137b803177aa14d976ba59aa87000420a8bf2226530efb90d47"
BASE = tr.REPORT / "amendment11_addendum10_results_v1"
HERE = Path(".local/p012_20261111/a11/addendum10")
STATE = q.ROOT / "dispatch"
MODULE = "operations.p012.a11_addendum10_dispatch"
AUDIT = "refs/heads/claude/audit"
VERDICT = r"audit/claude/[^/]+/VERDICT_ADDENDUM10\.json"


def check(host=False):
    packet = q.REVIEW / "BINDINGS.json"
    require(q.sha256_file(packet) == BINDINGS, "Packet C bindings changed")
    bindings = tr.read(packet)
    for section in ("source_sha256", "input_sha256"):
        for path, digest in bindings[section].items():
            require(q.sha256_file(Path(path)) == digest, "Packet C drift at " + path)
    cpu = tr.read(q.REVIEW / "CPU_TESTS.json")
    require(cpu["cpu_passed"] == 44 and cpu["failed"] == cpu["skipped"] == 0
            and q.simulate() == tr.read(q.REVIEW / "FLOW_CHECKS.json"), "CPU replay failed")
    if host:
        require(Path.cwd().resolve() == (q.ROOT.parent / "code").resolve()
                and q.execution_commit() == TARGET, "Unexpected deployment")
        for request in q.run.requests():
            q.run.stage_inputs(q.ROOT, request)
            for phase in (["test"] if request["block"] == "S1" else ["test", "validation"]):
                _, name, _, digest = q.run.endpoint(request, phase)
                require(q.sha256_file(q.ROOT.parent / "data" / request["task"] / name) == digest,
                        "Endpoint file changed")
    return dict(bindings_sha256=BINDINGS, dispatcher_sha256=q.sha256_file(Path(__file__)))


def accepted(approval):
    return (approval.get("target_commit") == TARGET and approval.get("verdict") == "accepted"
            and bool(re.fullmatch(VERDICT, approval.get("path", "")))
            and bool(re.fullmatch("[0-9a-f]{40}", approval.get("tip", "")))
            and bool(re.fullmatch("[0-9a-f]{64}", approval.get("sha256", ""))))


def audit():
    # Inspect the latest change to this filename, including deletion or rejection.
    # Never search backwards for an older acceptance of our target.
    ref = "refs/remotes/origin/claude/audit"
    pub.git("fetch", "--quiet", "origin", AUDIT + ":" + ref)
    tip = pub.git("rev-parse", ref)
    require(pub.git("ls-remote", "origin", AUDIT).split()[0] == tip, "Stale audit branch")
    revision = pub.git("log", "-1", "--format=%H", tip, "--", "audit/claude/*/VERDICT_ADDENDUM10.json")
    if not revision:
        return {}
    changed = pub.git("diff-tree", "--root", "-m", "--no-commit-id", "--no-renames",
                      "--name-only", "-r", revision).splitlines()
    paths = {p for p in changed if re.fullmatch(VERDICT, p)}
    if len(paths) != 1:
        return {}
    path, = paths
    if pub.git("ls-tree", "-r", "--name-only", tip, "--", path) != path:
        return {}
    raw = sp.check_output(["git", "cat-file", "blob", tip + ":" + path])
    verdict = json.loads(raw)
    return dict(tip=tip, path=path, sha256=sha(raw), target_commit=verdict.get("target_commit"),
                verdict=verdict.get("verdict"))


def boundary(block, ledger, previous=None, s1_rows=None):
    require(block in budget.ORDER and (previous is None) == (block == "S1"), "Out-of-order admission")
    require(ledger["revision"] == budget.REVISION and ledger["protocol"] == budget.PROTOCOL
            and all(ledger["by_block"][b]["timings"] > 0 for b in ("C1", "note1"))
            and all(ledger["by_block"][b]["timings"] == 0 for b in
                    budget.ORDER[budget.ORDER.index(block):]), "Incomplete or overlapping ledger")
    if block == "S2":
        require(len(s1_rows) == 12 and previous["admit"] and previous["next_block"] == "S1"
                and ledger["by_block"]["S1"]["timings"] >= 24, "S1 unfinished")
    gate = q.block_gate(block, s1_rows)
    decision = budget.admission(block, ledger["used_seconds"], previous["cancelled"] if previous else (),
                                () if gate["run"] else (block,))
    return dict(block=block, ledger_sha256=sha(encode(ledger)), gate=gate, admission=decision)


def finished():
    last = (q.ROOT.parent / "events.jsonl").read_bytes().splitlines()[-1]
    require(json.loads(last)["event"] == "finished" and not (q.ROOT.parent / "REVIEW_HOLD").exists(),
            "C1 or review still open")


def state_file(block, key):
    require(block in budget.ORDER, "Invalid block")
    return STATE / f"{block}_{key}.json"


def snapshot(block):
    start = state_file(block, "START")
    if not start.exists():
        finished()
        return dict(status="ready", ledger=budget.ledger(q.ROOT.parent))
    ticket = tr.read(start)
    ready = sorted(p.stem for p in (q.ROOT / "completed").glob("*.json")
                   if p.stem.startswith("a11_a10_" + block.lower() + "_"))
    item = dict(ticket=ticket, completed=ready)
    for key in ("DONE", "FAILED"):
        path = state_file(block, key)
        if path.is_file():
            # A receipt and DONE may appear between glob and status read.
            if key == "DONE":
                item["completed"] = [r["run_id"] for r in tr.read(path)["result"]["rows"]]
            return dict(item, status=key.lower(), **tr.read(path))
    pid = tr.read(state_file(block, "PID"))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return dict(item, status="failed", error="worker disappeared")
    return dict(item, status="running")


def start(ticket):
    """Host only. The child inherits the locked descriptor, independent of SSH."""
    block = ticket["block"]
    launch = state_file(block, "START")
    require(accepted(ticket["audit"]) and ticket["checks"] == check(host=True), "Unapproved launch")
    with q.gate.lock():
        finished()
        q.gate.admit(10)
        ev.directory(q.ROOT, "dispatch", create=True)
        require(not launch.exists(), "Block already launched")
        previous = rows = None
        if block == "S2":
            prior = tr.read(state_file("S1", "DONE"))
            previous = tr.read(state_file("S1", "START"))["admission"]
            rows = prior["result"]["rows"]
        ledger = budget.ledger(q.ROOT.parent)
        expected = boundary(block, ledger, previous, rows)
        require(all(ticket[k] == v for k, v in expected.items()) and expected["admission"]["admit"],
                "Admission no longer valid")
        ev.publish(state_file(block, "BEFORE"), encode(ledger))
        with (STATE / (block + ".log")).open("xb") as log:
            pid = os.fork()
            if pid:
                ev.publish(state_file(block, "PID"), encode(pid))
                ev.publish(launch, encode(ticket))
                return dict(pid=pid)
            # The queue owns this lock until exit. Do not inherit SSH streams.
            try:
                os.setsid()
                with open(os.devnull, "rb") as null:
                    os.dup2(null.fileno(), 0)
                for fd in (1, 2):
                    os.dup2(log.fileno(), fd)
                for _ in range(100):
                    if launch.is_file():
                        break
                    time.sleep(0.05)
                require(tr.read(launch) == ticket, "Launch marker mismatch")
                result = q.run_block(block, q.HostBackend(), s1_rows=rows)
                require(len(result["rows"]) == (12 if block == "S1" else 27), "Incomplete block")
                ev.publish(state_file(block, "DONE"),
                           encode(dict(result=result, ledger=budget.ledger(q.ROOT.parent))))
            except BaseException as error:
                import traceback
                traceback.print_exc()
                failure = dict(error=type(error).__name__, ledger=budget.ledger(q.ROOT.parent, strict=False))
                ev.publish(state_file(block, "FAILED"), encode(failure))
                os._exit(1)
            os._exit(0)


def rpc(*args, module=MODULE):
    cmd = ["env", "P012_CODE_COMMIT=" + TARGET, q.gate.PY["train"], "-uB", "-m", module, *args]
    return json.loads(pub.remote("cd code && " + shlex.join(cmd)))


def release(files, subject):
    require(not BASE.is_symlink() and files and all(BASE in path.parents and path.resolve().is_relative_to(BASE.resolve())
                          and not path.is_symlink() for path in files), "Outside results directory")
    old = pub.BASE
    try:
        pub.BASE = BASE
        return pub.release(files, subject)
    finally:
        pub.BASE = old


def collect(name):
    req = q.registration(name)
    signal = pub.json_remote(f"a10/completed/{name}.json")
    require(signal["code_commit"] == TARGET and signal["name"] == name and
            signal["block"] == req["block"], "Wrong endpoint")
    zip_path = BASE / "evidence" / (name + ".zip")
    data = zip_path.read_bytes() if zip_path.exists() else pub.remote(f"cat a10/archive/{name}.zip")
    row = q.verify_packet(data, signal)
    with ZipFile(BytesIO(data)) as z:
        shards = [r for r in json.loads(z.read("training/CHECKPOINT_FILES.json"))
                  if ev.SHARD.fullmatch(r["path"])]
    row_path = BASE / "rows" / (name + ".json")
    marker = HERE / "published" / (name + ".json")
    receipt = BASE / "retirements" / marker.name
    files = [pub.store(zip_path, data), pub.store(row_path, encode(row)),
             pub.store(BASE / "bindings" / marker.name, encode(signal))]
    subject = "Record verified Addendum 10 retirement for " + name
    if receipt.exists():  # Retry only a pending receipt push, never a different prior commit.
        saved = tr.read(HERE / "ack" / marker.name)
        head = saved["commit"]
        tip = pub.git("ls-remote", "origin", pub.BRANCH).split()[0]
        require(pub.git("merge-base", head, tip) == head, "Unpublished retirement proof")
    else:
        head = release(files, "Publish exploratory Addendum 10 evidence for " + name)
        head = pub.git("log", "-1", "--format=%H", head, "--", zip_path)
    proof = ev.verify_public(Path("."), head, str(zip_path), str(row_path), signal)
    pub.store(HERE / "ack" / marker.name, encode(proof))
    ack = (pub.json_remote(f"a10/receipts/{name}.json") if receipt.exists() else
           rpc("retire", name, head, proof["zip_sha256"], proof["row_sha256"], module=q.__name__))
    require(all(ack[k] == v for k, v in proof.items()) and ack["model"] == req["model"]
            and all(ack[k] == signal[k] for k in ("training_manifest_sha256", "checkpoint_manifest_sha256",
                                                  "run", "block"))
            and ack["shards"] == shards and ack["retired_bytes"] == sum(x["bytes"] for x in shards)
            and not ev.SENSITIVE.search(encode(ack)), "Retirement mismatch")
    revision = release([pub.store(receipt, encode(ack))], subject)
    pub.store(marker, encode(dict(evidence=head, retirement=revision)))
    pub.log("A10 published", name, head)


def notify(message):
    HERE.mkdir(parents=True, exist_ok=True)
    with (HERE / "ACTION.md").open("a") as f:
        print("-", pub.stamp(), message, file=f)
    pub.log(message)
    if sys.platform == "darwin":
        script = 'on run argv\ndisplay notification (item 1 of argv) with title "P012 A800"\nend run'
        sp.run(["osascript", "-e", script, message], check=False)


def reported(block, result, ledger):
    """Compare every local validated row and all wall times to the host block."""
    expected = {r["run_id"] for r in q.run.requests() if r["block"] == block}
    rows = result["rows"]
    require(result["block"] == block and len(rows) == len(expected)
            and {r["run_id"] for r in rows} == expected, "Missing fits")
    seconds = []
    for row in rows:
        key = row["run_id"] + ".json"
        sig = tr.read(BASE / "bindings" / key)
        require((HERE / "published" / key).exists() and sig["code_commit"] == TARGET
                and tr.read(BASE / "rows" / key) == row and sig["row_sha256"] == sha(encode(row)),
                "Host and published rows differ")
        seconds.append(sig["gpu_seconds"])
    require(math.isclose(math.fsum(seconds), float(ledger["by_block"][block]["seconds"]), abs_tol=1e-6),
            "Ledger omits or duplicates an attempt")


def summarize(block, rows, result, ledger, ticket, next_decision=None):
    target = BASE / "analysis" / block
    report = q.analysis.analyze(rows)
    run = dict(ticket=ticket, decisions=result["decisions"], retries=result["retries"],
               ledger_sha256=sha(encode(ledger)), next_decision=next_decision)
    items = {"ANALYSIS.json": q.analysis.encode(report), "BLOCK.json": encode(run),
             "LEDGER.json": encode(ledger)}
    require(not any(ev.SENSITIVE.search(raw) for raw in items.values()), "Sensitive block archive")
    release([pub.store(target / key, data) for key, data in items.items()],
            "Publish exploratory Addendum 10 results through " + block)


def _watch():
    checks = check()
    while True:
        event = json.loads(pub.remote("tail -n 1 events.jsonl"))["event"]
        if event == "finished":
            break
        require(event != "stopped", "C1 stopped before finishing")
        time.sleep(10)
    previous, rows, pending = None, [], None
    for block in budget.ORDER:
        state = rpc("snapshot", block)
        if state["status"] == "ready":
            ledger = state["ledger"]
            pub.store(HERE / (block + "_BEFORE.json"), encode(ledger))
            if block == "S1":
                b = ledger["by_block"]
                notify(f"C1 完成，用时 {b['C1']['hours']:.4f} 卡时。附注 1 用时 {b['note1']['hours']:.4f} 卡时。累计 {ledger['used_hours']:.4f} 卡时。")
            decision = boundary(block, ledger, previous, rows)
            approval = audit() if decision["admission"]["admit"] else {}
            ticket = dict(decision, checks=checks, audit=approval)
            if not decision["admission"]["admit"] or not accepted(approval):
                reason = "未达 S2 门槛" if not decision["gate"]["run"] else (
                    "预算不足" if not decision["admission"]["admit"] else "未取得指定版本的最新通过结论")
                notify(f"{block} {reason}，已无可运行任务。请负责人立即关机。")
                pub.store(HERE / ("STOP_" + sha(encode(ticket)) + ".json"), encode(ticket))
                if pending:
                    summarize(*pending, next_decision=decision)
                return
            pub.store(HERE / (block + "_START.json"), encode(ticket))
            rpc("start", base64.urlsafe_b64encode(encode(ticket)).decode())
            state = rpc("snapshot", block)
        ticket = tr.read(HERE / (block + "_START.json"))
        require(accepted(ticket["audit"]) and ticket["checks"] == checks, "Unknown worker approval")
        if pending:
            summarize(*pending, next_decision=boundary(block, tr.read(HERE / (block + "_BEFORE.json")),
                                                       previous, rows))
        while True:
            require(state["ticket"] == ticket, "Unexpected worker")
            for name in state["completed"]:
                require(q.registration(name)["block"] == block, "Wrong completion")
                if not (HERE / "published" / (name + ".json")).exists():
                    collect(name)
            if state["status"] == "done":
                break
            if state["status"] == "failed":
                pub.store(HERE / (block + "_FAILED.json"), encode(state))
                raise RuntimeError("Block halted, inspect private failure ledger")
            require(state["status"] == "running", "Unexpected scheduler state")
            time.sleep(10)
            state = rpc("snapshot", block)
        result, ledger = state["result"], state["ledger"]
        reported(block, result, ledger)
        pub.store(HERE / (block + "_DONE.json"), encode(state))
        rows.extend(result["rows"])
        previous = ticket["admission"]
        pending = (block, rows.copy(), result, ledger, ticket)
        end = " 已无可运行任务，请负责人立即关机。" if block == "S2" else ""
        notify(f"{block} 完成，用时 {ledger['by_block'][block]['hours']:.4f} 卡时，累计 {ledger['used_hours']:.4f} 卡时。{end}")
    summarize(*pending)


def watch():
    os.umask(0o077)
    HERE.mkdir(parents=True, exist_ok=True)
    with (HERE / "dispatcher.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for attempt in range(4):
            try:
                return _watch()
            except (sp.CalledProcessError, ConnectionError, TimeoutError):
                if attempt == 3:
                    notify("调度连接或发布失败，请立即检查队列。若无任务运行，请负责人关机。")
                    raise
                time.sleep(5)
            except Exception as error:
                notify(f"调度中止（{type(error).__name__}）。请立即检查队列，若无任务运行，请负责人关机。")
                raise


if __name__ == "__main__":
    os.umask(0o077)
    args = sys.argv[1:]
    if args == ["watch"]:
        watch()
    elif args == ["check"]:
        print(json.dumps(check()))
    elif len(args) == 2 and args[0] == "snapshot":
        print(json.dumps(snapshot(args[1])))
    elif len(args) == 2 and args[0] == "start":
        print(json.dumps(start(json.loads(base64.urlsafe_b64decode(args[1])))))
    else:
        raise SystemExit("Expected watch, check, snapshot BLOCK or start TICKET")
