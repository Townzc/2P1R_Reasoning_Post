"""Offline checks and a gated entry point for T3 recovery. No change to the frozen v1 sources."""
from __future__ import annotations

import argparse
from decimal import Decimal as D
import json
import logging
import math
import os
from pathlib import Path
import re

from operations.p012 import a11_addendum11_t3 as original
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_t3_runner as runner
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012 import a11_addendum11_t3_resume_fit as fit
from operations.p012 import a11_addendum11_t3_resume_io as journal
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, cost

ORIGINAL = "2e8b8a069aab028db5b5bcb3dfe04fe0a64ca156"
ACCEPTED_OLD = (ORIGINAL,)
AUDIT = "7c9ea42d38f122ce983a5537e3288509001504c1"
BASE = runner.BASE.parent / "amendment11_addendum11_t3_recovery_v1"
SOURCES = [Path("operations/p012")/("a11_addendum11_t3_resume"+suffix+".py")
           for suffix in ("_fit","_io","","_check","_probe")]
SOURCES.append(Path("tests/test_p012_a11_addendum11_t3_resume.py"))


def checked_release(release):
    check(release not in ACCEPTED_OLD,"The recovery code requires a new release")
    original.at_release(release,SOURCES)
    git=original.data.teacher.t0.git
    git("merge-base","--is-ancestor",ORIGINAL,release)
    git("merge-base","--is-ancestor",AUDIT,"origin/claude/audit")
    verdict=json.loads(git("show",AUDIT+":audit/claude/20261225i/VERDICT_ADDENDUM11_T3.json"))
    check(verdict["verdict"]=="accepted" and verdict["target_commit"]==ORIGINAL,
          "Wrong formal review target")


def previous_allowed(name,revision,release):
    return revision==release or (name in runner.FIRST and revision in ACCEPTED_OLD)


def versions(states,plan_sha,trace,request,info):
    spec=request["spec"]
    expected=[]
    if spec and spec["arm"]=="R" and not info["legacy_completed_fit"]:
        expected=list(range(fit.INTERVAL,len(trace)+1,fit.INTERVAL))
    check([s["step"] for s in states]==expected,"Incomplete public state schedule")
    for state in states:
        check(state["optimizer"] is True and state["trace_sha256"]==fingerprint(trace[:state["step"]])
              and state["plan_sha256"]==plan_sha and state["ttl_seconds"]==fit.STATE_TTL
              and re.fullmatch("[0-9a-f]{64}",state["state_sha256"]),"Invalid optimizer-state receipt")


def verify_extra(req,trace,obs,info,result):
    """Recompute recovery exposure and charges from redacted public records."""
    check(result["recovery_sha256"]==fingerprint(info) and info["id"]==req["id"]
          and info["execution_commit"]==result["execution_commit"]
          and previous_allowed(req["id"],info["plan_commit"],info["execution_commit"]),
          "Incorrect recovery identity")
    plan_hash=fingerprint(dict(request=req,execution_commit=info["plan_commit"]))
    versions(info["states"],plan_hash,trace,req,info)
    inc=info["interruption"]
    extra=D(0)
    if inc:
        event=inc["details"]
        lost=event["missing_samples"]
        check(event["kind"] in ("training","sampling") and
              (event["kind"]=="sampling")==bool(lost),"Wrong interruption type")
        if lost:
            check(not event["discarded_steps"] and not event["uncertain_step"]
                  and event["extra_train_tokens"]==0, "Mixed costs")
            k=event["retained_samples"]+len(lost)
            check(0<k<=runner.N and (k==runner.N or k%io.WAVE==0) and
                  len({x["id"] for x in lost})==len(lost),"Invalid reissue inventory")
            for x in lost:
                idx=int(x["id"].removeprefix("eval_"))
                check(0<=idx<k and x["id"]==f"eval_{idx:04d}" and idx//io.WAVE==(k-1)//io.WAVE,
                      "Invalid missing response index")
                row=obs[idx]
                spec=dict(model=req["student"],prefix_sha256=row["prefix_sha256"],prefill=row["prefill"],
                          adapter_sha256=result["adapter_sha256"],parameters=dict(req["sampling"],seed=row["seed"]))
                check((row["seed"],row["prefill"],runner.d.LIMIT,fingerprint(spec))==
                      (x["seed"],x["prefill"],x["max_tokens"],x["request_sha256"]),
                      "Reissue parameters or original request changed")
            extra=cost("student",prefill=sum(x["prefill"] for x in lost),sample=len(lost)*runner.d.LIMIT)
        else:
            start=event["resume_step"]
            valid={s["step"]:s["state_sha256"] for s in info["states"]}
            check(req["spec"] and start in (0,*valid) and
                  event["prefix_sha256"]==fingerprint(trace[:start]) and
                  event["state_sha256"]==valid.get(start),"Invalid resume boundary")
            tail=event["discarded_steps"]
            check(all(math.isfinite(r["loss"]) and re.fullmatch("[0-9a-f]{64}",r["target_logprobs_sha256"])
                      for r in tail),"Invalid discarded trace")
            attempts=tail+([event["uncertain_step"]] if event["uncertain_step"] else [])
            for i,row in enumerate(attempts,start):
                check(i<len(trace) and all(row[key]==trace[i][key] for key in
                      ("step","row_indices","lr","target_tokens","tokens","training_input_tokens")),
                      "Incorrect discarded training exposure")
            check(event["extra_train_tokens"]==sum(x["tokens"] for x in attempts),
                  "Incorrect abandoned token count")
            extra=cost("student",train=event["extra_train_tokens"])
        if extra:
            check(inc["admission"]["id"]=="a11_11_"+req["id"]+"_interruption",
                  "Wrong interruption account")
            public.budget(inc["admission"],extra,extra)
        else:
            check(inc["admission"] is None,"Unnecessary interruption debit")
    check(info["legacy_completed_fit"]==bool(inc and inc["details"]["kind"]=="sampling"
                  and req["spec"] and info["plan_commit"] in ACCEPTED_OLD),
          "Wrong exception for completed legacy training")
    check(D(result["interruption_uncached_upper_usd"])==extra and
          D(result["total_including_interruptions_uncached_upper_usd"])==D(result["uncached_upper_usd"])+extra,
          "Recovery charges do not reconcile")
    return extra


def released_cell(name,jobset,release):
    jobs,roster,cards=jobset
    folder=runner.BASE/name
    result=public.read(folder/"RESULT.json")
    revision=result["execution_commit"]
    check(previous_allowed(name,revision,release),"Unlisted previous revision")
    names=["REQUEST.json","OBSERVATIONS.jsonl","RESULT.json"]
    if jobs[name]["spec"]:
        names.append("TRAINING.jsonl")
    if revision not in ACCEPTED_OLD:
        names.append("RECOVERY.json")
    rev=original.data.teacher.t0.git("log","-1","--format=%H",original.ORIGIN,"--",
                                    str(folder/"RESULT.json")).decode().strip()
    original.at_release(rev,[folder/x for x in names])
    original.data.teacher.t0.git("merge-base","--is-ancestor",revision,rev)
    public.cell(name,jobs,roster,cards)
    if revision not in ACCEPTED_OLD:
        trace=public.rows(folder/"TRAINING.jsonl") if jobs[name]["spec"] else []
        verify_extra(jobs[name],trace,public.rows(folder/"OBSERVATIONS.jsonl"),
                     public.read(folder/"RECOVERY.json"),result)
    return rev


def prior(name,jobset,release):
    """Validate exact source revisions and every preceding public result. Never redo old fits."""
    check(name in runner.FIRST,"No release for any additional student fit")
    completed=runner.FIRST[:runner.FIRST.index(name)]
    for predecessor in completed:
        released_cell(predecessor,jobset,release)
    runner.authorize(name,jobset[0],completed)
    return completed


def compute(j,request,bundle,plan_commit,release):
    spec=request["spec"]
    if spec and j.live and not j.db.execute("SELECT 1 FROM jobs WHERE id='fit'").fetchone():
        fit.train(j,request,bundle["data"][spec["data_key"]])
    result,trace,rows=runner.compute(j,request,bundle)
    legacy=bool(spec and j.interruption and j.interruption["details"]["kind"]=="sampling"
                and plan_commit in ACCEPTED_OLD)
    states=fit.audit_states(j.db,spec,trace,j.plan,complete=True) if spec and not legacy else []
    extra=D(j.interruption["admission"]["uncached_upper_usd"]) if j.interruption and j.interruption["admission"] else D(0)
    info=dict(id=request["id"],plan_commit=plan_commit,execution_commit=release,
              states=[x[2] for x in states],interruption=j.interruption,legacy_completed_fit=legacy)
    result.update(execution_commit=release,recovery_sha256=fingerprint(info),
                  interruption_uncached_upper_usd=str(extra),
                  total_including_interruptions_uncached_upper_usd=str(extra+D(result["uncached_upper_usd"])))
    verify_extra(request,trace,rows,info,result)
    return result,trace,rows,info


def admission(key,request,recover):
    io.rate_check()
    existing={k:(held,paid) for k,held,paid in io.ledger.snapshot()["jobs"]}
    if key not in existing:
        check(not recover, "Lost original reservation")
        io.admit(key,D(request["forecast_usd"]))
    else:
        held,paid=existing[key]
        check(paid is None and D(held)==D(request["reservation_usd"]),"No active original reservation")


def run(bundle,request,release,*,live=False,recover=False,plan_commit=None,completed=()):
    name=request["id"]
    key="a11_11_"+name
    origin=plan_commit or release
    check(previous_allowed(name,origin,release) and (recover or origin==release),"Invalid plan ancestry")
    if live:
        jobs=runner.plans(bundle)
        runner.authorize(name,jobs,completed)
        check(jobs[name]==request,"Wrong formal request")
        admission(key,request,recover)
    plan=dict(request=request,execution_commit=origin)
    with journal.journal(name,plan,bundle,live=live,recover=recover) as j:
        result,trace,rows,info=compute(j,request,bundle,origin,release)
    result["admission"]=io.charge(key,D(request["forecast_usd"]),D(result["uncached_upper_usd"]),live)
    files={"REQUEST.json":encode(request),"OBSERVATIONS.jsonl":original.data.lines(rows),
           "RESULT.json":encode(result),"RECOVERY.json":encode(info)}
    if trace:
        files["TRAINING.jsonl"]=original.data.lines(trace)
    return files


def execute(action,name,release,*,recover=False,plan_commit=None):
    check(action in ("run","replay","verify") and name in runner.FIRST,"Cell or action not released")
    checked_release(release)
    bundle=original.data.build()
    jobs=original.check_execution(bundle,ORIGINAL)
    completed=prior(name,jobs,release)
    if action=="verify":
        return dict(id=name,prior=list(completed),verified=True)
    folder=runner.BASE/name
    req=jobs[0][name]
    args=dict(recover=recover,plan_commit=plan_commit)
    if action=="run":
        check(not (folder/"RESULT.json").exists(),"A completed cell cannot be rerun")
        result=run(bundle,req,release,live=True,completed=completed,**args)
        replay=run(bundle,req,release,**args)
        check(result==replay,"Live result differs from independent offline replay")
        original.publishable(folder,replay)
    else:
        replay=run(bundle,req,release,**args)
        original.data.check_files(folder,replay)
    public.cell(name,*jobs)
    return dict(verified=True,id=name,result_sha256=fingerprint(json.loads(replay["RESULT.json"])))


if __name__=="__main__":
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("run","replay","verify"))
    parser.add_argument("--cell",required=True)
    parser.add_argument("--release",required=True)
    parser.add_argument("--recover",action="store_true")
    parser.add_argument("--plan-commit")
    args=parser.parse_args()
    print(json.dumps(execute(args.action,args.cell,args.release,recover=args.recover,plan_commit=args.plan_commit)))
