"""Inkling-2 T3 fit and exact CPU replay of batch inputs, learning rates and losses."""
from __future__ import annotations

from array import array
from decimal import Decimal as D
import json
import math
import sys

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012.a11_addendum11_pilot_data import check, cost, encode, fingerprint, sha256
from operations.p012 import a11_addendum11_t3_io as io


def order(spec):
    n,seed,epochs = spec["n"],spec["seed"],spec["epochs"]
    indices = []
    for epoch in range(epochs):
        perm = d.old.epoch_order(n,seed,epoch)
        check(sorted(perm)==list(range(n)), "Invalid epoch order")
        indices.extend(perm)
    check(len(indices)==d.BATCH*spec["expected_steps"], "Incomplete training dose")
    return indices


def batches(spec, examples):
    check(len(examples)==spec["n"], "Training cardinality changed")
    indices = order(spec)
    for step in range(spec["expected_steps"]):
        positions = indices[d.BATCH*step:d.BATCH*(step+1)]
        batch,count = d.batch([examples[i] for i in positions])
        tokens = sum(len(examples[i]["ids"]) for i in positions)
        check(count==sum(len(examples[i]["ids"])-examples[i]["prefix"] for i in positions)
              and sum(x.model_input.length for x in batch)==tokens-d.BATCH, "Shift or loss mask changed")
        row = dict(step=step+1,lr=d.old.cosine_lr(d.LR,step,spec["expected_steps"]),
                   row_indices=positions,tokens=tokens,training_input_tokens=tokens-d.BATCH,target_tokens=count)
        yield row,batch


def pack(values):
    payload = array("d",values)
    check(payload.itemsize==8,"Unexpected float representation")
    if sys.byteorder!="little":
        payload.byteswap()
    return payload.tobytes()


def loss(batch,raw):
    values = array("d")
    values.frombytes(raw)
    if sys.byteorder!="little":
        values.byteswap()
    weights = (w for datum in batch for w in datum.loss_fn_inputs["weights"].data if w)
    result = -sum(w*p for w,p in zip(weights,values,strict=True))
    check(math.isfinite(result), "Non-finite training loss")
    return result


def targets(batch,output):
    # Store only the supervised log probabilities in the private journal.
    return pack(p for datum,answer in zip(batch,output.loss_fn_outputs,strict=True)
                for w,p in zip(datum.loss_fn_inputs["weights"].data,answer["logprobs"].data,strict=True) if w)


def train(journal, spec, examples, training):
    """One fit reservation is part of the enclosing cell. An uncertain fit cannot be resumed."""
    import tinker
    service = journal.service()
    check(training["dataset_sha256"]==fingerprint(examples) and training["order_sha256"]==fingerprint(order(spec)),
          "Fit changed after admission")
    journal.db.execute("CREATE TABLE steps(step INTEGER PRIMARY KEY,tokens INTEGER,record BLOB,values_blob BLOB)")
    journal.start({"fit":training})
    client = service.create_lora_training_client(base_model=d.STUDENT,rank=32,seed=spec["seed"],
                                                 train_mlp=True,train_attn=True,train_unembed=True).result()
    trace = []
    for row,batch in batches(spec,examples):
        check(io.pilot.now()<io.pilot.DEADLINE, "Tinker window ended during fit")
        fw = client.forward_backward(batch,loss_fn="cross_entropy")
        opt = client.optim_step(tinker.AdamParams(learning_rate=row["lr"],beta1=.9,beta2=.999,
                                                 eps=1e-8,weight_decay=0,grad_clip_norm=1.0))
        output = fw.result()
        opt.result()
        raw = targets(batch,output)
        row.update(loss=loss(batch,raw),target_logprobs_sha256=sha256(raw).hexdigest())
        with journal.db:
            journal.db.execute("INSERT INTO steps VALUES(?,?,?,?)",(row["step"],row["tokens"],encode(row),raw))
        trace.append(row)
        if row["step"]==1 or row["step"]%32==0:
            print(json.dumps(dict(id=spec["id"],step=row["step"],loss=row["loss"])),flush=True)
    saved = client.save_weights_for_sampler(spec["id"]+"_final",ttl_seconds=None).result()
    amount = cost("student",train=sum(row["tokens"] for row in trace))
    journal.finish("fit",dict(adapter=saved.path,trace_sha256=fingerprint(trace)),amount)


def fit(journal,spec,examples,training):
    saved = journal.saved("fit",training)
    if saved is None:
        train(journal,spec,examples,training)
        saved = journal.saved("fit",training)
    receipt,paid = saved
    check(receipt["adapter"].startswith("tinker://") and training["dataset_sha256"]==fingerprint(examples)
          and training["order_sha256"]==fingerprint(order(spec)), "Incorrect training binding")
    trace = []
    rows = journal.db.execute("SELECT step,tokens,record,values_blob FROM steps ORDER BY step")
    for (meta,batch),(step,n,stored,raw) in zip(batches(spec,examples),rows,strict=True):
        check(step==meta["step"] and n==meta["tokens"] and len(raw)==8*meta["target_tokens"],
              "Step number, tokens or supervised return changed")
        meta.update(loss=loss(batch,raw),target_logprobs_sha256=sha256(raw).hexdigest())
        check(encode(meta)==stored,"Training trace differs from offline replay")
        trace.append(meta)
    check(len(trace)==spec["expected_steps"] and receipt["trace_sha256"]==fingerprint(trace)
          and cost("student",train=sum(r["tokens"] for r in trace))==paid==D(training["train_upper_usd"]),
          "Training receipt differs from step evidence")
    return receipt["adapter"],trace,paid
