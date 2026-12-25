"""Addendum 10 rule E. Scope all changes to the controller and offline replay.

No training or generation module, original score, or B2/B3 binding is modified.
The two single-threaded controllers enter these scopes before doing any work.
"""
from __future__ import annotations
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path

from operations.p012 import a11_addendum9_analysis as a, a11_addendum9_queue as q

PROTOCOL = "2148643bb16ea609d878d9f5c991c7838e053ecb"
FIRST = a.DRAWS[0]
LOW = 1e-7
require = q.ev.require
ORIGINAL = a.outer_rate


def initial(task, model, rows):
    """Validate precisely twelve first-draw finals. R intermediate and test labels have no role."""
    require(task == "math" and model in a.MODELS, "Invalid E group")
    counts = {}
    for row in rows:
        if (row["task"],row["model"],row["draw"]) != (task,model,FIRST):
            continue
        arm, rate = row["arm"], row["lr"]
        if rate not in a.GRIDS[task] or row["epoch"] != a.EPOCHS[arm][-1]:
            continue
        require((arm,rate) not in counts, "Duplicate E row")
        counts[arm,rate] = a.checked_count(row["val_correct"])
    require(set(counts)=={(arm,r) for arm in a.ARMS for r in a.GRIDS[task]}, "Need all 12 E rows")
    return counts


def rule(counts, baseline):
    maximum = max(counts.values())
    return dict(protocol=PROTOCOL, untuned_val_correct=a.checked_count(baseline),
                max_final_val_correct=maximum, final_count=len(counts), applies=baseline>=maximum)


def amend(decision, info):
    proposed = decision["extra_lr"]
    suppress = info["applies"] and proposed==LOW
    return dict(decision, extra_lr=None if suppress else proposed,
                rule_e=dict(info, original_extra_lr=proposed, suppressed=suppress,
                            outcome="no_lower_extension_by_rule_E" if suppress else "original_rule"))


@contextmanager
def replace(module, name, replacement):
    original = getattr(module, name)
    setattr(module, name, replacement)
    try:
        yield
    finally:
        setattr(module, name, original)


@contextmanager
def scheduler():
    """Run the reviewed untuned validation once before the first MATH boundary call."""
    boundary, evaluate = q.boundary, q.evaluate
    cache = {}
    def once(req, run=None, retry_used=False):
        if run or req["task"]!="math" or req.get("epoch")!=0:
            return evaluate(req, run, retry_used)
        key=req["model"]
        if key not in cache:
            cached=evaluate(req, run, retry_used)
            require(all(cached[0][k]==v for k,v in req.items()),"Wrong E baseline")
            cache[key]=cached
        return cache[key]
    def decide(task,model,arm,rows):
        if task!="math":
            return boundary(task,model,arm,rows)
        counts=initial(task,model,rows)
        baseline=once(dict(task=task,model=model,epoch=0))[0]["val_correct"]
        return amend(boundary(task,model,arm,rows), rule(counts,baseline))
    with replace(q,"boundary",decide), replace(q,"evaluate",once):
        yield


def _baseline(base, model):
    rows = [json.loads(p.read_bytes()) for p in (base/"rows").glob("*/baseline.json")]
    candidates=[r for r in rows if r["task"]=="math" and r["model"]==model and r["epoch"]==0]
    require(len(candidates)==1, "Need one verified MATH baseline")
    return a.checked_count(candidates[0]["val_correct"])


def verify_decision(base, name, info):
    """Reconstruct E from public original validation rows and the original untuned prompt."""
    task, model, arm = info["task"], info["model"], info["cell"]
    require(name==f"{task}_{model}_{arm}.json" and info["draw"]==FIRST, "Decision identity mismatch")
    if task!="math":
        require("rule_e" not in info and q.tr.extension(task,info["validation_correct"])==info["extra_lr"],
                "GSM8K rule changed")
        return
    rows=[json.loads(p.read_bytes()) for p in (base/"rows").glob(f"*_{model}_math_{FIRST}_*/*/row.json")]
    counts=initial(task,model,rows)
    expected=amend(q.boundary(task,model,arm,rows),rule(counts,_baseline(base,model)))
    require(expected==info, "E decision not bound to the first twelve validation results")


def publish_decisions(pub):
    """Use identical publication paths. File content records any suppressed lower edge explicitly."""
    files=[]
    names={f"{task}_{model}_{arm}.json" for task in a.GRIDS for model in a.MODELS for arm in a.ARMS}
    for name in pub.remote("ls -1 decisions").decode().splitlines():
        require(name in names|{"FIRST_FORECAST.json"}, "Unexpected decision name")
        out=pub.BASE/"decisions"/name
        if out.exists() and (pub.HERE/"reported"/name).exists():
            continue
        info=pub.json_remote("decisions/"+name)
        if name!="FIRST_FORECAST.json":
            verify_decision(pub.BASE,name,info)
        files.append(pub.store(out,q.ev.encode(info)))
    if files:
        pub.release(files,"Publish C1 validation decisions and measured forecasts")
        for p in files:
            pub.store(pub.HERE/"reported"/p.name,p.read_bytes())


@contextmanager
def lower_edge(applies):
    def edge(task, counts):
        candidate=ORIGINAL(task,counts)
        return None if task=="math" and applies and candidate==LOW else candidate
    with replace(a,"outer_rate",edge):
        yield


def counts_for(model, entries):
    return initial("math",model,(dict(model=model,task="math",draw=d,arm=arm,lr=lr,epoch=epoch,
                                      val_correct=row["val_correct"])
                                 for (d,arm,lr,epoch),row in entries.items()))


@contextmanager
def analysis():
    """Only the lower edge changes. Reuse all reviewed endpoint and prediction calculations."""
    from operations.p012 import a11_note1_analysis as notes
    original_block, original_l = a.block, notes.primary_l
    def block(task,model,rows,baseline,reports):
        if task!="math":
            return original_block(task,model,rows,baseline,reports)
        counts=counts_for(model,rows)
        info=rule(counts,baseline)
        with lower_edge(info["applies"]):
            result=original_block(task,model,rows,baseline,reports)
        for arm,d in result["expansion"].items():
            prior=ORIGINAL(task,d["initial_val_correct"])
            d["rule_e"]=amend(dict(extra_lr=prior),info)["rule_e"]
        result["rule_e"]=info
        return result
    def primary_l(task,model,index):
        if task!="math":
            return original_l(task,model,index)
        rows={key[2:]:row for key,row in index.items() if key[:2]==(task,model)}
        info=rule(counts_for(model,rows),untuned[task,model])
        with lower_edge(info["applies"]):
            return original_l(task,model,index)
    untuned={}
    prompts=notes.prompts
    def compare_prompts(rows,index):
        rows=list(rows)
        untuned.clear()
        # Only omi2 is the original validation. The winner of M2 is never used in E.
        untuned.update({(r["task"],r["model"]):r["validation"]["omi2"] for r in rows})
        return prompts(rows,index)
    with replace(a,"block",block), replace(notes,"primary_l",primary_l), replace(notes,"prompts",compare_prompts):
        yield


def expected_grid(base, observed):
    """Independent closeout checks all 16 decisions, all rates, and their evidence digests."""
    from operations.p012 import a11_addendum9_closeout as co
    expected,files=set(),set()
    for task,rates in co.RATES.items():
        for model in co.MODELS:
            prefix=task,model,co.DRAWS[0]
            original={arm:{r:co_val(observed,(*prefix,arm,r,epochs[-1])) for r in rates}
                      for arm,epochs in co.EPOCHS.items()}
            skip=task=="math" and _baseline(base,model)>=max(max(x.values()) for x in original.values())
            for arm,epochs in co.EPOCHS.items():
                best=min(rates,key=lambda r:(-original[arm][r],r))
                extension=co.EXTEND[task].get(best)
                if skip and extension==1e-7:
                    extension=None
                name=f"{task}_{model}_{arm}.json"
                files.add(name)
                raw=co.read(base/"decisions"/name)
                info=json.loads(raw)
                verify_decision(base,name,info)
                require(info["extra_lr"]==extension and
                        {float(k):v for k,v in info["validation_correct"].items()}==original[arm],
                        "E replay mismatch")
                for draw in co.DRAWS:
                    for rate in rates+((extension,) if extension else ()):
                        for epoch in epochs:
                            key=task,model,draw,arm,rate,epoch
                            expected.add(key)
                            require(key in observed and observed[key]["boundary_sha256"]==(
                                co.digest(raw) if rate==extension else None), "Missing or unbound endpoint")
    require(set(observed)==expected, "Unadmitted or missing C1 outputs")
    require({p.name for p in (base/"decisions").glob("*.json")}-{"FIRST_FORECAST.json"}==files,
            "Unregistered C1 decision")
    return expected


def co_val(observed,key):
    require(key in observed,"Missing registered first-draw endpoint")
    return a.checked_count(observed[key]["val_correct"])


@contextmanager
def collector(pub):
    from operations.p012 import a11_addendum9_closeout as co
    with analysis(), replace(pub,"decisions",lambda: publish_decisions(pub)), replace(co,"expected_grid",expected_grid):
        yield
