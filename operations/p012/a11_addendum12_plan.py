"""Frozen v2 queue, predeclared T6 checks and order. Reuse all registered T3 data."""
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
PACKET = ROOT/"amendment11_addendum12_review_v1"
RESULTS = ROOT/"amendment11_addendum12_results_v1"
PROTOCOL = patch.AUDIT
TEXT = "audit/claude/20261225i/P012_AMENDMENT_11_ADDENDUM_12.md"
TEXT_SHA = "2d533cad5e4d08d9894fc85da418cf818cf54c4bc74c03510ebc85449a61bc53"
T3_CONTROLS = ("t3_thinking_r_s17","t3_concise_p_s17","t3_thinking_l_s29","t3_thinking_r_s29")
T6_IF = ("t6_thinking_l_s17","t6_thinking_r_s17")
T3_OTHER = ("t3_concise_l_s29","t3_concise_r_s29","t3_concise_p_s29","t3_long_l_s29","t3_long_r_s29")
T6_FIXED = ("t6_concise_l_s17","t6_concise_r_s17","t6_concise_l_s29","t6_concise_r_s29")
ORDER = old.FIRST+T3_CONTROLS+T6_IF+T3_OTHER+T6_FIXED
SOURCES = [*patch.SOURCES,*[Path("operations/p012")/("a11_addendum12"+x+".py")
          for x in ("_plan","_runtime","_analysis","_check","_fit","_io","_probe","")],
           Path("operations/p012/a11_addendum11_t3_descriptive.py"),
           *[Path("tests")/(x+".py") for x in ("test_p012_a11_addendum12","test_p012_a11_addendum12_check",
                                                "test_p012_a11_addendum11_t3_descriptive")]]
ACCEPTED_OLD = (patch.ORIGINAL,trial_check.PATCH)
RATE = fit.LOW_RATE
N = 1000


def previous_allowed(name, revision, release):
    return revision==release or (name in old.FIRST and revision in ACCEPTED_OLD)


def check_protocol():
    git=patch.original.data.teacher.t0.git
    git("merge-base","--is-ancestor",PROTOCOL,"origin/claude/audit")
    check(sha256(git("show",PROTOCOL+":"+TEXT)).hexdigest()==TEXT_SHA,"Addendum 12 changed")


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
        check(name==req["id"] and req["questions"]==N and req["samples_per_question"]==1
              and req["evaluation_sha256"]==jobs["t3_untuned"]["evaluation_sha256"]
              and req["sampling"]==jobs["t3_untuned"]["sampling"]
              and D(req["reservation_usd"])==D("1.5")*D(req["forecast_usd"]),
              "Changed evaluation, sample count or admission reserve")
    return output


def schedule(requests):
    entries=[]
    for pos,name in enumerate(ORDER,1):
        req=requests[name]
        entries.append(dict(position=pos,id=name,request_sha256=fingerprint(req),
                 prior_queue=name in old.FIRST,conditional=name in T6_IF,
                 optimizer_learning_rate=req["training"]["optimizer"]["lr"] if req["training"] else None,
                 training_usd=req["training"]["train_upper_usd"] if req["training"] else "0",
                 forecast_usd=req["forecast_usd"],reserved_usd=req["reservation_usd"]))
    return dict(protocol=PROTOCOL,protocol_path=TEXT,protocol_sha256=TEXT_SHA,prior_release=patch.ORIGINAL,
                prior_accepted=list(ACCEPTED_OLD),review_required_before="t3_thinking_r_s17",
                review_scope=["recovery v2","t3_thinking_l_s17","service check passes 8a32ae916"],currency="USD",cap=280,
                reserve_multiplier="1.5",last_start_pacific="2027-01-03",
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


def decisions(outcomes):
    """An omitted optional pair never counts as a failed scientific prediction."""
    trigger=condition(outcomes)
    def mean_gain(block):
        return Fraction(sum(gain_count(outcomes,block,"concise",s) for s in (17,29)),2*N)
    low,default=mean_gain("t6"),mean_gain("t3")
    short17=Fraction(gain_count(outcomes,"t6","concise",17),N)
    ans={"T6-a":low<0,"T6-b":100*(low-default)>=3,"T6-c":100*low<=-3,
         "T6-d":None,"T6-e":None}
    values=dict(default_short_pp=float(100*default),lower_short_pp=float(100*low),
                change_pp=float(100*(low-default)),default_thinking17_pp=trigger["thinking_gain_count"]*100/N,
                lower_short17_pp=float(100*short17),lower_thinking17_pp=None,lower_difference17_pp=None)
    check(all((k in outcomes)==trigger["triggered"] for k in T6_IF),
          "Optional T6 pair does not follow its predeclared condition")
    if trigger["triggered"]:
        thinking=Fraction(gain_count(outcomes,"t6","thinking",17),N)
        def sign(x):return (x>0)-(x<0)
        ans["T6-d"]=sign(thinking)==sign(trigger["thinking_gain_count"])
        ans["T6-e"]=100*(thinking-short17)>=5
        values.update(lower_thinking17_pp=float(100*thinking),lower_difference17_pp=float(100*(thinking-short17)))
    return dict(condition=trigger,measurements=values,decisions=ans,
                optional_status="evaluated" if trigger["triggered"] else "not triggered")


def files():
    jobs,_,_=public.manifests()
    requests=inventory(jobs)
    doc={"REQUESTS.json":encode(requests),"ORDER.json":encode(schedule(requests)),
         "PREDICTIONS.json":encode(predictions())}
    doc["BINDINGS.json"]=encode(dict(sources={str(p):sha256_file(p) for p in SOURCES},
            files={k:sha256(v).hexdigest() for k,v in doc.items()},v1=fingerprint(jobs),review=PROTOCOL))
    return doc
