"""T3 pilot only. No network or paid calls in check, replay or status.

Use the isolated t3_venv312. Run check before run --admission FILE. The
global ledger reserves the whole $5 before launch. Admission fields are
date_pst, charged_usd, reserved_usd (all OTHER reservations),
pilot_reserved_usd (5) and prices_per_million as in pilot_data.PRICES.
Missing returns retain their full reservation. Never resubmit unknown work.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack, closing
import datetime as dt
from decimal import Decimal
import fcntl
import json
import math
import os
from pathlib import Path
import sqlite3
import tempfile
from zoneinfo import ZoneInfo

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, cost, WORK

PST = ZoneInfo("America/Los_Angeles")
DEADLINE = dt.datetime(2027,1,4,tzinfo=PST)
CAP = Decimal("5")
GLOBAL = Decimal("280")
JOURNAL = "journal.sqlite"


def now():
    return dt.datetime.now(PST)


def admission(doc, when):
    check(when < DEADLINE and doc["date_pst"] == when.date().isoformat(), "Stale or expired admission")
    check(doc["prices_per_million"] == d.PRICES, "Recheck official pilot prices")
    amounts = [Decimal(str(doc[k])) for k in ("charged_usd","reserved_usd","pilot_reserved_usd")]
    check(all(x.is_finite() and x >= 0 for x in amounts) and amounts[-1] == CAP
          and sum(amounts) <= GLOBAL, "Missing or over-budget T3 allocation")
    return sum(amounts[:2])


def freeze(path, obj):
    raw = encode(obj)
    if path.exists():
        check(not path.is_symlink() and path.read_bytes() == raw, "Immutable pilot evidence differs")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name,path)


def usage(db):
    charged = reserved = Decimal(0)
    successes = Counter()
    missing = 0
    for kind, maximum, actual in db.execute("SELECT kind, maximum, actual FROM jobs"):
        if actual is None:
            missing += 1
            reserved += Decimal(maximum)
        else:
            charged += Decimal(actual)
            successes[kind] += 1
    return dict(completed=dict(successes), unresolved=missing, uncached_upper_usd=str(charged),
                unresolved_maximum_usd=str(reserved), total_at_risk_usd=str(charged+reserved))


def status():
    path = WORK/JOURNAL
    if not path.exists():
        return {"state":"not_started"}
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        return usage(db)


def connect(stack):
    import tinker
    models = tinker.RestClient().get_server_capabilities().result().supported_models
    info = {m.model_name:m for m in models}
    check(d.TEACHER in info and d.STUDENT in info and info[d.STUDENT].trainable is not False and
          all(info[m].sampleable is not False for m in (d.TEACHER,d.STUDENT)), "Pilot model unavailable")
    return stack.enter_context(tinker.ServiceClient(display_name="p012-a11-addendum11-pilot"))


class Journal:
    def __init__(self, db, doc, stack, plan):
        self.db, self.doc, self.stack = db, doc, stack
        self.plan_sha = fingerprint(plan)
        self.client = None
        if doc is not None:
            admission(doc, now())
            db.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA synchronous=FULL;
                CREATE TABLE IF NOT EXISTS jobs(
                    id TEXT PRIMARY KEY, kind TEXT, requested TEXT, plan TEXT, request_sha TEXT,
                    maximum TEXT, admission TEXT, response BLOB, response_sha TEXT, actual TEXT);
            """)
        state = usage(db)
        check(state["unresolved"] == 0, "Unknown provider outcome. Stop and reconcile reserved charges")
        check(Decimal(state["total_at_risk_usd"]) <= CAP, "Pilot budget exceeded")
        check(not db.execute("SELECT id FROM jobs WHERE plan != ?",(self.plan_sha,)).fetchone(), "Plan drift")

    def service(self):
        check(self.doc is not None, "Offline replay requires complete responses")
        if self.client is None:
            self.client = connect(self.stack)
        return self.client

    def reserve(self, records):
        check(self.doc is not None, "Incomplete pilot journal")
        other = admission(self.doc, now())
        current = Decimal(usage(self.db)["total_at_risk_usd"])
        maximum = sum(x[-1] for x in records)
        check(current+maximum <= CAP and other+current+maximum <= GLOBAL, "New request exceeds pilot allocation")
        with self.db:
            self.db.executemany("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,NULL,NULL,NULL)",
                [(key, kind, now().isoformat(), self.plan_sha, fingerprint(obj), str(amount),
                  encode(self.doc).decode()) for key,kind,obj,amount in records])

    def saved(self, key, spec):
        row = self.db.execute("SELECT request_sha,response,response_sha,actual FROM jobs WHERE id=?", (key,)).fetchone()
        if row is None:
            return None
        req, raw, response_sha, actual = row
        check(req == fingerprint(spec) and raw is not None and d.sha256(raw).hexdigest() == response_sha,
              "Changed or missing pilot response")
        return json.loads(raw), Decimal(actual)

    def finish(self, key, result, actual):
        raw = encode(result)
        maximum, = self.db.execute("SELECT maximum FROM jobs WHERE id=?", (key,)).fetchone()
        check(0 <= actual <= Decimal(maximum), "Observed usage outside admitted range")
        with self.db:
            changed = self.db.execute("UPDATE jobs SET response=?,response_sha=?,actual=? WHERE id=? "
                                  "AND response IS NULL", (raw,d.sha256(raw).hexdigest(),str(actual),key))
            check(changed.rowcount == 1, "Duplicate completion")

    def sample(self, kind, items, adapter=None):
        """Up to sixteen independent requests. Journal every return before eligibility tests."""
        import tinker
        teacher = kind == "teacher"
        rates = "teacher" if teacher else "student"
        check(1 <= len(items) <= 16 and teacher == (adapter is None), "Unexpected pilot wave")
        specs = {}
        for key, ids, seed in items:
            params = d.parameters(seed,teacher)
            spec = dict(prefix_sha256=fingerprint(ids),length=len(ids),params=params,
                        adapter_sha256=fingerprint(adapter) if adapter else None)
            specs[key] = (spec, ids)
        check(len(specs) == len(items), "Duplicate pilot request")
        todo = [(k,kind,s,cost(rates,len(ids),d.LIMIT)) for k,(s,ids) in specs.items() if self.saved(k,s) is None]
        if todo:
            sampler = self.service().create_sampling_client(**(
                dict(base_model=d.TEACHER) if teacher else dict(model_path=adapter))).result()
            self.reserve(todo)
            futures = {}
            failed = False
            for key,_,spec,_ in todo:
                try:
                    futures[key] = sampler.sample(tinker.ModelInput.from_ints(specs[key][1]), num_samples=1,
                                                 sampling_params=tinker.SamplingParams(**spec["params"]))
                except Exception:
                    failed = True
            for key, future in futures.items():
                try:
                    result = future.result()
                    seq, = result.sequences
                    raw = dict(tokens=seq.tokens,stop_reason=seq.stop_reason,sequence_id=seq.sequence_id)
                    self.finish(key,raw,cost(rates,len(specs[key][1]),len(raw["tokens"])))
                except Exception:
                    failed = True
            check(not failed, "Incomplete wave. Unresolved calls remain reserved")
        result = []
        for key,(spec,ids) in specs.items():
            raw, charged = self.saved(key,spec)
            check(raw["stop_reason"] in ("stop","length") and len(raw["tokens"]) <= d.LIMIT and
                  charged == cost(rates,len(ids),len(raw["tokens"])), "Invalid pilot sampling usage")
            result.append(raw)
        return result

    def train(self, kind, examples, indices):
        """One reservation covers all eight steps. An interrupted training job cannot restart silently."""
        import tinker
        check(kind in ("concise","thinking") and len(indices) == 64, "Wrong pilot training request")
        selected = [examples[i] for i in indices]
        specs = dict(kind=kind, ordered_sha256=fingerprint(selected), order=indices)
        key = "fit_"+kind
        amount = cost("student",train=sum(len(x["ids"]) for x in selected))
        if self.saved(key,specs) is None:
            batches = [d.batch(selected[i:i+8]) for i in range(0,64,8)]
            service = self.service()
            self.reserve([(key, "train", specs, amount)])
            client = service.create_lora_training_client(base_model=d.STUDENT, rank=32, seed=17,
                                      train_mlp=True,train_attn=True,train_unembed=True).result()
            trace = []
            for step,(batch,count) in enumerate(batches):
                lr = d.old.cosine_lr(d.LR,step,8)
                fw = client.forward_backward(batch,loss_fn="cross_entropy")
                opt = client.optim_step(tinker.AdamParams(learning_rate=lr,beta1=.9,beta2=.999,
                                              eps=1e-8,weight_decay=0,grad_clip_norm=1.0))
                output = fw.result()
                opt.result()
                loss = -sum(w*p for datum, item in zip(batch,output.loss_fn_outputs,strict=True)
                            for w,p in zip(datum.loss_fn_inputs["weights"].data,item["logprobs"].data,strict=True)
                            if w)
                check(math.isfinite(loss), "Non-finite pilot loss")
                trace.append(dict(step=step+1, lr=lr, target_tokens=count, loss=loss))
            saved = client.save_weights_for_sampler("pilot_"+kind, ttl_seconds=None).result()
            self.finish(key,dict(adapter=saved.path,trace=trace),amount)
        result, charged = self.saved(key,specs)
        check(charged == amount and len(result["trace"]) == 8 and result["adapter"].startswith("tinker://"),
              "Pilot adapter evidence mismatch")
        return result


def generate(journal, fmt, rows):
    accepted, attempts, counts = {}, [], Counter()
    for attempt in range(1,5):
        pending = [r for r in rows if r["uid"] not in accepted]
        for i in range(0,len(pending),16):
            wave = pending[i:i+16]
            jobs = [(f"teacher_{r['index']}_{attempt}",r["prompt"],30000+4*r["index"]+attempt) for r in wave]
            answers = journal.sample("teacher",jobs)
            for row, answer in zip(wave,answers,strict=True):
                state, item = fmt.judge(row, answer)
                n = len(answer["tokens"])
                counts[state] += 1
                attempts.append(dict(index=row["index"], attempt=attempt, tokens=n,
                                     state=state, response_sha256=fingerprint(answer)))
                if item is not None:
                    accepted[row["uid"]] = (item, n-int(answer["tokens"][-1:] == [d.TSTOP]))
    paired = [(row,*accepted[row["uid"]]) for row in rows if row["uid"] in accepted]
    return paired, dict(attempts=attempts, counts=dict(counts), qualified=len(paired),
                        mean_teacher_tokens=sum(n for _,_,n in paired)/len(paired) if paired else 0)


def training_order(n):
    check(45 <= n <= 64, "Insufficient paired pilot rows")
    return (d.old.epoch_order(n,17,0) + d.old.epoch_order(n,17,1))[:64]


def pilot(journal, fmt, rows, tests):
    paired, generation = generate(journal,fmt,rows)
    gates = dict(at_least_45=len(paired)>=45, mean_at_least_2200=generation["mean_teacher_tokens"]>=2200)
    measured = dict(generation=generation, gates=gates, evaluation={}, training={})
    if not all(gates.values()):
        return measured
    order = training_order(len(paired))
    measured["paired_training_order"] = [paired[i][0]["uid"] for i in order]
    for kind in ("concise","thinking"):
        examples = [row["short"] if kind == "concise" else item for row,item,_ in paired]
        fit = journal.train(kind,examples,order)
        measured["training"][kind] = dict(steps=fit["trace"], adapter_sha256=fingerprint(fit["adapter"]),
                                         dataset_sha256=fingerprint(examples), rows=len(examples),
                                         total_training_tokens=sum(len(examples[i]["ids"]) for i in order))
        results = []
        for wave in (tests[:16],tests[16:20]):
            jobs = [(kind+"_"+str(r["seed"]),r["prompt"],r["seed"]) for r in wave]
            outputs = journal.sample(kind,jobs,fit["adapter"])
            for row,output in zip(wave,outputs,strict=True):
                ids = output["tokens"]
                stopped = output["stop_reason"] == "stop"
                terminal = ids[-1:] == [d.SSTOP]
                results.append(dict(uid=row["uid"],seed=row["seed"],tokens=len(ids),stopped=stopped,
                                    terminal=terminal,assistant_start=ids[:1] == [200001],
                                    response_sha256=fingerprint(output)))
        measured["evaluation"][kind] = results
        # Report every format and termination outcome, never score the 20 pilot answers.
        gates[kind+"_terminator_observed"] = any(r["terminal"] and r["stopped"] for r in results)
    return measured


def forecast(plan, report, journal):
    """Forecast by phase. Retain both the actual estimate and the admission margin."""
    if not all(report["gates"].values()):
        return dict(status="format_or_length_gate_failed", training_admitted=False)
    import statistics
    ev = report["evaluation"]
    samples = {k:math.ceil(statistics.mean(r["tokens"] for r in data)) for k,data in ev.items()}
    samples["long"] = max(samples.values())
    tokens = {k:math.ceil(v["total_training_tokens"]/64) for k,v in report["training"].items()}
    tokens["long"] = math.ceil(statistics.mean(r["long_tokens"] for r in plan["pilot_parents"]))
    teacher_cost = sum(Decimal(v[0]) for v in journal.db.execute("SELECT actual FROM jobs WHERE kind='teacher'"))
    qualified = report["generation"]["qualified"]
    per_accepted = teacher_cost/qualified
    prompts = sum(x["prefill"] for x in plan["eval_ids"])
    evaluation = {k:cost("student",prompts,n*1000) for k,n in samples.items()}
    base = cost("student",prompts,d.LIMIT*1000)
    first_two = (512-qualified)*per_accepted + base
    for kind in tokens:
        presentations = 512*(2+16) + (4096*2 if kind == "concise" else 0)
        first_two += 2*(cost("student",train=tokens[kind]*presentations)
                        + evaluation[kind]*(3 if kind == "concise" else 2))
    fourth = cost("student",train=tokens["thinking"]*4096*2) + evaluation["thinking"]
    third = fourth + 3584*per_accepted
    phases = {"1_2":first_two,"3":third,"4":fourth}
    snapshot = json.loads(journal.db.execute("SELECT admission FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone()[0])
    ledger = Decimal(str(snapshot["charged_usd"])) + Decimal(str(snapshot["reserved_usd"]))
    ledger += Decimal(usage(journal.db)["uncached_upper_usd"])
    keep = list(phases)
    while keep and ledger+sum(phases[k] for k in keep)*Decimal("1.5") > GLOBAL:
        keep.pop()
    return dict(training_admitted=False, status="review_and_live_ledger_required", observed_eval_lengths=samples,
                mean_training_tokens=tokens, planning_assumptions="Long evaluation uses the longer observed pilot mean. "
                "The untuned evaluation uses the token cap. T0 overlap and prices must be checked again before training.",
                phase_usd={k:str(v) for k,v in phases.items()}, ledger_plus_pilot_usd=str(ledger),
                projected_phases_at_1_5_margin=keep, requires_steps_1_2_cost_confirmation_before_phase_3_data=True)


def execute(doc=None):
    plan, fmt, rows, tests = d.prepare()
    plan["runner_sha256"] = d.sha256_file(Path(__file__))
    check((WORK/"PLAN.json").read_bytes() == encode(plan), "Run check on the identical plan before launch")
    path = WORK/JOURNAL
    if doc is not None:
        admission(doc, now())
        db = sqlite3.connect(path)
    else:
        check(path.is_file(), "No pilot results to replay")
        db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    with closing(db), ExitStack() as stack:
        journal = Journal(db, doc, stack, plan)
        result = pilot(journal,fmt,rows,tests)
        result.update(plan_sha256=fingerprint(plan), protocol=d.PROTOCOL, usage=usage(db),
                      forecast=forecast(plan,result,journal), training_admitted=False)
        check(result["usage"]["unresolved"] == 0, "Unresolved pilot calls")
        if doc is not None:
            freeze(WORK/"RESULT.json",result)
        else:
            check(encode(result) == (WORK/"RESULT.json").read_bytes(), "Pilot replay drift")
    print(encode(dict(usage=result["usage"],gates=result["gates"],qualified=result["generation"]["qualified"],
                      mean_teacher_tokens=result["generation"]["mean_teacher_tokens"],
                      forecast=result["forecast"],result_sha256=fingerprint(result))).decode(),end="")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("check","run","status","replay"))
    parser.add_argument("--admission",type=Path)
    args = parser.parse_args()
    if args.mode == "status":
        print(encode(status()).decode(),end="")
        return
    if args.mode == "run" and not args.admission:
        parser.error("An explicit T3 reservation is required")
    WORK.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (WORK/"pilot.lock").open("a+") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        doc = json.loads(args.admission.read_bytes()) if args.admission else None
        if args.mode == "check":
            if doc is not None:
                admission(doc,now())
            plan, *_ = d.prepare()
            plan["runner_sha256"] = d.sha256_file(Path(__file__))
            freeze(WORK/"PLAN.json",plan)
            print(encode(dict(plan_sha256=fingerprint(plan), maximum_usd=plan["max_usd"],caps=plan["caps"],
                         parents=len(plan["pilot_parents"]), evaluations=len(plan["eval_ids"]),
                         live_ledger_checked=doc is not None, training_admitted=False)).decode(),end="")
        else:
            execute(doc if args.mode == "run" else None)


if __name__ == "__main__":
    try:
        main()
    except d.Stop as err:
        raise SystemExit("Pilot stopped. " + str(err)) from None
    except Exception as err:
        raise SystemExit("Pilot stopped. " + type(err).__name__ + ". Check private journal before resuming.") from None
