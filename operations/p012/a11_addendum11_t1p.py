"""T1 P has no active plan until the independent review binds both frozen files.

The private T1_P_REVIEW.json names the audit commit and repository-relative verdict path.
All verification uses local Git objects. This module never fetches or publishes.
"""
from __future__ import annotations

import argparse
import datetime as dt
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

from operations.p012 import a11_addendum11_tinker as a

GATE = a.RUNS.parent/"T1_P_REVIEW.json"
DATA = a.t.REPORT/"amendment11_addendum9_t0_v1"


def candidates():
    return [dict(run_id=a.t.request("T1",kind,"P",seed)["run_id"],block="T1",kind=kind,model=a.M4,
                 task="math",cell="P",seed=seed,learning_rate=a.ORIGINAL[a.M4])
            for kind in ("long","concise") for seed in (17,29)]


def git(*args):
    return subprocess.check_output(["git",*args],stderr=subprocess.DEVNULL)


def review():
    a.require(GATE.is_file() and not GATE.is_symlink(), "T1 P awaits the T0 verdict")
    pointer = a.t.read(GATE)
    commit, path = pointer["commit"], pointer["path"]
    a.require(re.fullmatch("[a-f0-9]{40}",commit) and
              re.fullmatch(r"audit/claude/[a-z0-9]+/VERDICT_[a-zA-Z0-9_]*T0[a-zA-Z0-9_]*\.json",path),
              "Invalid T0 verdict reference")
    git("merge-base","--is-ancestor",commit,"origin/claude/audit")
    blob = git("show",f"{commit}:{path}")
    verdict = json.loads(blob)
    target = verdict["target_commit"]
    a.require(verdict["verdict"]=="accepted" and re.fullmatch("[a-f0-9]{40}",target),
              "T0 data have not been accepted")
    git("merge-base","--is-ancestor",target,"HEAD")
    a.require(not DATA.is_symlink(),"Unexpected data link")
    for name in ("long.jsonl","concise.jsonl","REPORT.json"):
        p = DATA/name
        a.require(p.is_file() and not p.is_symlink() and git("show",f"{target}:{p}")==p.read_bytes(),
                  "T0 publication differs from the reviewed revision")
    report = a.t.read(DATA/"REPORT.json")
    hashes = report["files_sha256"]
    a.require(set(hashes)=={"long","concise"} and report["rows"]==4096 and
              report["complete_concise"]["fallback_rows"]<=26,"T0 file set or fallback limit invalid")
    for kind, sha in hashes.items():
        a.require(verdict.get(kind+"_sha256",sha)==sha and
                  verdict.get("files_sha256",{}).get(kind,sha)==sha and
                  a.sha256_file(DATA/(kind+".jsonl"))==sha, "T0 verdict and data hashes differ")
    return report,dict(commit=commit,target_commit=target,verdict_sha256=sha256(blob).hexdigest(),
                       long_sha256=hashes["long"],concise_sha256=hashes["concise"],verdict="accepted")


def plan():
    if not GATE.exists():
        return []
    review()
    return candidates()


def binding(run_id):
    jobs = [j for j in candidates() if j["run_id"]==run_id]
    a.require(len(jobs)==1,"Not a T1 P cell")
    job, = jobs
    report, decision = review()
    specs, tokens = a.t.bind_frozen("T1",DATA,report["files_sha256"],decision)
    a.require(json.loads(json.dumps(tokens))==report["student_tokens"][a.M4], "T0 token audit changed")
    spec, = [s for s in specs if s["run_id"]==run_id]
    kind, seed = job["kind"],job["seed"]
    reviewed = a.t.read(a.t.checked(a.t.REVIEW/"T12_REQUESTS.json",a.T12_PLAN))
    a.require(a.t.request("T1",kind,"P",seed) in reviewed["training"] and
              spec["dataset"]["status"]=="reviewed_T0_4096" and
              spec["dataset"]["sha256"]==report["files_sha256"][kind] and
              spec["reference_sha256"]==a.sha256_file(a.t.prior_path("P",seed)),
              "Wrong T1 P binding")
    seq = tokens["training"][kind]["sequence_tokens"]
    a.require(seq["count"]==4096 and seq["max"]<=4096,"Training dose or cutoff mismatch")
    forecast = dict(train=(seq["total"]-seq["count"])*2,
                    prefill=tokens["evaluation"][5000]["prompt_tokens"]["total"],
                    sample=5000*(1000 if kind=="long" else 520))
    return dict(job=job,dataset=spec["dataset"],evaluations={"greedy":spec["post"]["evaluation"]},
                asset=a.t.prior_asset(),forecast_tokens=forecast,reference_sha256=spec["reference_sha256"],
                accepted_review_commit=decision["commit"],t0_review=decision)


def run(run_id):
    from operations.p012 import a11_addendum11_ledger as ledger
    a.verify_sources()
    root = a.RUNS/run_id
    a.require(not root.exists(),"Existing T1 P attempt requires accounting review")
    bound = binding(run_id)
    job = bound["job"]
    a.require(dt.datetime.now(dt.timezone.utc)<a.DEADLINE,"New launches closed")
    rates = ledger.prices(a.M4)
    forecast = a.cost(bound["forecast_tokens"],rates)
    if not ledger.reserve(run_id,forecast):
        return dict(run_id=run_id,admitted=False)
    root.mkdir(parents=True,exist_ok=False,mode=0o700)
    os.environ["P012_CODE_COMMIT"] = a.SCIENCE
    base = a.common(bound,rates,forecast)
    train = dict(base,mode="train",dataset=bound["dataset"],dose=a.grid_dose("P"))
    a.old.write_json(root/"ADMISSION.json",dict(protocol=a.PROTOCOL,job=job,forecast_usd=str(forecast),
        tokens=bound["forecast_tokens"],source_sha256=a.sha256_file(Path(__file__)),t0_review=bound["t0_review"]))
    print(json.dumps(dict(run_id=run_id,admitted=True,forecast_usd=str(forecast))),flush=True)
    a.invoke(train,root/"training")
    amount = a.verify_training(train,root/"training",bound["forecast_tokens"]["train"])
    sampler = a.t.read(root/"training/SAMPLER.json")["path"]
    req = dict(base,mode="generate",n=1,run_id=run_id+"_greedy",sampler_path=sampler,
               evaluation=bound["evaluations"]["greedy"])
    a.invoke(req,root/"greedy")
    measured = a.score(req,root/"greedy")
    tokens = dict(train=amount,prefill=measured["prefill"],sample=measured["sample"])
    actual = a.cost(tokens,rates)
    result = dict(run_id=run_id,admitted=True,upper_usd=str(actual),tokens=tokens,evaluations={"greedy":measured})
    a.old.write_json(root/"RESULT.json",result)
    ledger.settle(run_id,actual)
    a.old.write_json(root/"COMPLETE.json",dict(success=True,result_sha256=a.sha256_file(root/"RESULT.json")))
    return result


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("plan","check","run"))
    cli.add_argument("run_id",nargs="?")
    args = cli.parse_args()
    os.umask(0o077)
    try:
        if args.action=="run":
            result = run(args.run_id)
        elif args.action=="check":
            a.verify_sources()
            result = binding(args.run_id)["forecast_tokens"]
        else:
            result = plan()
        print(json.dumps(result),flush=True)
    except Exception as exc:
        raise SystemExit("Stopped. "+(str(exc) if isinstance(exc,a.Stop) else type(exc).__name__)) from None
