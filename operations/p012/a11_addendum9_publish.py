"""Local C1 evidence collector. Use only the assigned branch and a pre-authenticated SSH socket."""
from __future__ import annotations
import datetime as dt
import fcntl
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shlex
import subprocess as sp
import time
from zipfile import ZipFile

from experiments.p012 import a11_addendum9 as tr
from operations.p012 import a11_addendum9_analysis as analysis
from operations.p012 import a11_addendum9_evidence as ev

BRANCH = "refs/heads/codex/icml-acl-2027"
HERE = Path(".local/p012_20261111/a11/addendum9")
BASE = tr.REPORT / "amendment11_addendum9_results_v1"
SCIENCE = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
REVIEW = {"A":"e9d6b8951","B":SCIENCE,"T":"322530b92"}
HOST = "/p012/a9"


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def git(*args):
    return sp.check_output(["git", *map(str,args)]).decode().strip()


def remote(cmd):
    return sp.check_output([*shlex.split(os.environ["C1_SSH"]), "cd " + HOST + " && " + cmd],
                           stdin=sp.DEVNULL, stderr=sp.DEVNULL)


def json_remote(path):
    return json.loads(remote("cat " + shlex.quote(path)))


def log(*args):
    print(stamp(), *args, flush=True)


def release(files, summary):
    """No unrelated paths, no automatic merge or force push."""
    ev.require(git("symbolic-ref","HEAD")==BRANCH, "Branch changed")
    ev.require(all(BASE in p.parents and p.is_file() and not p.is_symlink() for p in files), "Unexpected paths")
    prev = git("ls-remote","origin",BRANCH).split()[0]
    head = git("rev-parse","HEAD")
    if prev != head:
        ev.require(git("rev-parse","HEAD^")==prev and git("log","-1","--format=%s")==summary and
                   set(git("diff","--name-only",prev,head).splitlines()) <= set(map(str,files)), "Unpublished changes")
    else:
        git("add","-f","--",*files)
        if git("diff","--cached","--name-only","--",*files):
            git("diff","--cached","--check","--",*files)
            git("commit","--only","-m",summary,"--",*files)
            head = git("rev-parse","HEAD")
    if prev != head:
        git("push","origin",head+":"+BRANCH)
    ev.require(git("ls-remote","origin",BRANCH).split()[0]==head, "Unconfirmed release")
    for p in files:
        ev.require(git("rev-parse",head+":"+str(p)) == git("hash-object",p), "Published blob mismatch")
    return head


def store(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        ev.require(path.read_bytes()==raw, "Immutable record differs")
    else:
        ev.publish(path,raw)
    return path


def publish_endpoint(name):
    ev.safe_name(name)
    signal = json_remote(f"completed/{name}.json")
    ev.require(signal["name"]==name and signal["code_commit"]==SCIENCE and
               signal["protocol"] == tr.PROTOCOL and signal["row_file"] in ("row.json","baseline.json"),
               "Wrong endpoint source")
    archive = BASE/"evidence"/(name+".zip")
    data = archive.read_bytes() if archive.exists() else remote(f"cat archive/{name}.zip")
    ev.check_zip(data, signal)
    with ZipFile(BytesIO(data)) as z:
        for p in z.namelist():
            ev.require(not ev.SENSITIVE.search(z.read(p)), "Privacy filter rejected publication")
        row = z.read(signal["row_file"])
        req = json.loads(z.read("REQUEST.json"))
        src = ev.identity(req, name, signal["run"])
    ev.require(ev.sha(row)==signal["row_sha256"], "Score mismatch")
    dest = BASE/"rows"/(src or name)
    if src:
        dest /= str(req["epoch"])
    row_path = dest/signal["row_file"]
    files = [store(archive,data), store(row_path,row), store(BASE/"bindings"/(name+".json"),ev.encode(signal))]
    h = release(files, "Publish C1 evidence pending review for "+name)
    h = git("log","-1","--format=%H",h,"--",archive)
    proof = ev.verify_public(Path("."),h,str(archive),str(row_path),signal)
    if src:
        key = BASE/"retirements"/(name+".json")
        # Preserve the first verified release revision across network interruptions.
        local = HERE/"ack"/(name+".json")
        if not local.exists():
            store(local,ev.encode(proof))
        saved = tr.read(local)
        ev.require(git("merge-base",saved["commit"],h)==saved["commit"], "ACK lost ancestry")
        proof = ev.verify_public(Path("."),saved["commit"],str(archive),str(row_path),signal)
        ev.require(proof==saved, "Mismatched ACK")
        cmd = ["/root/p012-a11-envs/train/bin/python", "-B", "-m",
                "operations.p012.a11_addendum9_evidence", "retire", name, proof["commit"],
                proof["zip_sha256"], proof["row_sha256"]]
        receipt = json.loads(remote("cd code && " + shlex.join(cmd)))
        ev.require(all(receipt[k]==v for k,v in proof.items()) and
                   receipt["checkpoint_manifest_sha256"]==signal["checkpoint_manifest_sha256"], "Receipt mismatch")
        release([store(key,ev.encode(receipt))],"Record verified C1 weight retirement for "+name)
    store(HERE/"published"/(name+".json"),ev.encode(dict(name=name,evidence_commit=h)))
    log("published",name,h)


def audit():
    git("fetch","--quiet","origin","claude/audit")
    ref = "origin/claude/audit"
    verdicts = []
    for path in git("ls-tree","-r","--name-only",ref,"audit/claude").splitlines():
        match = re.fullmatch(r"audit/claude/[^/]+/VERDICT_ADDENDUM9_([ABT])\.json",path,re.I)
        if not match:
            continue
        v = json.loads(git("show",ref+":"+path))
        packet = match[1].upper()
        if v["target_commit"] != git("rev-parse",REVIEW[packet]):
            continue
        verdicts.append(dict(path=path,verdict=v["verdict"],target_commit=v["target_commit"]))
        if packet in ("A","B") and v["verdict"]=="changes_required":
            remote("touch HOLD")
            log("review hold",path)
    (HERE/"audit.latest.json").write_bytes(ev.encode(dict(time=stamp(),tip=git("rev-parse",ref),verdicts=verdicts)))


def decisions():
    dest = BASE/"decisions"
    files=[]
    for name in remote("ls -1 decisions").decode().splitlines():
        ev.require(re.fullmatch(r"(?:(?:gsm8k|math)_(?:qwen|llama)_instruct_(?:L|P|R|K8)|FIRST_FORECAST)\.json",name),
                   "Unknown decision")
        if not (dest/name).exists() or not (HERE/"reported"/name).exists():
            info=json_remote("decisions/"+name)
            if name!="FIRST_FORECAST.json":
                ev.require(info["draw"]==20261203 and tr.extension(info["task"],info["validation_correct"]) ==
                           info["extra_lr"], "Selection mismatch")
            files.append(store(dest/name,ev.encode(info)))
    if files:
        release(files,"Publish C1 validation decisions and measured forecasts")
        for p in files:
            store(HERE/"reported"/p.name,p.read_bytes())


def summarize(task=None, model=None):
    target=BASE/"analysis"/(task+"_"+model if task else "combined")
    if (HERE/"reported"/(target.name+".json")).exists():
        return
    if (target/"ANALYSIS.json").exists():
        data=tr.read(target/"ANALYSIS.json")
    else:
        data=analysis.directory(BASE/"rows",task,model)
    blocks=data["blocks"]
    lines=["# C1 results pending independent review","",
           "The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)","",
           "| Task | Student | Trained snapshots | Untuned validation | No net gain |",
           "|---|---|---:|---:|---|"]
    for t,students in blocks.items():
        for m,b in students.items():
            lines.append(f"| {t} | {m} | {len(b['all_endpoints'])} | {b['untuned_val_correct']}/500 | {b['no_net_gain']} |")
    if not task:
        lines.extend(["", "The [closeout checks](../../CLOSEOUT.json) cover training runs, raw answers, "
                      "published files, storage receipts and protected prior work."])
    paths=[store(target/"ANALYSIS.json",(json.dumps(data,indent=2,allow_nan=False)+"\n").encode()),
           store(target/"README.md",("\n".join(lines)+"\n").encode())]
    h=release(paths,"Publish pending-review C1 analysis for "+target.name)
    store(HERE/"reported"/(target.name+".json"),ev.encode({"commit":h}))


def closeout():
    from operations.p012 import a11_addendum9_closeout as replay
    from operations.p012 import a11_addendum9_reconcile as checks
    dest = BASE/"CLOSEOUT.json"
    if not dest.exists():
        verified = replay.verify_results(BASE)
        ev.require(verified["passed"] and verified["science_commit"] == SCIENCE, "Unverified grid")
        cmd = "cd code && /root/p012-a11-envs/train/bin/python -B -m operations.p012.a11_addendum9_reconcile"
        host = checks.match(BASE, json.loads(remote(cmd)))
        ev.require(verified["endpoints"] == host["host_bindings_matched"] and
                   verified["trained_snapshots"] == host["host_receipts_matched"], "Host counts differ")
        forecast = tr.read(BASE/"decisions/FIRST_FORECAST.json")
        ev.require(forecast["stop"] is False and forecast["projected_gpu_hours"] <= 60, "Budget check failed")
        # Every evidence object was checked at admission. Confirm that tracked
        # copies are still unchanged before reporting the combined inventory.
        git("diff", "--exit-code", "HEAD", "--", BASE)
        summary = dict(replay=verified, host=host, forecast=forecast, review="pending",
                       excluded_control="Original control failed the trajectory check before the first save.")
        store(dest, (json.dumps(summary, indent=2, sort_keys=True, allow_nan=False)+"\n").encode())
    release([dest], "Publish C1 closeout and protected inventory checks")


def cycle():
    completed=remote("ls -1 completed").decode().splitlines()
    for file in completed:
        name=ev.safe_name(file.removesuffix(".json"))
        if not (HERE/"published"/(name+".json")).is_file():
            publish_endpoint(name)
    decisions()
    events=[json.loads(x) for x in remote("if test -s events.jsonl; then cat events.jsonl; fi").splitlines()]
    for event in events:
        if event["event"]=="block_complete":
            summarize(event["task"],event["model"])
    if events and events[-1]["event"]=="finished":
        if set(remote("ls -1 completed").decode().splitlines()) != set(completed):
            return False
        closeout()
        summarize()
        return True
    return False


if __name__=="__main__":
    os.umask(0o077)
    with (HERE/"publisher.lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        last=0.
        while True:
            if time.monotonic()-last>=290:
                try:
                    audit()
                    last=time.monotonic()
                except Exception as error:
                    log("audit check",type(error).__name__)
            try:
                if cycle():
                    log("all releases complete")
                    break
                (HERE/"heartbeat").write_text(stamp()+"\n")
            except Exception as error:
                log("publication pending",type(error).__name__,str(error) if isinstance(error,ValueError) else "")
            time.sleep(25)
