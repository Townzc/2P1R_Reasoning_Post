"""Formal T3 execution. Only the six explicitly ordered jobs can be submitted."""
from __future__ import annotations

from decimal import Decimal as D
import json
from pathlib import Path

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_data as data
from operations.p012 import a11_addendum11_t3_fit as fit
from operations.p012 import a11_addendum11_t3_analysis as scoring
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012.a11_addendum11_pilot_data import check, fingerprint, encode, cost

BASE = d.source.REPORT/"amendment11_addendum11_t3_results_v1"
FIRST = ("t3_untuned","t3_concise_l_s17","t3_long_l_s17","t3_thinking_l_s17",
         "t3_concise_r_s17","t3_long_r_s17")
N = 1000


def registration():
    requests = json.loads(data.teacher.pinned(data.teacher.REVIEW/"REQUESTS.json",data.teacher.TARGET))
    student = requests["student"]
    check(requests["protocol"]==d.PROTOCOL and requests["untuned_evaluation"] and
          student["base_model"]==d.STUDENT and student["lr"]==d.LR and student["rank"]==32
          and student["batch_size"]==d.BATCH and student["schedule"]=="cosine"
          and student["warmup_steps"]==0 and all(student[k] for k in ("train_mlp","train_attn","train_unembed"))
          and student["adam"]==dict(beta1=.9,beta2=.999,eps=1e-8,grad_clip_norm=1,weight_decay=0),
          "Registered optimizer changed")
    keep = {row["id"]:row for row in requests["grid"] if row["phase"] in (1,2)}
    check(len(keep)==14, "Wrong phase 1 and 2 inventory")
    for seed,phase in ((17,1),(29,2)):
        for kind,arms in (("concise","LRP"),("long","LR"),("thinking","LR")):
            for arm in arms:
                row = keep[f"t3_{kind}_{arm.lower()}_s{seed}"]
                n = 4096 if arm=="P" else 512
                epochs = 16 if arm=="R" else 2
                check((row["n"],row["epochs"],row["arm"],row["solution_type"],row["seed"],row["phase"],
                       row["data_key"],row["expected_steps"]) ==
                      (n,epochs,arm,kind,seed,phase,f"{kind}_{n}",n*epochs//8), "Unregistered T3 cell")
    return requests,keep


def plans(bundle):
    requests,grid = registration()
    evaluation = bundle["evaluation"]
    roster = evaluation["questions"]
    params = d.parameters(0)
    params.pop("seed")
    check(len(roster)==N and evaluation["parameters"]==params
          and fingerprint(evaluation)==requests["evaluation_sha256"], "Wrong full student evaluation")
    prefill = sum(r["prefill"] for r in roster)
    evaluate = cost("student",prefill,N*d.LIMIT)
    jobs = {}
    for name in ["t3_untuned",*grid]:
        trained = name in grid
        spec = {k:v for k,v in grid[name].items() if k not in ("admitted","retained_for_review")} if trained else None
        training = None
        maximum = D(0)
        if trained:
            stats = bundle["report"]["datasets"][spec["data_key"]]
            epochs = spec["epochs"]
            count = epochs*stats["sequence_tokens"]
            maximum = cost("student",train=count)
            check(stats["rows"]==spec["n"] and stats["max_sequence_tokens"]<=d.CONTEXT,"Bad training set")
            training = dict(dataset_sha256=stats["dataset_sha256"],manifest_sha256=stats["manifest_sha256"],
                            order_sha256=fingerprint(fit.order(spec)),optimizer=requests["student"],
                            train_upper_usd=str(maximum),sequence_tokens=count,
                            input_tokens=count-spec["n"]*epochs,target_tokens=stats["supervised_tokens"]*epochs)
        jobs[name] = dict(id=name,protocol=d.PROTOCOL,student=d.STUDENT,versions=d.VERSIONS,
                          approval=data.teacher.AUDIT,decision_commit=data.DECISIONS,
                          active_order=FIRST.index(name)+1 if name in FIRST else None,
                          data_report_sha256=fingerprint(bundle["report"]),spec=spec,training=training,
                          renderer=requests["student"]["renderer"],questions=N,samples_per_question=1,
                          evaluation_sha256=fingerprint(evaluation),sampling=params,prefill_upper=prefill,
                          sampling_upper_usd=str(evaluate),forecast_usd=str(maximum+evaluate),
                          reservation_usd=str(D("1.5")*(maximum+evaluate)))
    return jobs


def authorize(name,jobs,completed):
    check(name in FIRST and jobs[name]["active_order"]==FIRST.index(name)+1,
          "T3 cell outside the released queue")
    check(tuple(completed)==FIRST[:FIRST.index(name)], "Previous T3 releases missing or out of order")


def evaluation(journal,request,tests,tokenizer,adapter):
    check(len(tests)==request["questions"]==N and bool(adapter)==bool(request["training"]),
          "Bad evaluation dose or adapter")
    total = D(0)
    observations = []
    for i in range(0,N,io.WAVE):
        wave = tests[i:i+io.WAVE]
        calls = [(f"eval_{k:04d}",r["prompt"],r["seed"]) for k,r in enumerate(wave,i)]
        raw,amount,_ = journal.sample(calls,adapter=adapter)
        total += amount
        for test,reply in zip(wave,raw,strict=True):
            item = scoring.label(reply,test["gold"],tokenizer)
            observations.append(dict(uid=test["uid"],seed=test["seed"],prefill=len(test["prompt"]),
                                     prefix_sha256=fingerprint(test["prompt"]),response_sha256=fingerprint(reply),
                                     **item))
        if journal.live:
            print(json.dumps(dict(id=request["id"],sampled=len(observations),sampling_usd=str(total))),flush=True)
    return observations,total


def verify_eval(request, observations, cards):
    for row,card in zip(observations,cards,strict=True):
        check(all(row[k]==card[k] for k in ("uid","seed","prefill","prefix_sha256"))
              and 0<=row["completion_tokens"]<=d.LIMIT and (not row["correct"] or row["boxed"])
              and (not row["body_correct"] or row["body_boxed"]), "Evaluation record mismatch")
    stats = scoring.aggregate(observations,cards)
    amount = cost("student",sum(r["prefill"] for r in cards),stats["output_tokens"])
    check(sum(r["prefill"] for r in cards)==request["prefill_upper"] and
          amount<=D(request["sampling_upper_usd"]), "Evaluation bill exceeds plan")
    return stats,amount


def compute(journal,request,bundle):
    spec = request["spec"]
    adapter,trace,training_cost = None,[],D(0)
    if spec:
        adapter,trace,training_cost = fit.fit(journal,spec,bundle["data"][spec["data_key"]],request["training"])
        check(sum(x["target_tokens"] for x in trace)==request["training"]["target_tokens"]
              and sum(x["training_input_tokens"] for x in trace)==request["training"]["input_tokens"],
              "Incorrect training exposure")
    tests = bundle["tests"]
    cards = bundle["evaluation"]["questions"]
    for r,c in zip(tests,cards,strict=True):
        check((r["uid"],r["seed"],fingerprint(r["prompt"]))==(c["uid"],c["seed"],c["prefix_sha256"]),
              "Unregistered sampling input")
    rows,returned = evaluation(journal,request,tests,bundle["fmt"].student.tokenizer,adapter)
    stats,sampling_cost = verify_eval(request,rows,cards)
    check(returned==sampling_cost and len(journal.keys)==N+int(bool(spec)), "Missing or duplicate T3 call")
    result = dict(id=request["id"],request_sha256=fingerprint(request),summary=stats,
                  steps=len(trace),trace_sha256=fingerprint(trace),observations_sha256=fingerprint(rows),
                  adapter_sha256=fingerprint(adapter) if adapter else None,review="pending",
                  train_uncached_upper_usd=str(training_cost),sampling_uncached_upper_usd=str(sampling_cost),
                  uncached_upper_usd=str(training_cost+sampling_cost))
    return result,trace,rows


def run(bundle,request,release,*,live=False,completed=()):
    """Called after release verification. Existing journals only replay completed calls."""
    name = request["id"]
    key = "a11_11_"+name
    forecast = D(request["forecast_usd"])
    plan = dict(request=request,execution_commit=release)
    if live:
        planned = plans(bundle)
        authorize(name,planned,completed)
        check(request==planned[name],"Modified T3 request")
    with io.journal(name,plan,live) as journal:
        if live:
            # One reservation for training and all 1,000 samples. A retry may adopt complete waves only.
            if not journal.db.execute("SELECT 1 FROM jobs").fetchone():
                io.admit(key,forecast)
            else:
                check(any(rid==key and paid is None and D(held)==D(request["reservation_usd"])
                          for rid,held,paid in io.ledger.snapshot()["jobs"]), "No active admission for recovery")
            print(json.dumps(dict(id=name,admitted=True,reservation_usd=request["reservation_usd"])),flush=True)
        result,trace,rows = compute(journal,request,bundle)
    result["execution_commit"] = release
    result["admission"] = io.charge(key,forecast,D(result["uncached_upper_usd"]),live)
    files = {"REQUEST.json":encode(request),"OBSERVATIONS.jsonl":data.lines(rows),"RESULT.json":encode(result)}
    if trace:
        files["TRAINING.jsonl"] = data.lines(trace)
    return files
