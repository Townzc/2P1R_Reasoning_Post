"""Exact T3 and T6 comparisons with per-prediction handling of documented omissions."""
from __future__ import annotations

from decimal import Decimal as D
from fractions import Fraction

from operations.p012 import a11_addendum11_t3_analysis as primary
from operations.p012 import a11_addendum11_t3_descriptive as desc
from operations.p012 import a11_addendum12_runtime as rt
from operations.p012 import a11_addendum12_descriptive as description
from operations.p012 import a11_addendum12_plan as plan
from operations.p012.a11_addendum11_pilot_data import check


SEEDS=(17,29)
KINDS=("concise","long","thinking")


def ids(kind,arms="lr"):
    return {f"t3_{kind}_{a}_s{s}" for a in arms for s in SEEDS}


def pp(gain):
    return float(gain*100) if gain is not None else None


def paired(rows,kind,seed,key="correct",arms="rl"):
    names=[f"t3_{kind}_{a}_s{seed}" for a in arms]
    if not all(n in rows for n in names):
        return None
    x,y=(rows[n][key] for n in names)
    check(all(type(v) is int and 0<=v<=plan.N for v in (x,y)),"Bad outcome counts")
    return Fraction(x-y,plan.N)


def mean(pair):
    return sum(pair.values())/2 if None not in pair.values() else None


def sensitivity(rows):
    if (ids("thinking")|ids("concise"))<=rows.keys():
        return primary.sensitivity(rows)
    out={}
    for mode,key in (("full","correct"),("body","body_correct")):
        a,c=(mean({s:paired(rows,k,s,key) for s in SEEDS}) for k in ("thinking","concise"))
        diff=a-c if None not in (a,c) else None
        decisions={"T3-a":100*a>=3 if a is not None else None,
                   "T3-c":100*c<=-3 if c is not None else None,
                   "T3-d":100*diff>=8 if diff is not None else None}
        out[mode]=dict(thinking_pp=pp(a),concise_pp=pp(c),difference_pp=pp(diff),decisions=decisions)
    out["changed"]=[k for k,v in out["full"]["decisions"].items() if out["body"]["decisions"][k]!=v]
    return out


def stopping(description):
    if ids("thinking")<=description.keys():
        return desc.decisions(description)
    # T3-b needs both L cells, even if R ran out of budget. T3-f needs all four.
    out={}
    for label in ("registered","natural"):
        left=ids("thinking","l")
        avg=None
        if left<=description.keys():
            counts=[description[k][label]["stopped"] for k in left]
            check(all(0<=x<=plan.N for x in counts),"Invalid stopping counts")
            avg=Fraction(sum(counts),2*plan.N)
        out[label]=dict(mean_l_rate_pct=pp(avg),conditional_gain_pp=None,
                        decisions={"T3-b":100*avg<70 if avg is not None else None,"T3-f":None})
    out["changed"]=[k for k,v in out["registered"]["decisions"].items() if out["natural"]["decisions"][k]!=v]
    return out


def t3(rows,description):
    """Keep each independent prediction evaluable. Never impute an absent second seed."""
    expected={n for n in plan.ORDER if n.startswith("t3_")}
    present=expected.intersection(rows)
    check(set(description)==present,"Missing descriptive evidence for an observed result")
    for name in present:
        row,extra=rows[name],description[name]
        check(extra["questions"]==row["questions"]==plan.N and extra["correct"]==row["correct"]
              and extra["registered"]["stopped"]==row["finished"]
              and extra["registered"]["correct"]==row["finished_correct"],"Changed descriptive denominator")
    a,c=ids("thinking"),ids("concise")
    needs={"T3-a":a,"T3-b":ids("thinking","l"),"T3-c":c,"T3-d":a|c,"T3-e":a|c|ids("long"),
           "T3-f":a,"T3-g":ids("concise","pr")}
    absent={k:sorted(v-present) for k,v in needs.items() if v-present}
    scores=sensitivity(rows)
    termination=stopping(description)
    gains={k:{str(s):paired(rows,k,s) for s in SEEDS} for k in KINDS}
    avg={k:mean(pair) for k,pair in gains.items()}
    same_size={str(s):paired(rows,"concise",s,arms="pr") for s in SEEDS}
    p_r=mean(same_size)
    e=tie=None
    if "T3-e" not in absent:
        bounds=sorted((avg["thinking"],avg["concise"]))
        e=bounds[0]<=avg["long"]<=bounds[1]
        tie=avg["long"] in bounds
    decisions={**scores["full"]["decisions"],**termination["registered"]["decisions"],
               "T3-e":e,"T3-g":100*p_r>=3 if p_r is not None else None,"T3-h":None}
    check(all(decisions[k] is None for k in absent),"Decision used incomplete evidence")
    return dict(primary_decisions=decisions,cancelled=["T3-h"],not_executed=absent,sensitivity=scores,
                stopping=termination,concise_p_minus_r_pp=pp(p_r),
                concise_p_minus_r_by_seed_pp={s:pp(x) for s,x in same_size.items()},
                mean_gain_pp={k:pp(x) for k,x in avg.items()},
                gain_pp={k:{s:pp(y) for s,y in v.items()} for k,v in gains.items()},
                long_tied_with_endpoint=tie)


def exclusions(requests):
    records={}
    for file in plan.EXCLUSIONS.glob("*.json"):
        check(not file.is_symlink() and file.stem in requests,"Unknown budget exclusion")
        name=file.stem
        records[name]=plan.validate_decline(name,rt.public.read(file),requests)
    return records


def analyze(jobset,release,*,include_t6=True):
    """Public replay. A missing folder is never evidence that a job was unaffordable."""
    rows,descriptive,sources,skips={},{},{},{}
    declined=exclusions(jobset[0])
    cost=D(0)
    for name in plan.ORDER:
        if name.startswith("t6_") and not include_t6:
            continue
        folder=rt.destination(name)
        result=folder/"RESULT.json"
        reason=None
        if name in plan.T6_IF:
            trigger=plan.available_condition(rows)
            if trigger["triggered"] is not True:
                reason=dict(reason="not triggered" if trigger["triggered"] is False else "trigger unavailable",
                            missing=trigger.get("missing",[]))
            elif name==plan.T6_IF[1] and plan.T6_IF[0] in declined:
                reason=dict(reason="not executed (budget for paired R)",depends_on=plan.T6_IF[0])
        if name in declined:
            check(reason is None,"A conditional skip cannot also be a budget exclusion")
            reason=declined[name]
        if reason is not None:
            check(not result.exists() and not (folder/"OBSERVATIONS.jsonl").exists(),"Unexpected excluded fit")
            skips[name]=reason
            continue
        check(result.is_file(),"Missing result without an exclusion record for "+name)
        rows[name],sources[name]=rt.cell(name,jobset,release)
        receipt=rt.public.read(result)
        cost+=D(receipt.get("total_including_interruptions_uncached_upper_usd",receipt["uncached_upper_usd"]))
        if name.startswith("t3_"):
            descriptive[name]=description.verify(name,jobset,release,published=True)["summary"]
    out=dict(review="pending",release=release,source_revisions=sources,results=rows,
             t3=t3(rows,descriptive),descriptive=descriptive,cells_uncached_upper_usd=str(cost),skipped=skips)
    if include_t6:
        out["t6"]=plan.decisions(rows)
    return out


def summary(doc):
    def pct(value):
        return "undefined" if value is None else f"{100*value:.2f}%"
    def number(value):
        return "—" if value is None else f"{value:+.2f}"
    def verdict(flag):
        return "undefined" if flag is None else ("yes" if flag else "no")
    lines=["# Inkling results pending independent review","",
           "Primary accuracy uses the last boxed answer over all 1,000 responses. "
           "The registered finish flag requires an SDK stop and token 200006. Natural stop counts any SDK stop. "
           "Each conditional accuracy uses its own cell and stop definition.","",
           "The [common training set](../../amendment11_addendum11_t3_results_v1/README.md) favors easier "
           "questions because long thinking traces can exceed the context limit. The three 512-question "
           "training sets use exactly the same parents. The larger short-rewrite arm includes the 187 skipped parents.",
           "", "| Request | Last box | First box | Body | Boxed | Mean output tokens | Registered finish | Natural stop | Accuracy given finish | Accuracy given natural stop |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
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
                     f"{pct(a['boxed_rate'])} | {a['mean_output_tokens']:,.2f} | {pct(a['finish_rate'])} | "
                     f"{natural} | {pct(a['accuracy_given_finished'])} | {conditional} |")
    lines+=["","The untuned model never ended with token 200006. Its 312 natural stops all ended with token 199999.",
            "",f"The listed cells cost at most USD {doc['cells_uncached_upper_usd']} before caching discounts, "
            "including any separately charged interrupted work."]
    if doc["skipped"]:
        lines+=["","## Cells without a result","","| Request | Reason | Settled USD | Active holds USD | Required USD |",
                "|---|---|---:|---:|---:|"]
        for name,row in doc["skipped"].items():
            label="not executed (budget)" if "settled_usd" in row else row["reason"]
            lines.append(f"| {name} | {label} | {row.get('settled_usd','—')} | "
                         f"{row.get('outstanding_usd','—')} | {row.get('reserve_usd','—')} |")
    t=doc["t3"]
    lines+=["","## Default rate","",
            "Gains are R minus L in percentage points unless indicated. A two-seed decision requires both seeds. "
            "A zero conditional denominator is undefined.","",
            "| Contrast | 17 | 29 | Mean |","|---|---:|---:|---:|"]
    for label,pair,avg in [(k,t["gain_pp"][k],t["mean_gain_pp"][k]) for k in KINDS]+[
            ("concise P minus R",t["concise_p_minus_r_by_seed_pp"],t["concise_p_minus_r_pp"])]:
        lines.append(f"| {label} | {number(pair['17'])} | {number(pair['29'])} | {number(avg)} |")
    lines+=["","| Prediction | Registered | Natural stop | Body only |","|---|---|---|---|"]
    for k,v in sorted(t["primary_decisions"].items()):
        body=t["sensitivity"]["body"]["decisions"]
        alt=t["stopping"]["natural"]["decisions"]
        def show(value):
            if k=="T3-h":
                return "cancelled"
            return "not executed (budget)" if k in t["not_executed"] else verdict(value)
        lines.append(f"| {k} | {show(v)} | {show(alt[k]) if k in alt else '—'} | "
                     f"{show(body[k]) if k in body else '—'} |")
    for definition in ("registered","natural"):
        result=t["stopping"][definition]
        rate,diff=result["mean_l_rate_pct"],result["conditional_gain_pp"]
        if rate is not None:
            display=("not evaluated" if "T3-f" in t["not_executed"] else
                     "undefined" if diff is None else f"{diff:+.2f} pp")
            lines+=["",f"Under the {definition} rule, thinking L ended at a mean rate of "
                    f"{rate:.2f}%. The mean conditional R minus L difference was {display}."]
    if "t6" in doc:
        u=doc["t6"]
        m=u["measurements"]
        lines+=["","## Learning-rate comparison","",
                "The two rates were fixed before the comparisons. Test scores never select the rate.","",
                "| Solution and training seeds | 4.725e-4 | 1.575e-4 |","|---|---:|---:|",
                f"| Short rewrite, mean over 17 and 29 | {number(m['default_short_pp'])} | {number(m['lower_short_pp'])} |"]
        for seed in ("17","29"):
            lines.append(f"| Short rewrite, {seed} | {number(t['gain_pp']['concise'][seed])} | "
                         f"{number(m['lower_short'+seed+'_pp'])} |")
        lines+=[f"| Thinking, 17 | {number(m['default_thinking17_pp'])} | {number(m['lower_thinking17_pp'])} |",
                "","| Prediction | Decision |","|---|---|"]
        for k,v in sorted(u["decisions"].items()):
            detail=("not executed (budget)" if k in u["not_executed"] else
                    "not triggered" if v is None else verdict(v))
            lines.append(f"| {k} | {detail} |")
    lines+=["","The [step-64 check](../../amendment11_addendum11_t3_recovery_v1/service_check/ACCEPTANCE.json) "
            "passed its prespecified tolerance. The two training traces differed from update 2 onward. "
            "A fixed training seed does not guarantee identical losses on this service.",
            "","[Exact counts, contrasts, both stop definitions and all source revisions](ANALYSIS.json)"]
    return "\n".join(lines)+"\n"
