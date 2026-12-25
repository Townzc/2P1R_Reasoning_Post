"""T4 validation-only supplement for the six existing 4B samplers. Never train."""
from __future__ import annotations

import argparse
import datetime as dt
from hashlib import sha256
import json
import math
import os
from zipfile import ZipFile

from operations.p012 import a11_addendum11_tinker as a


def prior(job):
    a.require(job["block"]=="T4" and job["learning_rate"]==a.LOWER[0], "Need one T4 anchor per group")
    return dict(job,run_id=f"a11_11_t4_4b_{job['task']}_{job['cell'].lower()}_prior_s17",
                learning_rate=a.ORIGINAL[a.M4], validation_only=True)


def anchors():
    return [j for j in a.plan() if j["block"]=="T4" and j["learning_rate"]==a.LOWER[0]]


def plan():
    return [prior(j) for j in anchors()]


def source(run_id):
    selected = [j for j in anchors() if prior(j)["run_id"]==run_id]
    a.require(len(selected)==1, "Unknown historical T4 sampler")
    anchor, = selected
    bound = a.binding(anchor)
    with ZipFile(a.reference(anchor)) as z:
        sampler = json.loads(z.read("training/SAMPLER.json"))["path"]
        evaluator = json.loads(z.read("evaluation/REQUEST.json"))
        sampled = json.loads(z.read("evaluation/USAGE.json"))["sampling"]
        a.require(sampler==evaluator["sampler_path"] and sampler.startswith("tinker://")
                  and "/sampler_weights/" in sampler and evaluator["learning_rate"]==a.ORIGINAL[a.M4],
                  "Historical sampler differs from prior evaluation")
    n = 5000 if anchor["task"]=="math" else 1319
    forecast = dict(train=0,prefill=math.ceil(sampled["prefill_tokens_uncached_upper"]*500/n),
                    sample=math.ceil(sampled["completion_tokens"]*500/n))
    b = dict(bound,job=prior(anchor),forecast_tokens=forecast,evaluations={"holdout500":bound["evaluations"]["holdout500"]})
    return b,sampler


def present(sdk, client, path):
    """A transient connection or permissions error does not prove expiry."""
    key = sdk.ParsedCheckpointTinkerPath.from_tinker_path(path)
    a.require(key.checkpoint_type=="sampler", "Expected sampler weights")
    try:
        items = client.list_checkpoints(key.training_run_id).result().checkpoints
    except sdk.NotFoundError:
        return False
    found = [r for r in items if r.tinker_path==path]
    if not found:
        return False
    a.require(len(found)==1 and found[0].checkpoint_type=="sampler"
              and found[0].base_model in (None,a.M4), "Ambiguous sampler metadata")
    end = found[0].expires_at
    return end is None or end>dt.datetime.now(dt.timezone.utc)


def run(run_id):
    from operations.p012 import a11_addendum11_ledger as ledger
    import tinker
    a.verify_sources()
    bound,path = source(run_id)
    root = a.RUNS/run_id
    a.require(not root.exists(), "Reconcile prior validation before resubmission")
    a.require(dt.datetime.now(dt.timezone.utc)<a.DEADLINE, "New launches closed")
    available = present(tinker,tinker.RestClient(),path)
    receipt = dict(run_id=run_id,available=available,validation_only=True,protocol=a.PROTOCOL,
                   reference_sha256=bound["reference_sha256"],sampler_sha256=sha256(path.encode()).hexdigest())
    if not available:
        root.mkdir(parents=True,exist_ok=False,mode=0o700)
        a.old.write_json(root/"UNAVAILABLE.json",receipt)
        return receipt
    rates = ledger.prices(a.M4)
    forecast = a.cost(bound["forecast_tokens"],rates)
    if not ledger.reserve(run_id,forecast):
        return dict(receipt,admitted=False)
    root.mkdir(parents=True,exist_ok=False,mode=0o700)
    os.environ["P012_CODE_COMMIT"] = a.SCIENCE
    a.old.write_json(root/"ADMISSION.json",dict(receipt,forecast_usd=str(forecast),
                                              forecast_tokens=bound["forecast_tokens"]))
    request = dict(a.common(bound,rates,forecast),mode="generate",n=1,sampler_path=path,
                   evaluation=bound["evaluations"]["holdout500"])
    a.old.run(request,root/"holdout500")
    result = a.score(request,root/"holdout500")
    a.require(result["questions"]==500,"Incomplete prior validation")
    tokens = dict(train=0,prefill=result["prefill"],sample=result["sample"])
    actual = a.cost(tokens,rates)
    report = dict(receipt,admitted=True,upper_usd=str(actual),tokens=tokens,evaluations={"holdout500":result})
    a.old.write_json(root/"RESULT.json",report)
    ledger.settle(run_id,actual)
    a.old.write_json(root/"COMPLETE.json",dict(success=True,result_sha256=a.sha256_file(root/"RESULT.json")))
    return report


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("plan","check","run"))
    cli.add_argument("run_id",nargs="?")
    args = cli.parse_args()
    os.umask(0o077)
    try:
        if args.action=="run":
            result = run(args.run_id)
        elif args.action=="check":
            a.verify_sources()
            result = [dict(j,forecast_tokens=source(j["run_id"])[0]["forecast_tokens"]) for j in plan()]
        else:
            result = plan()
        print(json.dumps(result),flush=True)
    except Exception as exc:
        raise SystemExit("Stopped. "+(str(exc) if isinstance(exc,a.Stop) else type(exc).__name__)) from None
