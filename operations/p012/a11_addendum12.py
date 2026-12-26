"""Reviewed T3 and T6 entry point. Only the explicit run action can contact a model."""
from __future__ import annotations

import argparse
from decimal import Decimal as D
import fcntl
import json
import logging
import os
from pathlib import Path
import re

from operations.p012 import a11_addendum12_plan as plan
from operations.p012 import a11_addendum12_runtime as rt
from operations.p012 import a11_addendum12_analysis as analysis
from operations.p012 import a11_addendum12_check as criterion
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_t3 as original
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, sha256

PRIVATE=io.WORK.parent/"a12"
APPROVAL=PRIVATE/"approval.json"
GIT=original.data.teacher.t0.git
ORIGIN=original.ORIGIN
REVIEW="origin/claude/audit"
LIMIT=D("280")


def verify_release(release):
    plan.check_protocol()
    criterion.authorize()
    check(release not in plan.ACCEPTED_OLD,"New packet revision required")
    expected=plan.files()
    original.data.check_files(plan.PACKET,expected)
    original.at_release(release,[*plan.SOURCES,*(plan.PACKET/n for n in expected)])
    GIT("merge-base","--is-ancestor",criterion.PATCH,release)
    old,roster,cards=rt.public.manifests()
    return plan.inventory(old),roster,cards


def review_item(record,reference,topic):
    """Verify a recorded human decision on the independent audit branch."""
    rev,path=record["revision"],record["path"]
    check(re.fullmatch("[0-9a-f]{40}",rev) and
          re.fullmatch(r"audit/claude/[0-9a-z]+/[a-zA-Z0-9_.-]+\.json",path),
          "Invalid audit reference")
    GIT("merge-base","--is-ancestor",rev,REVIEW)
    GIT("merge-base","--is-ancestor",criterion.APPROVAL,rev)
    raw=GIT("show",rev+":"+path)
    check(record["sha256"]==sha256(raw).hexdigest(),"Wrong review digest")
    obj=json.loads(raw)
    check(isinstance(obj,dict) and obj.get("verdict")=="accepted","Missing positive JSON verdict")
    check(topic in ("patch","thinking L"),"Unknown audit topic")
    targets=[obj.get("target_commit")]
    if topic=="thinking L":
        targets.extend([obj.get("thinking_l_commit"),obj.get("t3_thinking_l_s17")])
        if isinstance(obj.get("targets"),dict):
            targets.append(obj["targets"].get("t3_thinking_l_s17"))
    check(reference in targets,"Review refers to a different packet or cell")
    check(record["target"]==reference and record["status"]=="accepted","No approval for this release")


def authorize(release,thinking_l):
    """Never infer clearance from an earlier pilot, a timer, or a training result."""
    check(APPROVAL.is_file() and not APPROVAL.is_symlink(),"Recovery v2 and thinking L must be reviewed")
    approvals=rt.public.read(APPROVAL)
    review_item(approvals["patch"],release,"patch")
    review_item(approvals["thinking_l"],thinking_l,"thinking L")
    folder=criterion.trial.OUT
    proof=criterion.verify()
    check(proof["passed"] and proof==rt.public.read(folder/"ACCEPTANCE.json"),
          "No passing optimizer restoration result")
    rev=GIT("log","-1","--format=%H",ORIGIN,"--",str(folder/"ACCEPTANCE.json")).decode().strip()
    original.at_release(rev,[folder/n for n in ["ACCEPTANCE.json","REQUEST.json","RESULT.json",
                                               "TRAINING.jsonl","DIFFERENCES.jsonl"]])
    return dict(reviews=approvals,service_check=rev,comparison_sha256=fingerprint(proof))


def prior(name,jobset,release):
    """Existing six are immutable. Subsequent independent jobs require ordered admissions."""
    check(name in plan.ORDER,"Unregistered cell")
    limit=min(plan.ORDER.index(name),len(plan.old.FIRST))
    sources={}
    scores={}
    for prev in plan.old.FIRST[:limit]:
        scores[prev],sources[prev]=rt.cell(prev,jobset,release)
    result=dict(id=name,release=release,first_six=sources,conditional=None)
    if name not in plan.old.FIRST:
        result.update(authorize(release,sources["t3_thinking_l_s17"]))
    if plan.ORDER.index(name)>=plan.ORDER.index(plan.T6_IF[0]):
        ref="t3_thinking_r_s17"
        excluded=analysis.exclusions(jobset[0])
        if ref in excluded:
            result["trigger_exclusion"]=excluded[ref]
        else:
            scores[ref],rev=rt.cell(ref,jobset,release)
            result["thinking_r_s17"]=rev
        result["conditional"]=plan.available_condition(scores)
        check(name not in plan.T6_IF or result["conditional"]["triggered"],"T6 conditional pair not triggered")
    return result


def predecessors(name,decision):
    check(name in plan.ORDER,"Unknown cell")
    limit=plan.ORDER.index(name)
    if limit>=plan.ORDER.index(plan.T6_IF[0]):
        check(decision is not None,"T6 eligibility not yet determined")
        check(name not in plan.T6_IF or decision["triggered"],"No admission for conditional T6")
    return [n for n in plan.ORDER[:limit] if n not in plan.T6_IF or decision["triggered"]]


def authorized_order(name,decision,accounts,requests,declined):
    check(all("a11_11_"+k not in accounts for k in declined),"Excluded cell has an admission")
    first,second=plan.T6_IF
    if first in declined:
        plan.validate_decline(first,declined[first],requests)
        check("a11_11_"+second not in accounts and second not in declined,"Orphan conditional L")
        check(name!=second,"T6 thinking R excluded by budget. Skip its L")
    for earlier in predecessors(name,decision):
        if earlier==second and first in declined:
            continue
        key="a11_11_"+earlier
        if key in accounts:
            held,paid=accounts[key]
            check(D(held)==D(requests[earlier]["reservation_usd"]),"Prior reservation mismatch")
            if earlier in plan.old.FIRST or earlier=="t3_thinking_r_s17" and decision is not None:
                check(paid is not None,"Dependent result not settled")
        else:
            check(earlier in declined and earlier not in plan.old.FIRST,"Earlier cell awaiting admission")
            plan.validate_decline(earlier,declined[earlier],requests)


def admit(name,jobset,gate,recover):
    """A short cross-process admission lock. No training or sampling happens inside it."""
    requests=jobset[0]
    req=requests[name]
    PRIVATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (PRIVATE/"admission.lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        io.rate_check()
        snapshot=io.ledger.snapshot()
        accounts={key:(held,paid) for key,held,paid in snapshot["jobs"]}
        declined=analysis.exclusions(requests)
        authorized_order(name,gate["conditional"],accounts,requests,declined)
        key="a11_11_"+name
        if key in accounts:
            held,paid=accounts[key]
            check(paid is None and D(held)==D(req["reservation_usd"]),"Closed or changed admission")
            check((io.WORK/(name+".sqlite")).is_file(),"Empty retained reservation needs reconciliation")
            return
        check(not recover and name not in declined, "Invalid recovery reservation or declined job")
        check(not (io.WORK/(name+".sqlite")).exists(),"Journal without a matching admission")
        reserve=D(req["reservation_usd"])
        paid=D(snapshot["uncached_completed_and_t0_usd"])
        if paid+reserve>LIMIT:
            item=dict(id=name,settled_usd=str(paid),reserve_usd=str(reserve),limit_usd="280",
                      request_sha256=fingerprint(req),reason="insufficient remaining budget")
            item.update(outstanding_usd=snapshot["reserved_usd"],as_of=snapshot["time"])
            plan.validate_decline(name,item,requests)
            original.publishable(plan.EXCLUSIONS,{name+".json":encode(item)})
            raise rt.d.Stop("Budget exclusion recorded. No service request")
        check(reserve<=D(snapshot["available_usd"]),"Wait for outstanding reservations to settle")
        rt.account.reserve(req)


def execute(action,release,name=None,*,recover=False,origin=None):
    check(action in ("verify","run","replay","analyze","analyze-t3"),"Unknown action")
    jobset=verify_release(release)
    if action=="verify":
        existing={}
        for k in plan.ORDER:
            if (rt.destination(k)/"RESULT.json").is_file():
                _,existing[k]=rt.cell(k,jobset,release)
        return dict(verified=True,requests=len(jobset[0]),published=existing)
    if action.startswith("analyze"):
        data=analysis.analyze(jobset,release,include_t6=action=="analyze")
        folder=plan.RESULTS/("analysis" if action=="analyze" else "t3_analysis")
        original.publishable(folder,{"ANALYSIS.json":encode(data),"README.md":analysis.summary(data).encode()})
        return dict(verified=True,results=len(data["results"]),review="pending")
    check(name in plan.ORDER,"Cell not in frozen request inventory")
    frozen=original.data.build()
    original.check_execution(frozen,plan.patch.ORIGINAL)
    folder=rt.destination(name)
    req=jobset[0][name]
    args=dict(recover=recover,plan_commit=origin)
    if action=="run":
        check(not (folder/"RESULT.json").exists(),"Existing results cannot be resubmitted")
        gate=prior(name,jobset,release)
        live=rt.run(frozen,req,release,live=True,admit=lambda:admit(name,jobset,gate,recover),**args)
        replay=rt.run(frozen,req,release,**args)
        check(replay==live,"Recovery replay mismatch")
        replay["GATE.json"]=encode(gate)
        original.publishable(folder,replay)
    else:
        replay=rt.run(frozen,req,release,**args)
        original.data.check_files(folder,replay)
    stats,_=rt.cell(name,jobset,release,published=False)
    return dict(verified=True,id=name,summary=stats)


if __name__=="__main__":
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("verify","run","replay","analyze","analyze-t3"))
    cli.add_argument("--cell")
    cli.add_argument("--release",required=True)
    cli.add_argument("--recover",action="store_true")
    cli.add_argument("--plan-commit")
    args=cli.parse_args()
    print(json.dumps(execute(args.action,args.release,args.cell,recover=args.recover,origin=args.plan_commit)))
