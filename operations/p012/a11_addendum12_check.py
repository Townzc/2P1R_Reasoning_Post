"""Predeclared acceptance test for the single Inkling optimizer restoration check."""
from __future__ import annotations

from decimal import Decimal as D
import json
from pathlib import Path

from operations.p012 import a11_addendum11_t3_resume_check as trial
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012.a11_addendum11_pilot_data import check, fingerprint

APPROVAL="8a32ae916dca7fea6576fe52d20bf4c20ac78f90"
PATCH="57bdbd7c577192795d5c8fc85c4293e557ceb6da"
VERDICT="audit/claude/20261225j/VERDICT_ADDENDUM11_T3_RECOVERY.json"
REFERENCE=trial.resume.runner.BASE/trial.REF


def authorize():
    git=trial.resume.original.data.teacher.t0.git
    git("merge-base","--is-ancestor",APPROVAL,"origin/claude/audit")
    verdict=json.loads(git("show",APPROVAL+":"+VERDICT))
    check(verdict["target_commit"]==PATCH and verdict["verdict"]=="accepted","Wrong accepted patch")
    trial.resume.checked_release(PATCH)


def decision(deltas):
    check(len(deltas)==128 and [x["step"] for x in deltas]==list(range(1,129)),"Need 128 ordered steps")
    da=[abs(D(str(x["control_loss"]))-D(str(x["trial_loss"]))) for x in deltas]
    check(all(x.is_finite() for x in da),"Nonfinite loss")
    # Subtracting one gives the zero-based start. Each inclusive window has exactly 15 steps.
    before=sum(da[49:64])
    after=sum(da[65:80])
    exact=not any(da[:64])
    passed=(not any(da[64:])) if exact else (after<=3*before or after<=D("0.002")*15)
    return dict(criterion_commit=APPROVAL,passed=passed,exact_first_64=exact,
                exact_last_64=not any(da[64:]),equal_steps=sum(v==0 for v in da),
                max_absolute_difference=str(max(da)),mae_50_to_64=str(before/15),
                mae_66_to_80=str(after/15),excluded_from_noise_window=65,
                rule="exact equality" if exact else "MAE <= 3 times pre-restore MAE or MAE <= 0.002")


def verify(root=trial.OUT):
    request=public.read(root/"REQUEST.json")
    receipt=public.read(root/"RESULT.json")
    trace=public.rows(root/"TRAINING.jsonl")
    control=public.rows(REFERENCE/"TRAINING.jsonl")
    summary,deltas=trial.compare(trace,control)
    check(request["execution_commit"]==PATCH and request["reference_trace_sha256"]==fingerprint(control)
          and request["training"]==public.read(REFERENCE/"REQUEST.json")["training"]
          and request["save_state_step"]==64 and request["restore_optimizer"] is True
          and request["sampling"] is False and receipt["samples"]==0
          and receipt["id"]==trial.fit.TRIAL and receipt["comparison"]==summary
          and receipt["optimizer_state"]["step"]==64 and receipt["optimizer_state"]["optimizer"] is True
          and receipt["request_sha256"]==fingerprint(request) and receipt["trace_sha256"]==fingerprint(trace)
          and public.rows(root/"DIFFERENCES.jsonl")==deltas and receipt["delta_sha256"]==fingerprint(deltas),
          "Service check does not match the accepted experiment")
    public.budget(receipt["admission"],D("0.2494275"),D("0.2494275"))
    result=decision(deltas)
    result["reference_revision"]=request["reference_revision"]
    result["result_sha256"]=fingerprint(receipt)
    return result
