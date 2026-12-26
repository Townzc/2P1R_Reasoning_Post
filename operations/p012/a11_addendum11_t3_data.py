"""Build and verify the public T3 manifests from the private teacher journal, offline."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal as D
import json
from pathlib import Path

from operations.p012 import a11_addendum11_t3_teacher as teacher
from operations.p012 import a11_addendum11_t3_analysis as analysis
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, sha256_file, sha256

BASE = d.source.REPORT/"amendment11_addendum11_t3_data_v1"
TEACHER_COMMIT = "fb84c51c5fe30d7b79b1084ad6e8acd74fcefda0"
DECISIONS = "bbf260d020289f0dbd8ce4d853b5a82feefd3030"
KEYS = ("concise_512","long_512","thinking_512","concise_4096")


def lines(rows):
    return b"".join(encode(r) for r in rows)


def ordered(rows, common):
    uids = [r["uid"] for r in rows]
    check(len(rows)==len(set(uids))==4096 and len(common)==len(set(common))==512,
          "Wrong common or T0 cardinality")
    ids = set(common)
    head = [r for r in rows if r["uid"] in ids]
    check([r["uid"] for r in head]==common, "Common T3 parents are not in T0 order")
    return head+[r for r in rows if r["uid"] not in ids]


def record(r, item, teacher_tokens):
    ids,k = item["ids"],item["prefix"]
    check(1<=k<len(ids)<=d.CONTEXT and ids[-2:]==[200010,d.SSTOP] and ids[k]==200001,
          "Overlength or invalid Inkling sequence")
    return dict(uid=r["uid"],t0_rank=r["rank"],source_index=r["index"],tokens=len(ids),prefix_tokens=k,
                supervised_tokens=len(ids)-k,teacher_tokens=teacher_tokens,
                sequence_sha256=fingerprint(item),prefix_sha256=fingerprint(ids[:k]),
                target_sha256=fingerprint(ids[k:]))


def profile(key, metadata, examples):
    widths = [m["tokens"] for m in metadata]
    check(len(widths)==len(examples)==int(key.rsplit("_",1)[1]) and max(widths)<=d.CONTEXT,
          "Manifest size mismatch")
    return dict(rows=len(widths),sequence_tokens=sum(widths),max_sequence_tokens=max(widths),
                supervised_tokens=sum(m["supervised_tokens"] for m in metadata),
                teacher_tokens=sum(m["teacher_tokens"] for m in metadata),
                uid_sha256=fingerprint([m["uid"] for m in metadata]),
                manifest_sha256=sha256(lines(metadata)).hexdigest(),dataset_sha256=fingerprint(examples))


def check_order(cards, t0_ids, common):
    check(set(cards)==set(KEYS) and len(t0_ids)==len(set(t0_ids))==4096, "Invalid parent inventory")
    membership = set(common)
    check(len(membership)==len(common)==512 and [u for u in t0_ids if u in membership]==common,
          "Wrong common set")
    remainder = [u for u in t0_ids if u not in membership]
    lookup = {u:i+1 for i,u in enumerate(t0_ids)}
    for key,data in cards.items():
        expected = common + (remainder if key=="concise_4096" else [])
        check([r["uid"] for r in data]==expected, "T3 order or remainder changed")
        check(all(lookup[r["uid"]]==r["t0_rank"] and r["tokens"]<=d.CONTEXT
                  and r["tokens"]==r["prefix_tokens"]+r["supervised_tokens"]
                  and r["supervised_tokens"]>0 and r["prefix_tokens"]>0 for r in data),
              "Invalid sequence lengths or parent ranks")
    check(cards["concise_512"]==cards["concise_4096"][:512], "Concise prefix changed")
    for types in zip(*(cards[k] for k in KEYS[:3]),strict=True):
        check(len({(r["source_index"],r["prefix_sha256"],r["prefix_tokens"]) for r in types})==1,
              "Different prompt prefix across solution types")


def datasets(fmt, rows, accepted, common):
    data,cards,profiles = {},{},{}
    extended = ordered(rows,common)
    for key in ("concise_4096","concise_512","long_512","thinking_512"):
        if key=="concise_512":
            examples = data["concise_4096"][:512]
            metadata = cards["concise_4096"][:512]
        else:
            kind,n = key.split("_")
            metadata,examples = [],[]
            for r in extended[:int(n)]:
                if kind=="thinking":
                    item,teacher_tokens = accepted[r["uid"]]
                else:
                    item = fmt.training(r["problem"],r[kind])
                    teacher_tokens = len(fmt.hf.encode(r[kind],add_special_tokens=False))
                metadata.append(record(r,item,teacher_tokens))
                examples.append(item)
        data[key],cards[key] = examples,metadata
        profiles[key] = profile(key,metadata,examples)
    check_order(cards,[r["uid"] for r in rows],common)
    return data,cards,profiles


def heldout(tests):
    """Recover gold labels only for the formal evaluation. Never label pilot student outputs."""
    published = json.loads(teacher.pinned(teacher.REVIEW/"EVALUATION.json",teacher.TARGET))
    labels = {r["id"]:r for r in d.source.jsonl(d.source.checked(*d.source.MATH[5000]))}
    cards = published["questions"]
    check(len(labels)==5000 and len(tests)==len(cards)==len({r["uid"] for r in cards})==1000,
          "Invalid MATH evaluation roster")
    inputs = []
    for test,card in zip(tests,cards,strict=True):
        r = labels[card["uid"]]
        check(test["uid"]==card["uid"] and test["seed"]==card["seed"] and
              test["problem"]==d.prompt_text(r["problem"],"omi2") and card["prefill"]==len(test["prompt"])
              and card["prefix_sha256"]==fingerprint(test["prompt"]), "Evaluation binding changed")
        inputs.append(dict(uid=card["uid"],seed=card["seed"],prompt=test["prompt"],gold=r["gold"]))
    return inputs,published


def build():
    for module in (teacher,teacher.io,teacher.io.ledger,teacher.t0):
        teacher.pinned(module.__file__,TEACHER_COMMIT)
    teacher.pinned(analysis.__file__,DECISIONS)
    binding = json.loads(teacher.pinned(teacher.REVIEW/"BINDINGS.json",teacher.TARGET))
    for module in (Path(d.old.__file__),Path(d.old.__file__).with_name("evaluation.py")):
        check(sha256_file(module)==binding["code_sha256"][module.name], "Training order or evaluator changed")
    plan,fmt,rows,accepted,tests,generated = teacher.execute("replay")
    common = generated["selected"]
    data,cards,profiles = datasets(fmt,rows,accepted,common)
    check(profiles["thinking_512"]["dataset_sha256"]==generated["student_training_sha256"],
          "Training items differ from accepted teacher responses")
    inputs,evaluation = heldout(tests)
    attempts = generated["attempts"]
    amount = sum(d.cost("teacher",a["prefill"],a["tokens"]) for a in attempts)
    check(amount==D(generated["new_uncached_upper_usd"]) and
          len(attempts)==len({(r["index"],r["attempt"]) for r in attempts}), "Teacher billing mismatch")
    frequencies = Counter(r["raw_key"] for r in rows)
    same = [r["rank"] for r in rows if frequencies[r["raw_key"]]>1]
    report = dict(protocol=d.PROTOCOL,review=plan["review"],decision_commit=DECISIONS,teacher_commit=TEACHER_COMMIT,
                  selection="First 512 eligible parents in T0 order. All other T0 parents follow in original order.",
                  datasets=profiles,math_test_rows_checked=5000,math_test_overlap_by_id_or_no_whitespace_text=0,
                  t0_unique_ids=4096,t0_same_text_after_removing_whitespace_ranks=same,
                  through_t0_rank=generated["through"],skipped=generated["through"]-512,
                  pilot_qualified=plan["pilot_qualified"],new_qualified=len(common)-plan["pilot_qualified"],
                  pilot_result_sha256=plan["pilot_result_sha256"],teacher_plan_sha256=fingerprint(plan),
                  teacher_replay_sha256=fingerprint(generated),new_attempts=len(attempts),
                  dispositions=generated["counts"],new_uncached_upper_usd=str(amount),
                  new_prefill_tokens=sum(x["prefill"] for x in attempts),
                  new_completion_tokens=sum(x["tokens"] for x in attempts),
                  evaluation_sha256=fingerprint(evaluation),new_cap=teacher.io.TEACHER_LIMIT,
                  pilot_cap=d.LIMIT,student_evaluation_cap=d.LIMIT,context=d.CONTEXT)
    files = {k+".jsonl":lines(cards[k]) for k in KEYS}
    files.update({"DATA.json":encode(report),"TEACHER_PLAN.json":encode(plan),
                  "TEACHER_CALLS.jsonl":lines(attempts),"TEACHER_BUDGET.json":encode(generated["receipts"])})
    return dict(files=files,data=data,report=report,tests=inputs,evaluation=evaluation,fmt=fmt)


def byte_index(files):
    return {name:sha256(raw).hexdigest() for name,raw in sorted(files.items())}


def check_files(folder, files):
    for name,raw in files.items():
        path = folder/name
        check(not path.is_symlink() and path.is_file() and path.read_bytes()==raw,
              "T3 offline reconstruction does not match "+name)
