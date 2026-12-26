"""T3 and T6 exact count comparisons. Verification of complete public evidence only."""
from __future__ import annotations

from decimal import Decimal as D
from fractions import Fraction

from operations.p012 import a11_addendum11_t3_analysis as primary
from operations.p012 import a11_addendum11_t3_descriptive as desc
from operations.p012 import a11_addendum12_runtime as rt
from operations.p012 import a11_addendum12_plan as plan
from operations.p012.a11_addendum11_pilot_data import check


def gain(rows,kind,seed):
    return Fraction(plan.gain_count(rows,"t3",kind,seed),plan.N)


def t3(rows,description):
    """Use the registered sensitivity function for a, c and d. Compare both stop definitions."""
    registered=set(plan.old.FIRST+plan.T3_CONTROLS+plan.T3_OTHER)
    check(registered.issubset(rows) and set(description)==registered,"Incomplete default-rate results")
    for name in registered:
        row,extra=rows[name],description[name]
        check(extra["questions"]==row["questions"]==plan.N and extra["correct"]==row["correct"]
              and extra["registered"]["stopped"]==row["finished"]
              and extra["registered"]["correct"]==row["finished_correct"],"Changed descriptive denominator")
    sensitivity=primary.sensitivity(rows)
    termination=desc.decisions(description)
    gains={k:{str(s):gain(rows,k,s) for s in (17,29)} for k in ("concise","long","thinking")}
    mean={k:sum(pair.values())/2 for k,pair in gains.items()}
    p_r=Fraction(sum(rows[f"t3_concise_p_s{s}"]["correct"]-rows[f"t3_concise_r_s{s}"]["correct"]
                        for s in (17,29)),2*plan.N)
    bounds=sorted((mean["thinking"],mean["concise"]))
    decisions={**sensitivity["full"]["decisions"],**termination["registered"]["decisions"],
               "T3-e":bounds[0]<=mean["long"]<=bounds[1],"T3-g":100*p_r>=3,"T3-h":None}
    return dict(primary_decisions=decisions,cancelled=["T3-h"],sensitivity=sensitivity,
                stopping=termination,concise_p_minus_r_pp=float(100*p_r),
                mean_gain_pp={k:float(100*x) for k,x in mean.items()},
                gain_pp={k:{s:float(100*y) for s,y in v.items()} for k,v in gains.items()},
                long_tied_with_endpoint=mean["long"] in bounds)


def analyze(jobset,release,*,include_t6=True):
    rows={}
    descriptive={}
    sources={}
    cost=D(0)
    for name in plan.ORDER:
        if name.startswith("t6_") and not include_t6:
            continue
        if name in plan.T6_IF and not plan.condition(rows)["triggered"]:
            check(not (rt.destination(name)/"RESULT.json").exists(),"Unexpected conditional fit")
            continue
        rows[name],sources[name]=rt.cell(name,jobset,release)
        receipt=rt.public.read(rt.destination(name)/"RESULT.json")
        cost+=D(receipt.get("total_including_interruptions_uncached_upper_usd",receipt["uncached_upper_usd"]))
        if name.startswith("t3_"):
            descriptive[name]=desc.verify(name)["summary"]
    out=dict(review="pending",release=release,source_revisions=sources,results=rows,
             t3=t3(rows,descriptive),descriptive=descriptive,cells_uncached_upper_usd=str(cost))
    if include_t6:
        out["t6"]=plan.decisions(rows)
    return out


def summary(doc):
    def pct(value):
        return "undefined" if value is None else f"{100*value:.2f}%"
    def verdict(flag):
        return "undefined" if flag is None else ("yes" if flag else "no")
    lines=["# Inkling results pending independent review","",
           "Primary accuracy uses the last boxed answer over all 1,000 responses. "
           "The registered finish flag requires an SDK stop and token 200006. Natural stop counts any SDK stop. "
           "Each conditional accuracy uses its own cell and stop definition.",
           "", "The [common training set](../../amendment11_addendum11_t3_results_v1/README.md) favors easier "
           "questions because long thinking traces can exceed the context limit. The three 512-question "
           "training sets use exactly the same parents. The larger short-rewrite arm includes the 187 skipped parents.",
           "", "| Request | Last box | First box | Body | Registered finish | Natural stop | Accuracy given finish | Accuracy given natural stop |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name in plan.ORDER:
        if name not in doc["results"]:
            continue
        a=doc["results"][name]
        b=doc["descriptive"].get(name)
        folder=rt.destination(name)
        link=f"../../{folder.parent.name}/{name}/RESULT.json"
        first=pct(b["first_accuracy"]) if b else "—"
        natural=pct(b["natural"]["rate"]) if b else "—"
        conditional=pct(b["natural"]["accuracy"]) if b else "—"
        lines.append(f"| [{name}]({link}) | {pct(a['accuracy'])} | {first} | {pct(a['body_accuracy'])} | "
                     f"{pct(a['finish_rate'])} | {natural} | {pct(a['accuracy_given_finished'])} | {conditional} |")
    t=doc["t3"]
    lines+=["","## Default rate","",
            "| Prediction | Registered | Natural stop | Body only |","|---|---|---|---|"]
    for k,v in sorted(t["primary_decisions"].items()):
        body=t["sensitivity"]["body"]["decisions"]
        alt=t["stopping"]["natural"]["decisions"]
        lines.append(f"| {k} | {'cancelled' if k=='T3-h' else verdict(v)} | "
                     f"{verdict(alt[k]) if k in alt else '—'} | {verdict(body[k]) if k in body else '—'} |")
    for definition in ("registered","natural"):
        result=t["stopping"][definition]
        diff=result["conditional_gain_pp"]
        display="undefined" if diff is None else f"{diff:+.2f} pp"
        lines.extend(["",f"Under the {definition} rule, thinking L ended at a mean rate of "
                      f"{result['mean_l_rate_pct']:.2f}%. The mean conditional R minus L difference was {display}."])
    if "t6" in doc:
        m=doc["t6"]["measurements"]
        lines+=["","## Learning-rate comparison","",
                "Gains are R minus L in percentage points. The test results never select the rate.","",
                "| Solution and training seeds | 4.725e-4 | 1.575e-4 |","|---|---:|---:|",
                f"| Short rewrite, mean over 17 and 29 | {m['default_short_pp']:+.2f} | {m['lower_short_pp']:+.2f} |"]
        lower=m["lower_thinking17_pp"]
        short=t["gain_pp"]["concise"]["17"]
        low="not triggered" if lower is None else f"{lower:+.2f}"
        lines.extend([f"| Short rewrite, 17 | {short:+.2f} | {m['lower_short17_pp']:+.2f} |",
                      f"| Thinking, 17 | {m['default_thinking17_pp']:+.2f} | {low} |",
                      "","| Prediction | Decision |","|---|---|"])
        for k,v in sorted(doc["t6"]["decisions"].items()):
            lines.append(f"| {k} | {'not triggered' if v is None else verdict(v)} |")
    lines+=["","[Exact counts, contrasts, both stop definitions and all source revisions](ANALYSIS.json)"]
    return "\n".join(lines)+"\n"
