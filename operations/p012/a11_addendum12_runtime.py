"""Execution and offline checks for the addendum 12 rates. One process per request."""
from __future__ import annotations

from decimal import Decimal as D
import json
import math
import re

from operations.p012 import a11_addendum12_plan as plan
from operations.p012 import a11_addendum12_ledger as account
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_resume as patch
from operations.p012 import a11_addendum12_io as backend
from operations.p012 import a11_addendum12_fit as fit
from operations.p012 import a11_addendum11_t3_runner as runner
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012.a11_addendum11_pilot_data import check, cost, fingerprint, encode


def destination(name):
    check(name in plan.ORDER,"Unknown request")
    return (plan.RESULTS if name.startswith("t6_") else runner.BASE)/name


def lower_compute(j,request,bundle):
    """Replay the lower-rate trace without mutating the original fit module or any global rate."""
    spec=request["spec"]
    check(request["id"] in plan.T6_IF+plan.T6_FIXED and spec["id"]==request["id"],"Wrong T6 request")
    training=request["training"]
    record=j.saved("fit",training)
    check(record is not None,"T6 training incomplete")
    receipt,paid=record
    adapter=receipt["adapter"]
    trace,following=fit.verified_prefix(j.db,spec,bundle["data"][spec["data_key"]],training)
    check(following is None and len(trace)==spec["expected_steps"]
          and adapter.startswith("tinker://") and receipt["trace_sha256"]==fingerprint(trace)
          and paid==cost("student",train=sum(row["tokens"] for row in trace))==D(training["train_upper_usd"])
          and sum(x["training_input_tokens"] for x in trace)==training["input_tokens"]
          and sum(x["target_tokens"] for x in trace)==training["target_tokens"],
          "T6 supervised training replay mismatch")
    tests=bundle["tests"]
    cards=bundle["evaluation"]["questions"]
    for item,card in zip(tests,cards,strict=True):
        check((item["uid"],item["seed"],fingerprint(item["prompt"]))==
              (card["uid"],card["seed"],card["prefix_sha256"]),"Changed evaluation input")
    rows,returned=runner.evaluation(j,request,tests,bundle["fmt"].student.tokenizer,adapter)
    stats,sampling=runner.verify_eval(request,rows,cards)
    check(len(j.keys)==1+runner.N and returned==sampling,"Incomplete T6 evaluation or charges")
    return dict(id=request["id"],request_sha256=fingerprint(request),summary=stats,steps=len(trace),
                trace_sha256=fingerprint(trace),observations_sha256=fingerprint(rows),
                adapter_sha256=fingerprint(adapter),review="pending",train_uncached_upper_usd=str(paid),
                sampling_uncached_upper_usd=str(sampling),uncached_upper_usd=str(paid+sampling)),trace,rows


def same_rate(actual,expected):
    # libm cosine can differ in the last bit across systems. Evidence hashes
    # always bind the exact bytes of the producer's trace.
    return math.isclose(actual,expected,rel_tol=1e-12,abs_tol=0.0)


def checked_training(req,trace,items):
    spec=req["spec"]
    if spec is None:
        check(not trace and req["id"]=="t3_untuned","Unexpected untuned training")
        return D(0)
    training=req["training"]
    rate=plan.RATE if req["id"].startswith("t6_") else d.LR
    check(training["optimizer"]["lr"]==rate and len(trace)==spec["expected_steps"],
          "Wrong learning rate or update count")
    order=runner.fit.order(spec)
    check(fingerprint(order)==training["order_sha256"],"Wrong shuffle")
    for i,row in enumerate(trace):
        idx=order[8*i:8*i+8]
        batch=[items[j] for j in idx]
        check(row["step"]==i+1 and row["row_indices"]==idx and
              same_rate(row["lr"],d.old.cosine_lr(rate,i,len(trace))) and math.isfinite(row["loss"]) and
              row["tokens"]==row["training_input_tokens"]+8==sum(x["tokens"] for x in batch)
              and row["target_tokens"]==sum(x["supervised_tokens"] for x in batch)
              and re.fullmatch("[0-9a-f]{64}",row["target_logprobs_sha256"]),"Changed training record")
    charge=cost("student",train=sum(r["tokens"] for r in trace))
    check(charge==D(training["train_upper_usd"]),"Wrong training charge")
    return charge


def cell(name,jobset,release,*,published=True,folder=None):
    requests,roster,cards=jobset
    folder=folder or destination(name)
    req=requests[name]
    result=public.read(folder/"RESULT.json")
    version=result["execution_commit"]
    check(plan.previous_allowed(name,version,release),"Unapproved execution release")
    files=["REQUEST.json","OBSERVATIONS.jsonl","RESULT.json"]
    if req["spec"]:
        files.append("TRAINING.jsonl")
    if version not in patch.ACCEPTED_OLD:
        files.append("RECOVERY.json")
    rev=None
    if published:
        git=patch.original.data.teacher.t0.git
        rev=git("log","-1","--format=%H",patch.original.ORIGIN,"--",str(folder/"RESULT.json")).decode().strip()
        patch.original.at_release(rev,[folder/k for k in files])
        git("merge-base","--is-ancestor",version,rev)
    check(result["id"]==name and public.read(folder/"REQUEST.json")==req and
          result["request_sha256"]==fingerprint(req) and result["review"]=="pending","Wrong request receipt")
    trace=public.rows(folder/"TRAINING.jsonl") if req["spec"] else []
    obs=public.rows(folder/"OBSERVATIONS.jsonl")
    stats,sampling=runner.verify_eval(req,obs,cards)
    train=checked_training(req,trace,roster[req["spec"]["data_key"]] if req["spec"] else [])
    adapter=result["adapter_sha256"]
    check(result["summary"]==stats and result["steps"]==len(trace) and
          result["trace_sha256"]==fingerprint(trace) and result["observations_sha256"]==fingerprint(obs)
          and (re.fullmatch("[0-9a-f]{64}",adapter) if req["spec"] else adapter is None)
          and train==D(result["train_uncached_upper_usd"]) and sampling==D(result["sampling_uncached_upper_usd"])
          and train+sampling==D(result["uncached_upper_usd"]),"Wrong result receipt")
    account.verify(req,result["admission"],train+sampling)
    if version not in patch.ACCEPTED_OLD:
        info=public.read(folder/"RECOVERY.json")
        if version==plan.trial_check.PATCH:
            patch.verify_extra(req,trace,obs,info,result)
        else:
            verify_history(req,trace,obs,info,result)
        if version==release:
            check(result["order_sha256"]==fingerprint(plan.schedule(requests)),"Incorrect active order binding")
    return stats,rev


def verify_history(req,trace,obs,info,result):
    check(result["recovery_sha256"]==fingerprint(info) and info["id"]==req["id"]
          and info["execution_commit"]==result["execution_commit"]
          and plan.previous_allowed(req["id"],info["plan_commit"],info["execution_commit"]),
          "Bad recovery binding")
    events=info["interruptions"]
    check(info["count"]==len(events)<=backend.MAX_ATTEMPTS,"Invalid recovery count")
    legacy=bool(req["spec"] and events and events[0]["details"]["kind"]=="sampling"
                and info["plan_commit"]==patch.ORIGINAL)
    check(info["legacy_completed_fit"]==legacy,"Incorrect legacy sampler claim")
    h=fingerprint(dict(request=req,execution_commit=info["plan_commit"]))
    patch.versions(info["states"],h,trace,req,info)
    points={s["step"]:s["state_sha256"] for s in info["states"]}
    previous=0
    first_sample=None
    total=D(0)
    for index,item in enumerate(events,1):
        check(item["attempt"]==index,"Recovery order changed")
        event=item["details"]
        missing=event["missing_samples"]
        if event["kind"]=="sampling":
            check(missing and not event["discarded_steps"] and not event["uncertain_step"]
                  and event["extra_train_tokens"]==0,"Invalid sample interruption")
            k=event["retained_samples"]+len(missing)
            check(0<k<=runner.N and (k==runner.N or k%patch.io.WAVE==0)
                  and len({x["id"] for x in missing})==len(missing),"Wrong lost sample count")
            lost_indices=set()
            for x in missing:
                i=int(x["id"].removeprefix("eval_"))
                check(0<=i<k and x["id"]==f"eval_{i:04d}" and i//patch.io.WAVE==(k-1)//patch.io.WAVE,
                      "Lost reply outside affected wave")
                row=obs[i]
                spec=dict(model=req["student"],prefix_sha256=row["prefix_sha256"],prefill=row["prefill"],
                          adapter_sha256=result["adapter_sha256"],parameters=dict(req["sampling"],seed=row["seed"]))
                check((row["seed"],row["prefill"],d.LIMIT,fingerprint(spec))==
                      (x["seed"],x["prefill"],x["max_tokens"],x["request_sha256"]),
                      "Reissued request does not match original")
                lost_indices.add(i)
            retained=set(range(k))-lost_indices
            check(first_sample is None or first_sample.issubset(retained),"Previously received sample lost")
            first_sample=retained
            extra=cost("student",sum(x["prefill"] for x in missing),len(missing)*d.LIMIT)
        else:
            start=event["resume_step"]
            check(event["kind"]=="training" and req["spec"] and not missing and first_sample is None and
                  start>=previous and start in (0,*points) and event["state_sha256"]==points.get(start)
                  and event["prefix_sha256"]==fingerprint(trace[:start]),"Invalid saved prefix")
            previous=start
            tail=event["discarded_steps"]
            check(all(math.isfinite(r["loss"]) and re.fullmatch("[0-9a-f]{64}",r["target_logprobs_sha256"])
                      for r in tail),"Malformed discarded step")
            attempts=tail+([event["uncertain_step"]] if event["uncertain_step"] else [])
            for i,row in enumerate(attempts,start):
                check(i<len(trace) and same_rate(row["lr"],trace[i]["lr"]) and
                      all(row[key]==trace[i][key] for key in
                      ("step","row_indices","target_tokens","tokens","training_input_tokens")),
                      "Incorrect wasted batch")
            check(sum(x["tokens"] for x in attempts)==event["extra_train_tokens"],"Lost token count changed")
            extra=cost("student",train=event["extra_train_tokens"])
        if extra:
            check(item["admission"]["id"]==backend.debit_name(req["id"],index),"Wrong recovery debit")
            public.budget(item["admission"],extra,extra)
        else:
            check(item["admission"] is None,"A zero-loss interruption cannot have a charge")
        check(D(item["extra_uncached_usd"])==extra,"Wrong recovery amount")
        total+=extra
    check(D(result["interruption_uncached_upper_usd"])==total
          and D(result["total_including_interruptions_uncached_upper_usd"])==total+D(result["uncached_upper_usd"]),
          "Recovery debits do not reconcile")
    return total


def compute(j,req,bundle,origin,release,*,engine=None):
    spec=req["spec"]
    if spec and j.live and not j.db.execute("SELECT 1 FROM jobs WHERE id='fit'").fetchone():
        fit.train(j,req,bundle["data"][spec["data_key"]])
    if engine is None:
        engine=lower_compute if req["id"].startswith("t6_") else runner.compute
    result,trace,rows=engine(j,req,bundle)
    events=j.interruptions
    legacy=bool(spec and events and events[0]["details"]["kind"]=="sampling" and origin==patch.ORIGINAL)
    states=fit.audit_states(j.db,spec,trace,j.plan,complete=True) if spec and not legacy else []
    extra=sum((D(item["extra_uncached_usd"]) for item in events),D(0))
    info=dict(id=req["id"],plan_commit=origin,execution_commit=release,count=len(events),interruptions=events,
              states=[x[2] for x in states],legacy_completed_fit=legacy)
    result.update(execution_commit=release,recovery_sha256=fingerprint(info),
                  interruption_uncached_upper_usd=str(extra),
                  total_including_interruptions_uncached_upper_usd=str(extra+D(result["uncached_upper_usd"])))
    verify_history(req,trace,rows,info,result)
    return result,trace,rows,info


def run(bundle,req,release,*,live=False,recover=False,plan_commit=None,admit=None):
    """Called only by the checked entry. Per-cell locking precedes the serialized admission."""
    name=req["id"]
    check(name in plan.ORDER and (not live or admit is not None),"Missing admission guard")
    origin=plan_commit or release
    check(plan.previous_allowed(name,origin,release) and
          (origin==release or backend.lineage(name)[1]),"Unlisted or absent original plan")
    jobs=plan.inventory(runner.plans(bundle))
    check(req==jobs[name],"Job differs from immutable plan")
    frozen=dict(request=req,execution_commit=origin)
    engine=lower_compute if name.startswith("t6_") else runner.compute
    with backend.journal(name,frozen,bundle,live=live,recover=recover,admit=admit) as j:
        result,trace,rows,info=compute(j,req,bundle,origin,release,engine=engine)
    result["admission"]=account.charge(req,D(result["uncached_upper_usd"]),live)
    result["order_sha256"]=fingerprint(plan.schedule(jobs))
    files={"REQUEST.json":encode(req),"OBSERVATIONS.jsonl":patch.original.data.lines(rows),
           "RESULT.json":encode(result),"RECOVERY.json":encode(info)}
    if trace:
        files["TRAINING.jsonl"]=patch.original.data.lines(trace)
    return files
