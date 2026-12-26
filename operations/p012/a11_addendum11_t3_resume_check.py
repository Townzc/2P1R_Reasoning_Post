"""One training-only short-L comparison. Stop at the first missing reply. Never sample."""
from __future__ import annotations

import argparse
from decimal import Decimal as D
import json
import logging
import os

from operations.p012 import a11_addendum11_t3_resume as resume
from operations.p012 import a11_addendum11_t3_resume_fit as fit
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, cost

REF="t3_concise_l_s17"
KEY="a11_11_"+fit.TRIAL
OUT=resume.BASE/"service_check"


def compare(trace,control):
    check(len(trace)==len(control)==128,"Expected a complete 128-step reference")
    deltas=[]
    for i,(a,b) in enumerate(zip(trace,control,strict=True),1):
        check(a["step"]==b["step"]==i and
              all(a[k]==b[k] for k in ("lr","row_indices","tokens","target_tokens","training_input_tokens")),
              "Reference trajectory does not match the recovery trial")
        deltas.append(dict(step=i,control_loss=b["loss"],trial_loss=a["loss"],
                      abs_diff=abs(a["loss"]-b["loss"]),
                      same_logprobs=a["target_logprobs_sha256"]==b["target_logprobs_sha256"]))
    def summary(rows):
        bad=[x["step"] for x in rows if x["abs_diff"]!=0]
        return dict(steps=len(rows),equal_losses=len(rows)-len(bad),
                    max_abs_diff=max(x["abs_diff"] for x in rows),first_difference=bad[0] if bad else None,
                    equal_logprob_hashes=sum(x["same_logprobs"] for x in rows))
    return dict(before_restore=summary(deltas[:64]),after_restore=summary(deltas[64:]),
                all_losses_identical=not any(x["abs_diff"] for x in deltas)),deltas


def one_pass(bundle,req,control,ref_revision,release,*,live=False):
    training=req["training"]
    expected=D(training["train_upper_usd"])
    check(req["id"]==REF and req["spec"]["expected_steps"]==128 and expected==D("0.2494275"),
          "Wrong service check or cost")
    plan=dict(id=fit.TRIAL,reference_revision=ref_revision,execution_commit=release,
              reference_trace_sha256=fingerprint(control),training=training,sampling=False,
              save_state_step=64,restore_optimizer=True,forecast_usd=str(expected))
    examples=bundle["data"][req["spec"]["data_key"]]
    with resume.journal.journal(fit.TRIAL,plan,bundle,live=live) as j:
        if live:
            check(not j.db.execute("SELECT 1 FROM jobs").fetchone() and
                  not any(k==KEY for k,_,_ in io.ledger.snapshot()["jobs"]),"No repeat of the service check")
            io.admit(KEY,expected)
            fit.train(j,req,examples,trial=True)
        response,paid=j.saved("fit",training)
        trace,following=fit.verified_prefix(j.db,req["spec"],examples,training)
        check(not following and response==dict(trace_sha256=fingerprint(trace)) and
              cost("student",train=sum(x["tokens"] for x in trace))==paid==expected,
              "Wrong trial training receipt")
        states=fit.audit_states(j.db,req["spec"],trace,j.plan,complete=True,trial=True)
        check(len(states)==1 and states[0][0]==64, "Expected just one optimizer restore")
    summary,delta=compare(trace,control)
    receipt=io.charge(KEY,expected,paid,live)
    result=dict(id=fit.TRIAL,request_sha256=fingerprint(plan),optimizer_state=states[0][2],comparison=summary,
                admission=receipt,trace_sha256=fingerprint(trace),delta_sha256=fingerprint(delta),
                review="pending",samples=0)
    return {"REQUEST.json":encode(plan),"RESULT.json":encode(result),
            "TRAINING.jsonl":resume.original.data.lines(trace),"DIFFERENCES.jsonl":resume.original.data.lines(delta)}


def execute(action,release):
    check(action in ("verify","run","replay"),"Unknown action")
    resume.checked_release(release)
    bundle=resume.original.data.build()
    jobs=resume.original.check_execution(bundle,resume.ORIGINAL)
    revision=resume.released_cell(REF,jobs,release)
    trace=resume.public.rows(resume.runner.BASE/REF/"TRAINING.jsonl")
    if action=="verify":
        return dict(reference=revision,updates=len(trace),ready=True)
    args=(bundle,jobs[0][REF],trace,revision,release)
    if action=="run":
        check(not (OUT/"RESULT.json").exists(),"Service check already exists")
        result=one_pass(*args,live=True)
        replay=one_pass(*args)
        check(result==replay,"Service replay differs")
        resume.original.publishable(OUT,replay)
    else:
        replay=one_pass(*args)
        resume.original.data.check_files(OUT,replay)
    return json.loads(replay["RESULT.json"])["comparison"]


if __name__=="__main__":
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("run","verify","replay"))
    parser.add_argument("--release",required=True)
    args=parser.parse_args()
    print(json.dumps(execute(args.action,args.release)))
