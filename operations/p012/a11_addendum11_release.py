"""Offline reconstruction of one Addendum 11 LoRA result. No publication or remote writes."""
from __future__ import annotations

from contextlib import closing
import datetime as dt
from decimal import Decimal
import json
import math
from pathlib import Path
import re
import sqlite3

from operations.p012 import a11_addendum9_publish as pub, a11_addendum11_ledger as ledger
from operations.p012 import a11_addendum11_tinker as a, a11_addendum11_t4_prior as prior
from operations.p012.a11_addendum9_evidence import require, sha, SENSITIVE

BASE = a.t.REPORT/"amendment11_addendum11_results_v1"
PRIVATE = re.compile(rb'(?i)tinker://|\.local/|Bearer [^ ]{10,}|[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}'
                     rb'|"(?:[^"]*_path|path|prompt_token_ids|token_ids|api_key|id|sequence_id|session_id|'
                     rb'checkpoint_id|sampler_id|model_id|password|credential|authorization|secret|'
                     rb'raw_problem|problem|answer|solution|gold|text)"\s*:')


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()


def inputs(run_id):
    if run_id in {j["run_id"] for j in a.plan()}:
        return a.binding(a.schedule(run_id)), None
    if run_id in {j["run_id"] for j in prior.plan()}:
        return prior.source(run_id)
    from operations.p012 import a11_addendum11_t1p as p
    return p.binding(run_id), None


def accounting(bound, result):
    job = bound["job"]
    path = ledger.ROOT/"admissions.sqlite"
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        row = db.execute("SELECT opened,forecast,held,prior_paid,prior_reserved,price_record,closed,paid "
                         "FROM jobs WHERE id=?", (job["run_id"],)).fetchone()
    require(row and row[6] and row[7], "Missing settlement")
    opened,forecast,held,paid_before,reserved_before,record,closed,paid = row
    start = dt.datetime.fromisoformat(opened)
    price = json.loads(record)
    day = start.astimezone(ledger.PST).strftime("%Y%m%d")
    require(price["day"]==day and price["url"]==ledger.URL and start<a.DEADLINE
            and start<=dt.datetime.fromisoformat(closed), "Invalid launch or pricing date")
    a.t.checked(ledger.ROOT/f"tinker-prices-{day}.html",price["sha256"])
    rates = price["rates"][job["model"]]
    require(set(rates)=={"train","sample","prefill"} and
            a.cost(bound["forecast_tokens"],rates)==Decimal(forecast) and
            Decimal(held)==Decimal("1.5")*Decimal(forecast) and min(Decimal(paid_before),Decimal(reserved_before))>=0
            and Decimal(paid_before)+Decimal(reserved_before)+Decimal(held)<=280 and
            a.cost(result["tokens"],rates)==Decimal(paid)==Decimal(result["upper_usd"]), "Tinker ledger mismatch")
    return dict(price_day=day,price_source_sha256=price["sha256"],prices_per_million=rates,forecast_usd=forecast,
                reserved_usd=held,prior_paid_usd=paid_before,prior_reserved_usd=reserved_before,upper_usd=paid,cap_usd=280)


def training(root, bound, base, files):
    folder = root/"training"
    expected = dict(base,mode="train",dataset=bound["dataset"],dose=a.grid_dose(base["cell"]))
    amount = a.verify_training(expected,folder,bound["forecast_tokens"]["train"])
    trace = []
    for row in a.t.jsonl(folder/"train_loss.jsonl"):
        count = row["target_tokens"]
        require(type(count) in (int,float) and math.isfinite(count) and count>0 and count==int(count),
                "Invalid target count")
        trace.append(pub.ev.encode({k:row[k] for k in ("step","row_indices","target_tokens","learning_rate","loss")}))
    files["TRAIN.jsonl"] = b"".join(trace)
    return amount, a.t.read(folder/"SAMPLER.json")["path"]


def evaluation(folder, request, tok, renderer):
    gen, scored = folder/"generation", folder/"scores"
    info, complete = a.scoring.read_manifest(gen)
    spec = request["evaluation"]
    require(a.t.read(folder/"COMPLETE.json")["success"] and a.t.read(folder/"REQUEST.json")==request
            and a.t.read(folder/"VERSIONS.json")==a.t.VERSIONS and info["renderer"]==a.old.RENDERER
            and info["stop_sequences"]==[248046] and info["input_sha256"]==spec["sha256"]
            and all(info["config"][k]==v for k,v in dict(a.t.eval_config(request["seed"]),task=spec["task"]).items()),
            "Greedy request mismatch")
    mark = a.t.read(scored/"MANIFEST.json")
    labels = scored/"labels.jsonl"
    require(mark["code_commit"]==a.SCIENCE and mark["scorer_sha256"]==a.sha256_file(Path(a.scoring.__file__))
            and mark["input_sha256"]==spec["sha256"] and mark["raw_sha256"]==complete["raw_sha256"] and
            mark["labels_sha256"]==a.sha256_file(labels) and
            mark["generation_manifest_sha256"]==a.sha256_file(gen/"MANIFEST.json"), "Score provenance drift")
    n = hits = boxed = stopped = normal_hits = sampled = prefill = 0
    encoded = bytearray()
    with (gen/"raw.jsonl").open("rb") as raw, labels.open("rb") as saved:
        for i,(row,line,markline) in enumerate(zip(a.old.read_rows(spec),raw,saved,strict=True)):
            r, label = json.loads(line), json.loads(markline)
            ids = r["token_ids"]
            require(row["id"]==r["id"]==label["id"] and r["draw"]==label["draw"]==0 and
                    r["prompt_token_ids"]==a.t.prompt_ids(row,tok,renderer) and len(ids)<=4096 and
                    tok.decode(ids,skip_special_tokens=False)==r["text"] and
                    r["sampling_seed"]==request["seed"]+i and r["finish_reason"] in ("stop","length"),
                    "Response order, prompt, seed or tokens changed")
            actual = a.scoring.label_response(r["text"],row["gold"],"omi2",spec["task"])
            require(all(label[k]==v for k,v in actual.items()) and not label["judge_applied"], "Score replay differs")
            normal, has_box, correct = r["finish_reason"]=="stop",actual["answer"] is not None,actual["correct"]
            require(normal == r["stopped_on_terminator"] and normal!=r["length_capped"] and
                    type(correct) is bool, "Invalid termination or label")
            n += 1
            hits += correct
            boxed += has_box
            stopped += normal
            normal_hits += normal and correct
            sampled += len(ids)
            prefill += len(r["prompt_token_ids"])
            encoded.extend(pub.ev.encode(dict(position=n,seed=r["sampling_seed"],correct=correct,
                boxed=has_box,normal=normal,output_tokens=len(ids),prompt_tokens=len(r["prompt_token_ids"]),
                response_sha256=sha(line),label_sha256=sha(markline))))
    summary = a.t.read(scored/"SUMMARY.json")
    usage = a.t.read(folder/"USAGE.json")["sampling"]
    require(n==complete["requests"]==complete["draws"]==complete["sdk_sample_calls"]==summary["questions"]
            and hits/n==summary["accuracy"] and stopped/n==summary["terminator_stop_rate"]
            and sampled==usage["completion_tokens"] and prefill==usage["prefill_tokens_uncached_upper"],
            "Score, usage or row count mismatch")
    public = dict(questions=n,accuracy=hits/n,prefill=prefill,sample=sampled,
                  labels_sha256=mark["labels_sha256"], raw_sha256=complete["raw_sha256"])
    detail = dict(public,correct=hits,boxed=boxed,normal=stopped,normal_correct=normal_hits,
                  normal_accuracy=normal_hits/stopped if stopped else None,normal_rate=stopped/n,
                  mean_output_tokens=sampled/n)
    return public, detail, bytes(encoded)


def request_summary(bound, validation_only):
    job = bound["job"]
    req = dict(job,protocol=a.PROTOCOL,reviewed_science_commit=a.SCIENCE,
        review_commit=bound["accepted_review_commit"],reference_archive_sha256=bound["reference_sha256"],
        model_revision=bound["asset"]["revision"],renderer=a.old.RENDERER,thinking=False,
        code_sha256=a.OLD_SHA,cookbook_commit=a.t.COOKBOOK,versions=a.t.VERSIONS,
        mode="existing_sampler_validation" if validation_only else "train_and_evaluate",
        dataset_sha256=bound["dataset"]["sha256"],rank=32,forecast_tokens=bound["forecast_tokens"],
        evaluations={key:dict(a.t.eval_config(job["seed"]),task=spec["task"],input_sha256=spec["sha256"],
            stop_ids=[248046],seed_rule="seed + zero-based question index", concurrency=32)
            for key,spec in bound["evaluations"].items()})
    if not validation_only:
        req.update(optimizer=a.t.OPTIMIZER,dose=a.grid_dose(job["cell"]),normalization="batch_supervised_tokens",
                   shuffle="torch.randperm(seed+epoch)",train_mlp=True,train_attn=True,train_unembed=True,
                   max_length=4096,assistant_eos_in_loss=True,adapter_ttl_days=60)
    if "t0_review" in bound:
        req["t0_review"] = bound["t0_review"]
    return req


def packet(run_id):
    """Rebuild a safe whitelist of portable numeric observations, without service identifiers."""
    a.verify_sources()
    bound, sampler = inputs(run_id)
    only = sampler is not None
    root = a.RUNS/run_id
    require(root.is_dir() and not root.is_symlink() and all(not p.is_symlink() for p in root.rglob("*")),
            "Unexpected private run directory")
    req = request_summary(bound,only)
    files = {"REQUEST.json":encode(req)}
    if only and (root/"UNAVAILABLE.json").is_file():
        doc = a.t.read(root/"UNAVAILABLE.json")
        require(doc==dict(run_id=run_id,available=False,validation_only=True,protocol=a.PROTOCOL,
                reference_sha256=bound["reference_sha256"],sampler_sha256=sha(sampler.encode()))
                and not (root/"training").exists() and not (root/"ADMISSION.json").exists(),
                "Invalid unavailable receipt")
        files["RESULT.json"] = encode(dict(run_id=run_id,available=False,training=False,charged_usd="0"))
        return files
    require(a.t.read(root/"COMPLETE.json")==dict(success=True,result_sha256=a.sha256_file(root/"RESULT.json")),
            "Incomplete result binding")
    result = a.t.read(root/"RESULT.json")
    require(result["run_id"]==run_id and result["admitted"] is True and set(result["evaluations"])==
            set(bound["evaluations"]), "Unexpected job identity or evaluation set")
    proof = accounting(bound,result)
    admission = a.t.read(root/"ADMISSION.json")
    require(Decimal(admission["forecast_usd"])==Decimal(proof["forecast_usd"]) and
            admission["protocol"]==a.PROTOCOL and admission.get("tokens",admission.get("forecast_tokens"))
            ==bound["forecast_tokens"], "Invalid reservation")
    base = a.common(bound,proof["prices_per_million"],Decimal(proof["forecast_usd"]))
    tokens = dict(train=0,sample=0,prefill=0)
    if only:
        require(not (root/"training").exists() and admission["sampler_sha256"]==sha(sampler.encode())
                and admission["available"] is True,"Existing adapter mismatch")
    else:
        require(admission["job"]==bound["job"], "Job mismatch")
        tokens["train"],sampler = training(root,bound,base,files)
    tok,renderer = a.old.load_renderer(dict(base,learning_rate=a.ORIGINAL[base["model"]]))
    outcomes = {}
    for name,spec in bound["evaluations"].items():
        request = dict(base,mode="generate",n=1,run_id=run_id if only else run_id+"_"+name,
                       evaluation=spec,sampler_path=sampler)
        original,detail,blob = evaluation(root/name,request,tok,renderer)
        require(original==result["evaluations"][name], "Scored result changed")
        for k in ("prefill","sample"):
            tokens[k] += original[k]
        files[name+".jsonl"] = blob
        outcomes[name] = detail
    require(tokens==result["tokens"],"Replayed token bill differs")
    files["RESULT.json"] = encode(dict(run_id=run_id,usage=tokens,accounting=proof,evaluations=outcomes,
        files_sha256={name:sha(blob) for name,blob in files.items()}))
    return files


def prepare(run_id):
    files = packet(run_id)
    require(re.fullmatch("[a-z0-9_]+",run_id) and not BASE.is_absolute()
            and set(files) <= {"REQUEST.json","RESULT.json","TRAIN.jsonl","greedy.jsonl","holdout500.jsonl"}
            and all(not SENSITIVE.search(v) and not PRIVATE.search(v) for v in files.values()),
            "Unsafe Tinker release material")
    root = BASE/run_id
    require(not any(p.is_symlink() for p in (root,*root.parents)), "Linked review directory")
    for name,blob in files.items():
        dest = root/name
        require(not dest.is_symlink() and (not dest.exists() or dest.read_bytes()==blob),
                "Changed release artifact")
    return [pub.store(root/name,blob) for name,blob in files.items()]
