"""Offline T3 description of natural stops and first boxed answers. No sampling client."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from fractions import Fraction
import json
import logging
from pathlib import Path
import re
import sqlite3

from experiments.p012.evaluation import score_answer
from operations.p012 import a11_addendum11_t3 as original
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012 import a11_addendum11_t3_runner as runner
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, sha256

BASE=runner.BASE.parent/"amendment11_addendum11_t3_descriptive_v1"
DEFINITION="f19373e7bbcaa860e0a9504c285ebe4a91efc991"
N=1000


def first_boxed(text):
    """Same opener, brace and empty-value handling as the frozen scorer. No fallback."""
    hit=re.search(r"\\boxed\s*\{",text)
    if hit is None:
        return None
    depth=1
    escaped=False
    for i in range(hit.end(),len(text)):
        c=text[i]
        if not escaped and c=="{":
            depth+=1
        elif not escaped and c=="}":
            depth-=1
            if not depth:
                return text[hit.end():i].strip() or None
        escaped=(not escaped) if c=="\\" else False
    return None


def aggregate(rows):
    check(len(rows)==len({r["uid"] for r in rows})==N,"Expected all 1,000 questions")
    check(all(all(type(r[k]) is bool for k in ("sdk_stop","finished","correct","first_boxed","first_correct"))
              and (not r["finished"] or r["sdk_stop"]) and (not r["first_correct"] or r["first_boxed"])
              for r in rows),"Bad descriptive flags")
    out=dict(questions=N,first_correct=sum(x["first_correct"] for x in rows),
             first_boxed=sum(x["first_boxed"] for x in rows),correct=sum(x["correct"] for x in rows))
    out["first_accuracy"]=out["first_correct"]/N
    for name,key in [("registered","finished"),("natural","sdk_stop")]:
        n=sum(r[key] for r in rows)
        hits=sum(r[key] and r["correct"] for r in rows)
        out[name]=dict(stopped=n,rate=n/N,correct=hits,accuracy=hits/n if n else None)
    return out


def decisions(outcomes):
    """Mean of seedwise rates. The two cases of T3-f use the same primary labels."""
    comparison={}
    for tag in ("registered","natural"):
        means=[]
        diffs=[]
        for seed in (17,29):
            pair=[]
            for arm in ("l","r"):
                row=outcomes[f"t3_thinking_{arm}_s{seed}"]
                v=row[tag]
                n,hits=v["stopped"],v["correct"]
                check(row["questions"]==N and 0<=hits<=n<=N,"Invalid conditional accuracy counts")
                if arm=="l":
                    means.append(Fraction(n,N))
                pair.append(Fraction(hits,n) if n else None)
            if None not in pair:
                diffs.append(pair[1]-pair[0])
        avg=sum(means)/2
        gain=sum(diffs)/2 if len(diffs)==2 else None
        comparison[tag]=dict(mean_l_rate_pct=float(100*avg),
                             conditional_gain_pp=float(100*gain) if gain is not None else None,
                             decisions={"T3-b":100*avg<70,"T3-f":100*gain<=3 if gain is not None else None})
    comparison["changed"]=[k for k in ("T3-b","T3-f")
        if comparison["natural"]["decisions"][k]!=comparison["registered"]["decisions"][k]]
    return comparison


def inputs(name):
    check(re.fullmatch(r"t3_(untuned|(concise|thinking|long)_[lrp]_s(17|29))",name),
          "Only formal T3 cells are eligible")
    folder=runner.BASE/name
    jobs,roster,cards=public.manifests()
    check(name in jobs,"Not a registered T3 cell")
    reference=public.cell(name,jobs,roster,cards)
    git=original.data.teacher.t0.git
    rev=git("log","-1","--format=%H",original.ORIGIN,"--",str(folder/"RESULT.json")).decode().strip()
    paths=[folder/"RESULT.json",folder/"OBSERVATIONS.jsonl",folder/"REQUEST.json"]
    if name!="t3_untuned":
        paths.append(folder/"TRAINING.jsonl")
        git("merge-base","--is-ancestor",DEFINITION,rev)
    original.at_release(rev,paths)
    original.at_release(DEFINITION,[BASE/"README.md"])
    return reference,public.rows(folder/"OBSERVATIONS.jsonl"),rev


def derive(name,journal=None):
    from tml_renderers import renderers
    reference,primary,rev=inputs(name)
    source=runner.d.source
    labels={x["id"]:x["gold"] for x in source.jsonl(source.checked(*source.MATH[5000]))}
    tk=renderers.Inkling2().tokenizer
    path=journal or original.io.WORK/(name+".sqlite")
    check(path.is_file() and not path.is_symlink(),"Missing private journal")
    flags=[]
    hist=Counter()
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        for i,row in enumerate(primary):
            raw,h=db.execute("SELECT response,response_sha FROM jobs WHERE id=?",(f"eval_{i:04d}",)).fetchone()
            check(sha256(raw).hexdigest()==h==row["response_sha256"],"Wrong stored response")
            reply=json.loads(raw)
            ids=reply["tokens"]
            check(fingerprint(ids)==row["completion_sha256"] and row["completion_tokens"]==len(ids)
                  and row["terminal"]==(ids[-1:]==[200006]) and row["sdk_stop"]==(reply["stop_reason"]=="stop")
                  and row["finished"]==(row["terminal"] and row["sdk_stop"]), "Termination mismatch")
            if row["sdk_stop"]:
                hist[str(ids[-1]) if ids else "empty"]+=1
            first=first_boxed(tk.decode(ids))
            first_ok=score_answer(first,labels[row["uid"]],"math")
            flags.append(dict(uid=row["uid"],seed=row["seed"],completion_sha256=row["completion_sha256"],
                          sdk_stop=row["sdk_stop"],finished=row["finished"],correct=row["correct"],
                          first_boxed=first is not None,first_correct=first_ok))
    stats=aggregate(flags)
    check(stats["registered"]["stopped"]==reference["finished"]
          and stats["registered"]["correct"]==reference["finished_correct"]
          and stats["correct"]==reference["correct"] and sum(hist.values())==stats["natural"]["stopped"],
          "Primary labels changed")
    report=dict(id=name,definition=DEFINITION,primary_commit=rev,summary=stats,
                observation_sha256=fingerprint(flags),additional_service_requests=0)
    if name=="t3_untuned":
        report["sdk_stop_final_token_counts"]=dict(hist)
    return {"SUMMARY.json":encode(report),"FLAGS.jsonl":original.data.lines(flags)}


def verify(name):
    reference,primary,rev=inputs(name)
    folder=BASE/name
    data=public.read(folder/"SUMMARY.json")
    rows=public.rows(folder/"FLAGS.jsonl")
    check(data["id"]==name and data["definition"]==DEFINITION and data["primary_commit"]==rev
          and data["additional_service_requests"]==0 and fingerprint(rows)==data["observation_sha256"]
          and data["summary"]==aggregate(rows) and all(all(r[k]==p[k] for k in
          ("uid","seed","completion_sha256","sdk_stop","finished","correct"))
          for r,p in zip(rows,primary,strict=True)),"Inconsistent descriptive records")
    if name=="t3_untuned":
        hist=data["sdk_stop_final_token_counts"]
        check(sum(hist.values())==data["summary"]["natural"]["stopped"]
              and hist.get("200006",0)==reference["finished"],"Wrong terminal-token histogram")
    return data


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("derive","verify","replay"))
    parser.add_argument("--cell",required=True)
    parser.add_argument("--journal",type=Path)
    args=parser.parse_args()
    if args.action=="derive":
        original.publishable(BASE/args.cell,derive(args.cell,args.journal))
    if args.action=="replay":
        original.data.check_files(BASE/args.cell,derive(args.cell,args.journal))
    print(json.dumps(verify(args.cell)))
