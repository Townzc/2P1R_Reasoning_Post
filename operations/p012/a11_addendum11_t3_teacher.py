"""T3 common-512 teacher. Reuse the accepted pilot, never generate phase 3 data."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack, closing
from decimal import Decimal as D
import json
from pathlib import Path
import sqlite3

from operations.p012 import a11_addendum11_t1p as t0
from operations.p012 import a11_addendum11_pilot as pilot
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_t3_scoring as scoring
from operations.p012.a11_addendum11_pilot_data import check, fingerprint, sha256_file

AUDIT = "68dd15fc7d3008a4daf5803874382d27ec0bd43a"
TARGET = "e105faec267569976e1faca1d43f066a3fdda5d1"
SCORING = "9ad01e8f29dfc6da88ffcb411cab90e1fb0199d7"
REVIEW = d.source.REPORT/"amendment11_addendum11_review_v1"
COMMON = 512
PLAN = io.WORK/"TEACHER_PLAN.json"
RESULT = io.WORK/"TEACHER_RESULT.json"


def pinned(path, revision):
    path = Path(path)
    if path.is_absolute():
        path = path.relative_to(Path.cwd())
    data = t0.git("show",f"{revision}:{path}")
    check(path.is_file() and not path.is_symlink() and data==path.read_bytes(), "Frozen T3 artifact changed")
    return data


def review():
    _, t0_record = t0.review()
    t0.git("merge-base","--is-ancestor",AUDIT,"origin/claude/audit")
    t0.git("merge-base","--is-ancestor",SCORING,"HEAD")
    verdict = t0.git("show",AUDIT+":audit/claude/20261225f/VERDICT_ADDENDUM11.json")
    doc = json.loads(verdict)
    check(doc["verdict"]=="accepted" and doc["target_commit"]==TARGET and doc["packet"]=="T3"
          and t0_record["commit"]==AUDIT, "Unexpected T0 or T3 verdict")
    for module in (pilot,d):
        pinned(module.__file__,TARGET)
    pinned(scoring.__file__,SCORING)
    return dict(audit=AUDIT,verdict_sha256=d.sha256(verdict).hexdigest(),pilot=TARGET,
                t0=t0_record,scoring_commit=SCORING)


def parents():
    order = d.source.jsonl(d.source.checked(d.ORDER,d.ORDER_SHA))
    long, concise = [d.source.jsonl(t0.DATA/(name+".jsonl")) for name in ("long","concise")]
    check(len(order)==6123 and len(long)==len(concise)==4096, "Wrong T0 population")
    tests = d.source.jsonl(d.source.checked(*d.source.MATH[5000]))
    def match_key(s):
        return "".join(s.split())
    test_ids = {r["id"] for r in tests}
    test_texts = {match_key(r["problem"]) for r in tests}
    rows = []
    for rank,(r,c) in enumerate(zip(long,concise,strict=True),1):
        i = r["provenance"]["question_number"]
        check(1<=i<=len(order), "Wrong source index")
        orig = order[i-1]
        check(all(r[k]==c[k]==orig[k] for k in ("parent_id","raw_problem","problem","gold"))
              and r["problem"]==d.prompt_text(r["raw_problem"],"omi2"), "Invalid parent pairing")
        check(r["parent_id"] not in test_ids and match_key(r["raw_problem"]) not in test_texts,
              "Training problem overlaps MATH test set")
        rows.append(dict(rank=rank,index=i,uid=r["parent_id"],problem=r["problem"],gold=r["gold"],
                         concise=c["solution"],long=r["solution"],raw_key=fingerprint(match_key(r["raw_problem"]))))
    indices = [r["index"] for r in rows]
    check(len({r["uid"] for r in rows})==4096 and indices==sorted(set(indices)), "Duplicate or shuffled T0 id")
    return rows


def prepare():
    decisions = review()
    rows = parents()
    original,fmt,prior,tests = d.prepare()
    original["runner_sha256"] = sha256_file(Path(pilot.__file__))
    published = json.loads(pinned(REVIEW/"PILOT.json",TARGET))
    result = json.loads((pilot.WORK/"RESULT.json").read_bytes())
    check(published["original_result_sha256"]==fingerprint(result)
          and published["plan_sha256"]==fingerprint(original)
          and original["eval_ids"]==json.loads(pinned(REVIEW/"EVALUATION.json",TARGET))["questions"],
          "Changed pilot or test bindings")
    for old,r in zip(prior,rows[:64],strict=True):
        check(all(old[k]==r[k] for k in ("index","uid","problem","long","concise","gold")),
              "Pilot no longer matches T0 prefix")
    uri = (pilot.WORK/pilot.JOURNAL).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db, ExitStack() as stack:
        paired,generation = pilot.generate(pilot.Journal(db,None,stack,original),fmt,prior)
    check(generation==published["generation"] and len(paired)==53 and len(generation["attempts"])==126,
          "Pilot teacher replay mismatch")
    kept = {r["uid"]:(item,n) for r,item,n in paired}
    plan = dict(review=decisions,teacher=d.TEACHER,model=d.STUDENT,original_plan_sha256=fingerprint(original),
                pilot_result_sha256=fingerprint(result),pilot_parents=64,pilot_qualified=len(kept),
                pilot_attempts=len(generation["attempts"]),pilot_cap=d.LIMIT,source_order_sha256=d.ORDER_SHA,
                common=COMMON,first_new_rank=65,wave=io.WAVE,max_attempts=4,protocol=d.PROTOCOL,
                versions=d.VERSIONS,parameters=dict(d.parameters(0,True),max_tokens=io.TEACHER_LIMIT),
                seed_formula="30000 + 4 * one_based_original_source_index + attempt (1..4)",
                program_sha256={p.name:sha256_file(p) for p in map(Path,(__file__,io.__file__,io.ledger.__file__))})
    return plan,fmt,rows,kept,tests


def collect(journal, fmt, rows, kept, target=COMMON):
    accepted = dict(kept)
    check(len(accepted)<=target<=COMMON and set(accepted)<={r["uid"] for r in rows[:64]},
          "Invalid starting pilot set")
    cursor,attempts,receipts = 64,[],[]
    while len(accepted)<target:
        # Even an all-success wave cannot send a request beyond the 512th eligible parent.
        batch = rows[cursor:cursor+min(io.WAVE,target-len(accepted))]
        check(batch, "T0 exhausted before the common set was complete")
        start_rank = cursor+1
        cursor += len(batch)
        for r in batch:
            r["prompt"] = fmt.prompt(r["problem"],True)
        for attempt in range(1,5):
            pending = [r for r in batch if r["uid"] not in accepted]
            if not pending:
                break
            requests = [(f"q{r['index']}_a{attempt}",r["prompt"],30000+4*r["index"]+attempt) for r in pending]
            key = f"a11_11_t3_teacher_{start_rank:04d}_a{attempt}"
            answers,_,receipt = journal.sample(requests,teacher=True,reservation=key)
            receipts.append(receipt)
            for r,(_,ids,seed),answer in zip(pending,requests,answers,strict=True):
                state,item = fmt.judge(r,answer)
                tokens = answer["tokens"]
                attempts.append(dict(uid=r["uid"],rank=r["rank"],index=r["index"],attempt=attempt,seed=seed,
                                     prefill=len(ids),prefix_sha256=fingerprint(ids),state=state,tokens=len(tokens),
                                     terminal=tokens[-1:]==[d.TSTOP],stop_reason=answer["stop_reason"],
                                     response_sha256=fingerprint(answer),reservation=key))
                if item is not None:
                    accepted[r["uid"]] = (item,len(tokens)-int(tokens[-1:]==[d.TSTOP]))
            if journal.live:
                print(json.dumps(dict(through=cursor,attempt=attempt,completed=len(attempts),
                                      accepted=len(accepted),wave_usd=receipt["uncached_upper_usd"])),flush=True)
    ordered = [r["uid"] for r in rows[:cursor] if r["uid"] in accepted]
    check(len(ordered)==target and rows[cursor-1]["uid"] in accepted, "Incorrect selection boundary")
    result = dict(through=cursor,selected=ordered,counts=dict(Counter(a["state"] for a in attempts)),
                  attempts=attempts,receipts=receipts,student_training_sha256=fingerprint([accepted[u][0] for u in ordered]),
                  teacher_tokens=[accepted[u][1] for u in ordered],
                  new_uncached_upper_usd=str(sum(D(r["uncached_upper_usd"]) for r in receipts)))
    return accepted,result


def execute(mode):
    check(mode in ("check","generate","replay"), "Invalid teacher action")
    plan,fmt,rows,kept,tests = prepare()
    if mode=="check":
        io.WORK.mkdir(mode=0o700,parents=True,exist_ok=True)
        pilot.freeze(PLAN,plan)
        print(json.dumps(dict(plan_sha256=fingerprint(plan),replayed=len(kept),t0=len(rows),
                              test_overlap=0,new_cap=io.TEACHER_LIMIT,first_new_index=rows[64]["index"])))
        return
    check(PLAN.read_bytes()==d.encode(plan), "Run the offline teacher check on this exact plan first")
    with io.journal("teacher",plan,mode=="generate") as journal:
        accepted,result = collect(journal,fmt,rows,kept)
    result["plan_sha256"] = fingerprint(plan)
    if mode=="generate":
        pilot.freeze(RESULT,result)
    check(RESULT.read_bytes()==d.encode(result), "Teacher replay changed")
    return plan,fmt,rows,accepted,tests,result


if __name__=="__main__":
    import logging
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["check","generate","replay"])
    try:
        out = execute(parser.parse_args().action)
        if out:
            print(json.dumps(dict(qualified=len(out[3]),result_sha256=fingerprint(out[-1]))))
    except d.Stop as e:
        raise SystemExit(str(e)) from None
    except Exception as e:
        raise SystemExit("T3 teacher stopped. "+type(e).__name__) from None
