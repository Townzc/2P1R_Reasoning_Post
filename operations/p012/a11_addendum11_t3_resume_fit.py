"""Inkling training with private, optimizer-bearing recovery states and a CPU replay."""
from __future__ import annotations

import json
from itertools import islice

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_fit as fit
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012.a11_addendum11_pilot_data import check, cost, encode, fingerprint, sha256

INTERVAL = 256
STATE_TTL = 14*24*3600
TRIAL = "t3_resume_check_s17"


def exists(db, table):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone() is not None


def schemas(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS steps(
            step INTEGER PRIMARY KEY, tokens INTEGER, record BLOB, values_blob BLOB);
        CREATE TABLE IF NOT EXISTS pending_update(
            id INTEGER PRIMARY KEY CHECK(id=1), meta BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS optimizer_states(
            step INTEGER PRIMARY KEY, adapter TEXT NOT NULL, receipt BLOB NOT NULL);
    """)


def state_receipt(step, path, trace, plan):
    check(isinstance(path,str) and path.startswith("tinker://") and "/weights/" in path,
          "Expected a training checkpoint including optimizer state")
    return dict(step=step,state_sha256=fingerprint(path),trace_sha256=fingerprint(trace[:step]),
                plan_sha256=plan,optimizer=True,ttl_seconds=STATE_TTL)


def interval(spec, trial=False):
    return 64 if trial else INTERVAL if spec["arm"]=="R" else None


def audit_states(db, spec, trace, plan, *, complete=False, trial=False):
    """Only a prefix of the registered schedule can exist after a disconnect."""
    stride = interval(spec,trial)
    expected = [64] if trial and len(trace)>=64 else (
        list(range(stride,len(trace)+1,stride)) if stride else [])
    states = list(db.execute("SELECT step,adapter,receipt FROM optimizer_states ORDER BY step")) \
        if exists(db,"optimizer_states") else []
    steps = [n for n,_,_ in states]
    check(steps==expected or (not complete and expected and expected[-1]==len(trace)
                              and steps==expected[:-1]),"Optimizer state gap or wrong boundary")
    for n,path,raw in states:
        check(encode(state_receipt(n,path,trace,plan))==raw,"Changed optimizer checkpoint binding")
    return [(n,path,json.loads(raw)) for n,path,raw in states]


def verified_prefix(db, spec, examples, training):
    """Recompute each saved supervised loss before trusting either a prefix or a discarded tail."""
    check(training["dataset_sha256"]==fingerprint(examples) and
          training["order_sha256"]==fingerprint(fit.order(spec)), "Training binding changed")
    trace=[]
    n=db.execute("SELECT COUNT(*) FROM steps").fetchone()[0]
    check(0<=n<=spec["expected_steps"], "Too many recorded optimizer updates")
    records=db.execute("SELECT step,tokens,record,values_blob FROM steps ORDER BY step")
    it=fit.batches(spec,examples)
    for (meta,batch),(step,tokens,raw,values) in zip(islice(it,n),records,strict=True):
        check(step==meta["step"] and tokens==meta["tokens"] and
              len(values)==8*meta["target_tokens"],"Invalid saved step")
        meta.update(loss=fit.loss(batch,values),target_logprobs_sha256=sha256(values).hexdigest())
        check(encode(meta)==raw, "Saved step does not match replay")
        trace.append(meta)
    next_step=next(it)[0] if n<spec["expected_steps"] else None
    return trace,next_step


def training_loss(db, request, examples, plan):
    """Bound the wasted work. Old code did not journal its one outstanding forward pass."""
    spec=request["spec"]
    trace,following=verified_prefix(db,spec,examples,request["training"])
    legacy=not exists(db,"pending_update")
    states=[] if legacy else audit_states(db,spec,trace,plan)
    start=states[-1][0] if states else 0
    if legacy:
        check(not exists(db,"optimizer_states"),"Inconsistent legacy state")
        uncertain=following
    else:
        current=db.execute("SELECT meta FROM pending_update WHERE id=1").fetchone()
        if current:
            check(following is not None and current[0]==encode(following),"Unbound in-flight update")
        uncertain=following if current else None
    lost=trace[start:]
    tokens=sum(row["tokens"] for row in lost)+(uncertain["tokens"] if uncertain else 0)
    return dict(kind="training",legacy=legacy,resume_step=start,
                state_sha256=states[-1][2]["state_sha256"] if states else None,
                prefix_sha256=fingerprint(trace[:start]),discarded_steps=lost,
                uncertain_step=uncertain,extra_train_tokens=tokens,missing_samples=[])


def restore(service, path):
    check("/weights/" in path,"Cannot restore optimizer from sampling weights")
    return service.create_training_client_from_state_with_optimizer(path).result()


def train(journal, request, examples, *, trial=False):
    """Continue after the last verified update. Only final weights are used for sampling."""
    import tinker
    spec,training=request["spec"],request["training"]
    db=journal.db
    check(journal.live and not db.execute("SELECT 1 FROM jobs").fetchone(),
          "An existing fit must be replayed or explicitly recovered")
    schemas(db)
    trace,_=verified_prefix(db,spec,examples,training)
    states=audit_states(db,spec,trace,journal.plan,complete=True,trial=trial)
    check(not db.execute("SELECT 1 FROM pending_update").fetchone() and
          len(trace)==(states[-1][0] if states else 0), "Training must resume at a verified optimizer state")
    if trial:
        check(spec["id"]=="t3_concise_l_s17" and spec["expected_steps"]==128 and not trace,
              "Recovery check must start from the registered short L initialization")
    journal.start({"fit":training})
    service=journal.service()
    if states:
        client=restore(service,states[-1][1])
    else:
        client=service.create_lora_training_client(base_model=d.STUDENT,rank=32,seed=spec["seed"],
                      train_mlp=True,train_attn=True,train_unembed=True).result()
    stride=interval(spec,trial)
    run=TRIAL if trial else spec["id"]
    for meta,batch in islice(fit.batches(spec,examples),len(trace),None):
        check(io.pilot.now()<io.pilot.DEADLINE,"Tinker window ended during fit")
        step=meta["step"]
        with db:
            db.execute("INSERT INTO pending_update VALUES (1,?)",(encode(meta),))
        fw=client.forward_backward(batch,loss_fn="cross_entropy")
        opt=client.optim_step(tinker.AdamParams(learning_rate=meta["lr"],beta1=.9,beta2=.999,
                                               eps=1e-8,weight_decay=0,grad_clip_norm=1.0))
        output=fw.result()
        opt.result()
        raw=fit.targets(batch,output)
        meta.update(loss=fit.loss(batch,raw),target_logprobs_sha256=sha256(raw).hexdigest())
        with db:
            db.execute("INSERT INTO steps VALUES(?,?,?,?)",(step,meta["tokens"],encode(meta),raw))
            check(db.execute("DELETE FROM pending_update WHERE id=1").rowcount==1,"Missing update marker")
        trace.append(meta)
        if stride and step%stride==0 and (not trial or step==64):
            path=client.save_state(f"{run}_step{step}",ttl_seconds=STATE_TTL).result().path
            rec=state_receipt(step,path,trace,journal.plan)
            with db:
                db.execute("INSERT INTO optimizer_states VALUES(?,?,?)",(step,path,encode(rec)))
            if trial:
                client=restore(service,path)
        if step==1 or step%32==0:
            print(json.dumps(dict(id=run,step=step,loss=meta["loss"])),flush=True)
    check(len(trace)==spec["expected_steps"], "Incomplete resumed trajectory")
    audit_states(db,spec,trace,journal.plan,complete=True,trial=trial)
    amt=cost("student",train=sum(x["tokens"] for x in trace))
    receipt=dict(trace_sha256=fingerprint(trace))
    if not trial:
        final=client.save_weights_for_sampler(run+"_final",ttl_seconds=None).result()
        receipt["adapter"]=final.path
    journal.finish("fit",receipt,amt)
