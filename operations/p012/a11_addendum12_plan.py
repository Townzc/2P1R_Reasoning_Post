"""Addendum 12 and Note 1. Ordered admissions and full-token ceilings for T3 and T6."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path

from operations.p012 import a11_addendum11_t3_resume as patch
from operations.p012 import a11_addendum12_check as trial_check
from operations.p012 import a11_addendum12_fit as fit
from operations.p012 import a11_addendum11_t3_runner as old
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, sha256, sha256_file

ROOT = old.BASE.parent
PACKET = ROOT/"amendment11_addendum12_review_v2"
RESULTS = ROOT/"amendment11_addendum12_results_v1"
EXCLUSIONS = RESULTS/"exclusions"
PROTOCOL = patch.AUDIT
TEXT = "audit/claude/20261225i/P012_AMENDMENT_11_ADDENDUM_12.md"
TEXT_SHA = "2d533cad5e4d08d9894fc85da418cf818cf54c4bc74c03510ebc85449a61bc53"
NOTE = "924f9aec6f6e5dd2f6e23315c2129279dfeac8f0"
NOTE_PATH = "audit/claude/20261225k/P012_AMENDMENT_11_ADDENDUM_12_NOTE_1.md"
NOTE_SHA = "084836ab7cb99f26399e32785dc88f0ff91a5204b844c8c72850d4165e5452c9"
T3_CONTROLS = ("t3_thinking_r_s17","t3_thinking_l_s29","t3_thinking_r_s29",
               "t3_concise_l_s29","t3_concise_r_s29")
T6_FIXED = ("t6_concise_l_s17","t6_concise_r_s17","t6_concise_l_s29","t6_concise_r_s29")
T6_IF = ("t6_thinking_r_s17","t6_thinking_l_s17")
T3_OTHER = ("t3_concise_p_s17","t3_concise_p_s29","t3_long_l_s29","t3_long_r_s29")
ORDER = old.FIRST+T3_CONTROLS+T6_FIXED+T6_IF+T3_OTHER
SOURCES = [*patch.SOURCES,*[Path("operations/p012")/("a11_addendum12"+x+".py")
          for x in ("_plan","_runtime","_analysis","_check","_fit","_io","_probe","_descriptive","_ledger","")],
           Path("operations/p012/a11_addendum11_t3_descriptive.py"),
           *[Path("tests")/(x+".py") for x in ("test_p012_a11_addendum12","test_p012_a11_addendum12_check",
                                                "test_p012_a11_addendum11_t3_descriptive")]]
ACCEPTED_OLD = (patch.ORIGINAL,trial_check.PATCH)
RATE = fit.LOW_RATE
N = 1000


def validate_decline(name,item,requests):
    """Only settled expense can cause an irreversible budget exclusion."""
    req=requests[name]
    check(name not in old.FIRST and item["id"]==name and item["request_sha256"]==fingerprint(req)
          and D(item["limit_usd"])==D("280") and D(item["reserve_usd"])==D(req["reservation_usd"])
          and 0<=D(item["settled_usd"])<=280 and 0<=D(item["outstanding_usd"])<=280-D(item["settled_usd"])
          and D(item["settled_usd"])+D(req["reservation_usd"])>280
          and item["reason"]=="insufficient remaining budget","Invalid budget exclusion")
    return item


def previous_allowed(name, revision, release):
    return revision==release or (name in old.FIRST and revision in ACCEPTED_OLD)


def check_protocol():
    git=patch.original.data.teacher.t0.git
    git("merge-base","--is-ancestor",PROTOCOL,"origin/claude/audit")
    check(sha256(git("show",PROTOCOL+":"+TEXT)).hexdigest()==TEXT_SHA,"Addendum 12 changed")
    git("merge-base","--is-ancestor",NOTE,"origin/claude/audit")
    check(sha256(git("show",NOTE+":"+NOTE_PATH)).hexdigest()==NOTE_SHA,"Budget note changed")


def lower(parent,name,position):
    check(name in T6_IF+T6_FIXED and parent["id"]==name.replace("t6_","t3_",1)
          and parent["training"]["optimizer"]["lr"]==4.725e-4 and RATE==1.575e-4,
          "Unregistered lower-rate comparator")
    req=deepcopy(parent)
    req.update(id=name,approval=PROTOCOL,protocol=PROTOCOL,active_order=position,
               matches=parent["id"],source_request_sha256=fingerprint(parent))
    req["spec"].update(id=name,phase="T6",optional=name in T6_IF)
    req["training"]["optimizer"]["lr"]=RATE
    return req


def inventory(jobs):
    t3=set(old.FIRST+T3_CONTROLS+T3_OTHER)
    check(len(t3)==15 and t3==set(jobs) and len(ORDER)==len(set(ORDER))==21,
          "Expected original 15 T3 requests and exactly six T6 requests")
    output={}
    for i,name in enumerate(ORDER,1):
        if name in jobs:
            output[name]=deepcopy(jobs[name])
            check(output[name]["active_order"]==(i if i<=6 else None),"Changed v1 registration")
        else:
            output[name]=lower(jobs[name.replace("t6_","t3_",1)],name,i)
        req=output[name]
        if i>len(old.FIRST):
            req["reservation_usd"]=req["forecast_usd"]
        maximum=D(req["training"]["train_upper_usd"] if req["training"] else "0")+D(req["sampling_upper_usd"])
        factor=D("1.5") if name in old.FIRST else D(1)
        check(name==req["id"] and req["questions"]==N and req["samples_per_question"]==1
              and req["evaluation_sha256"]==jobs["t3_untuned"]["evaluation_sha256"]
              and req["sampling"]==jobs["t3_untuned"]["sampling"]
              and D(req["forecast_usd"])==maximum and D(req["reservation_usd"])==factor*maximum,
              "Changed evaluation, sample count or admission reserve")
    return output


def schedule(requests):
    entries=[]
    for pos,name in enumerate(ORDER,1):
        req=requests[name]
        source=deepcopy(req)
        source["reservation_usd"]=str(D("1.5")*D(req["forecast_usd"]))
        parent=req.get("source_request_sha256",fingerprint(source))
        entries.append(dict(position=pos,id=name,request_sha256=fingerprint(req),source_request_sha256=parent,
                 prior_queue=name in old.FIRST,conditional=name in T6_IF,
                 optimizer_learning_rate=req["training"]["optimizer"]["lr"] if req["training"] else None,
                 training_usd=req["training"]["train_upper_usd"] if req["training"] else "0",
                 forecast_usd=req["forecast_usd"],reserved_usd=req["reservation_usd"]))
    return dict(protocol=PROTOCOL,protocol_path=TEXT,protocol_sha256=TEXT_SHA,prior_release=patch.ORIGINAL,
                prior_accepted=list(ACCEPTED_OLD),review_required_before="t3_thinking_r_s17",
                review_scope=["recovery v2","t3_thinking_l_s17","service check passes 8a32ae916"],currency="USD",cap=280,
                budget_note=NOTE,note_path=NOTE_PATH,note_sha256=NOTE_SHA,
                reserve_multiplier={"first_six":"1.5","positions_7_to_21":"1","interruptions":"1.5"},
                if_thinking_r_excluded="Skip the corresponding T6 L and continue to the next eligible cell.",
                last_start_pacific="2027-01-03",
                condition="Absolute seed 17 thinking minus concise gain at the default rate is at least 5 pp.",
                default_gain="R minus L on all 1,000 questions using full-output labels.",
                cancelled=["t3_thinking_p_s17","t3_thinking_p_s29"],cancelled_prediction="T3-h",
                admission_order=entries,
                separate_recovery_check=dict(id=fit.TRIAL,reference="t3_concise_l_s17",calls=1,
                    restore_after_step=64,steps=128,sample_count=0,training_usd="0.2494275",reserved_usd="0.37414125"))


def predictions():
    return dict(protocol=PROTOCOL,confidence_pct={"T6-a":80,"T6-b":60,"T6-c":60,"T6-d":70,"T6-e":65},
        gain="R minus L, measured on all 1,000 items with the frozen full-output scorer.",
        rules={"T6-a":"Two-seed mean low-rate concise gain < 0.",
               "T6-b":"Two-seed mean low-rate concise gain minus default concise gain >= 3 pp.",
               "T6-c":"Two-seed mean low-rate concise gain <= -3 pp.",
               "T6-d":"Seed 17 low-rate and default thinking gains have the same sign.",
               "T6-e":"Seed 17 low-rate thinking gain minus low-rate concise gain >= 5 pp.",
               "T3-h":"Not run. Phase 3 and phase 4 were cancelled."},
        interpretation="Report both rates side by side. No test-based rate selection.")


def gain_count(outcomes,block,kind,seed):
    def count(arm):
        x=outcomes[f"{block}_{kind}_{arm}_s{seed}"]
        check(x["questions"]==N and type(x["correct"]) is int and 0<=x["correct"]<=N,
              "Invalid full-output denominator or count")
        return x["correct"]
    return count("r")-count("l")


def condition(outcomes):
    thought=gain_count(outcomes,"t3","thinking",17)
    short=gain_count(outcomes,"t3","concise",17)
    return dict(questions=N,thinking_gain_count=thought,concise_gain_count=short,
                gap_count=thought-short,absolute_gap_pp=abs(thought-short)*100/N,
                triggered=abs(thought-short)*100>=5*N)


def available_condition(outcomes):
    required={f"t3_{k}_{a}_s17" for k in ("thinking","concise") for a in "lr"}
    missing=sorted(required-outcomes.keys())
    if missing:
        return dict(triggered=None,missing=missing)
    return condition(outcomes)


def decisions(outcomes):
    """An omitted or untriggered cell never counts as a failed prediction."""
    trigger=available_condition(outcomes)
    def names(block,kind,seeds):
        return {f"{block}_{kind}_{a}_s{s}" for a in "lr" for s in seeds}
    def gain(block,kind,seed):
        if names(block,kind,[seed])<=outcomes.keys():
            return Fraction(gain_count(outcomes,block,kind,seed),N)
    def mean(block):
        pair=[gain(block,"concise",s) for s in (17,29)]
        return sum(pair)/2 if None not in pair else None
    def diff(x,y):
        return x-y if None not in (x,y) else None
    def pp(x):
        return float(100*x) if x is not None else None
    def sign(x):
        return (x>0)-(x<0)
    low,default=mean("t6"),mean("t3")
    short17=gain("t6","concise",17)
    thinking=gain("t6","thinking",17)
    reference=gain("t3","thinking",17)
    change,gap=diff(low,default),diff(thinking,short17)
    base=names("t6","concise",[17,29])
    need={"T6-a":base,"T6-b":base|names("t3","concise",[17,29]),"T6-c":base,
          "T6-d":set(T6_IF)|names("t3","thinking",[17]),
          "T6-e":set(T6_IF)|names("t6","concise",[17])}
    if trigger["triggered"] is not True:
        check(set(T6_IF).isdisjoint(outcomes),"Unexpected optional when trigger absent")
        if trigger["triggered"] is False:
            del need["T6-d"],need["T6-e"]
    missing={k:sorted(v-outcomes.keys()) for k,v in need.items() if v-outcomes.keys()}
    ans={"T6-a":low<0 if low is not None else None,
         "T6-b":100*change>=3 if change is not None else None,
         "T6-c":100*low<=-3 if low is not None else None,
         "T6-d":sign(thinking)==sign(reference) if None not in (thinking,reference) else None,
         "T6-e":100*gap>=5 if gap is not None else None}
    check(all(ans[k] is None for k in missing),"Decision used incomplete evidence")
    values=dict(default_short_pp=pp(default),lower_short_pp=pp(low),change_pp=pp(change),
                default_thinking17_pp=pp(reference),lower_short17_pp=pp(short17),
                lower_short29_pp=pp(gain("t6","concise",29)),
                lower_thinking17_pp=pp(thinking),lower_difference17_pp=pp(gap))
    status=("not triggered" if trigger["triggered"] is False else
            "evaluated" if thinking is not None else "not executed")
    return dict(condition=trigger,measurements=values,decisions=ans,not_executed=missing,optional_status=status)


def files():
    jobs,_,_=public.manifests()
    requests=inventory(jobs)
    doc={"REQUESTS.json":encode(requests),"ORDER.json":encode(schedule(requests)),
         "PREDICTIONS.json":encode(predictions())}
    doc["BINDINGS.json"]=encode(dict(sources={str(p):sha256_file(p) for p in SOURCES},
            files={k:sha256(v).hexdigest() for k,v in doc.items()},v1=fingerprint(jobs),review=PROTOCOL))
    return doc
