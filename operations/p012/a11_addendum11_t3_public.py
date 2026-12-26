"""Public, offline T3 checks. No SDK client, credentials, training text or generation text."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal as D
import json
import math
from pathlib import Path

from operations.p012 import a11_addendum11_t3_data as data
from operations.p012 import a11_addendum11_t3_runner as runner
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012.a11_addendum11_pilot_data import check, cost, fingerprint, sha256_file, encode


def read(p):
    return json.loads(p.read_bytes())


def rows(p):
    return [json.loads(x) for x in p.read_bytes().splitlines()]


def budget(receipt, expected, amount):
    check(D(receipt["forecast_usd"])==expected and D(receipt["reserved_usd"])==D("1.5")*expected
          and D(receipt["uncached_upper_usd"])==amount and 0<=amount<=expected
          and D(receipt["prior_paid_usd"])+D(receipt["prior_reserved_usd"])+D(receipt["reserved_usd"])<=280,
          "Admission or usage does not reconcile")


def teacher_calls(report, t0, common, attempts, receipts, pilot):
    pilot_groups,groups,by_wave = {},{},{}
    for a in pilot["generation"]["attempts"]:
        pilot_groups.setdefault(a["index"],[]).append(a)
    for a in attempts:
        check(65<=a["rank"]<=report["through_t0_rank"] and a["uid"]==t0[a["rank"]-1]["parent_id"]
              and a["index"]==t0[a["rank"]-1]["provenance"]["question_number"]
              and a["seed"]==30000+4*a["index"]+a["attempt"] and 0<=a["tokens"]<=10240
              and (a["state"]!="accepted" or a["stop_reason"]=="stop"),"Teacher seed, endpoint or cap drift")
        groups.setdefault(a["index"],[]).append(a)
        by_wave.setdefault(a["reservation"],[]).append(a)
    check(set(pilot_groups).isdisjoint(groups) and len(pilot_groups)==64 and
          len(groups)+64==report["through_t0_rank"],"Pilot overlap or skipped T0 ranks")
    accepted = []
    for rank,parent in enumerate(t0[:report["through_t0_rank"]],1):
        items = (pilot_groups if rank<=64 else groups)[parent["provenance"]["question_number"]]
        check(1<=len(items)<=4 and [a["attempt"] for a in items]==list(range(1,len(items)+1))
              and all(x["state"]!="accepted" for x in items[:-1]), "Extra or missing teacher attempts")
        if items[-1]["state"]=="accepted":
            accepted.append(parent["parent_id"])
        else:
            check(len(items)==4,"Failed parent did not exhaust four attempts")
    check(accepted==common and accepted[-1]==t0[report["through_t0_rank"]-1]["parent_id"],
          "Common set selection or stopping rule changed")
    check(list(by_wave)==[r["id"] for r in receipts], "Missing wave admission")
    for r in receipts:
        wave = by_wave[r["id"]]
        pre = sum(a["prefill"] for a in wave)
        budget(r,cost("teacher",pre,10240*len(wave)),cost("teacher",pre,sum(a["tokens"] for a in wave)))
    check(dict(Counter(a["state"] for a in attempts))==report["dispositions"]
          and len(attempts)==report["new_attempts"]
          and sum(D(r["uncached_upper_usd"]) for r in receipts)==D(report["new_uncached_upper_usd"]),
          "Invalid teacher summary")


def manifests():
    root = data.BASE
    bindings = read(root/"BINDINGS.json")
    for relative,sha in bindings["code_sha256"].items():
        check(sha256_file(Path(relative))==sha,"Source or test hash mismatch")
    for name,sha in bindings["files_sha256"].items():
        check(sha256_file(root/name)==sha,"T3 data file mismatch")
    report = read(root/"DATA.json")
    evaluation = read(data.teacher.REVIEW/"EVALUATION.json")
    roster = {k:rows(root/(k+".jsonl")) for k in data.KEYS}
    path = data.teacher.t0.DATA/"long.jsonl"
    for kind in ("long","concise"):
        check(sha256_file(path.with_name(kind+".jsonl"))==report["review"]["t0"][kind+"_sha256"],"T0 hash mismatch")
    parents = rows(path)
    common = [r["uid"] for r in roster["thinking_512"]]
    data.check_order(roster,[r["parent_id"] for r in parents],common)
    for key,records in roster.items():
        stats = report["datasets"][key]
        check(all(r["source_index"]==parents[r["t0_rank"]-1]["provenance"]["question_number"] for r in records)
              and stats["manifest_sha256"]==sha256_file(root/(key+".jsonl")) and stats["rows"]==len(records)
              and stats["uid_sha256"]==fingerprint([r["uid"] for r in records])
              and stats["sequence_tokens"]==sum(r["tokens"] for r in records)
              and stats["supervised_tokens"]==sum(r["supervised_tokens"] for r in records)
              and stats["teacher_tokens"]==sum(r["teacher_tokens"] for r in records)
              and stats["max_sequence_tokens"]==max(r["tokens"] for r in records),"Manifest totals changed")
    teacher_calls(report,parents,common,rows(root/"TEACHER_CALLS.jsonl"),read(root/"TEACHER_BUDGET.json"),
                  read(data.teacher.REVIEW/"PILOT.json"))
    plan = read(root/"TEACHER_PLAN.json")
    check(plan["parameters"]["max_tokens"]==10240 and plan["pilot_cap"]==16384
          and plan["pilot_parents"]==64 and plan["pilot_qualified"]==53
          and fingerprint(plan)==report["teacher_plan_sha256"], "Wrong teacher plan")
    jobs = runner.plans(dict(report=report,evaluation=evaluation))
    check(jobs==read(root/"REQUESTS.json"),"Execution plan or training order drift")
    return jobs,roster,evaluation["questions"]


def training(request,trace,cards):
    spec = request["spec"]
    check(len(trace)==(spec["expected_steps"] if spec else 0),"Incomplete training evidence")
    if spec is None:
        return D(0)
    indices = runner.fit.order(spec)
    for i,r in enumerate(trace):
        sample = indices[i*8:i*8+8]
        items = [cards[j] for j in sample]
        check(r["step"]==i+1 and r["row_indices"]==sample and
              r["lr"]==d.old.cosine_lr(d.LR,i,len(trace)) and math.isfinite(r["loss"])
              and r["tokens"]==sum(c["tokens"] for c in items) and r["training_input_tokens"]==r["tokens"]-8
              and r["target_tokens"]==sum(c["supervised_tokens"] for c in items)
              and len(r["target_logprobs_sha256"])==64, "Training step does not match plan")
    amount = cost("student",train=sum(r["tokens"] for r in trace))
    check(amount==D(request["training"]["train_upper_usd"]), "Training cost changed")
    return amount


def cell(name,jobs,roster,cards,folder=None):
    folder = folder or runner.BASE/name
    request,result = read(folder/"REQUEST.json"),read(folder/"RESULT.json")
    observations = rows(folder/"OBSERVATIONS.jsonl")
    spec = request["spec"]
    trace = rows(folder/"TRAINING.jsonl") if spec else []
    check(request==jobs[name] and result["request_sha256"]==fingerprint(request)
          and result["id"]==name and result["review"]=="pending"
          and result["trace_sha256"]==fingerprint(trace) and result["steps"]==len(trace)
          and bool(result["adapter_sha256"])==bool(spec)
          and result["observations_sha256"]==fingerprint(observations),"Changed receipt")
    train = training(request,trace,roster[spec["data_key"]] if spec else [])
    stats,sampling = runner.verify_eval(request,observations,cards)
    check(stats==result["summary"] and D(result["train_uncached_upper_usd"])==train
          and D(result["sampling_uncached_upper_usd"])==sampling
          and train+sampling==D(result["uncached_upper_usd"]),"Score or cost differs")
    budget(result["admission"],D(request["forecast_usd"]),train+sampling)
    return stats


def verify():
    jobs,roster,cards = manifests()
    results = {k:cell(k,jobs,roster,cards) for k in jobs if (runner.BASE/k/"RESULT.json").exists()}
    out = dict(manifests=len(roster),requests=len(jobs),verified_results=list(results))
    if all(f"t3_{kind}_{arm}_s{seed}" in results for kind in ("concise","thinking")
           for arm in ("l","r") for seed in (17,29)):
        out["sensitivity"] = runner.scoring.sensitivity(results)
    return out


if __name__=="__main__":
    print(encode(verify()).decode(),end="")
