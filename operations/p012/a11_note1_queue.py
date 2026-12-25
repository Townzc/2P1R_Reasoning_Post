"""Single-GPU follow-on measurements. The original queue owns the GPU lock throughout."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess as sp
import time

from experiments.p012 import a11_addendum9 as tr, a11_note1_eval as ne
from experiments.p012.evaluation import sha256_file
from experiments.p012.local_b0 import launch
from operations.p012 import a11_addendum9_gate as gate, a11_note1_evidence as notes
from operations.p012.a11_addendum9_evidence import require, encode, publish
from operations.p012.a11_gpu_exec import device_uuid

ROOT = tr.ROOT
NOTE = ROOT/"note1"
EVAL = "experiments.p012.a11_note1_eval"
M1 = "experiments.p012.a11_note1_m1"


def revision():
    head = (NOTE/"B3.head").read_text().strip()
    require(re.fullmatch("[0-9a-f]{40}",head), "Missing Note 1 revision")
    return head


def check():
    revision()
    meta=tr.read(notes.REVIEW/"BINDINGS.json")
    for name, expected in meta["source_sha256"].items():
        require(sha256_file(Path(name)) == expected, "Note 1 source drift: "+name)
    for name, expected in meta["input_sha256"].items():
        require(sha256_file(Path(name)) == expected, "Note 1 review input drift: "+name)
    from operations.p012 import a11_note1_rebuild as replay
    for source in replay.sources():
        replay.original(source)
    for family in tr.FAMILIES.values():
        summary=tr.read(notes.REVIEW/f"MASK_{family}_SUMMARY.json")
        for task in tr.RATES:
            for key,path in data_files(task,tr.DRAWS).items():
                require(sha256_file(path)==summary["groups"][key]["input_sha256"], "M1 data changed")
    require((NOTE/"REQUIRED").exists(), "Missing Note 1 retirement guard")


def data_files(task,draws):
    groups = {f"{task}_{d}":ROOT/"data"/task/str(d)/"p512_k1.jsonl" for d in draws}
    return {**groups,f"{task}_held":ROOT.parent/"private/a11_grid_data"/task/"holdout500_k1.jsonl"}


def environment(phase):
    return dict(gate.environment(phase), P012_CODE_COMMIT=revision())


def gpu(path, phase, module, args):
    # Admission happens at measurement boundaries. A review hold does not kill active work.
    gate.admit(0)
    timing = path/"TIMING.json"
    if timing.exists():
        saved=tr.read(timing)
        require(saved["success"] and saved["code_commit"]==revision(), "Prior measurement requires inspection")
        return
    py = gate.PY[phase]
    cmd = [py,"-B","-m",module,*map(str,args)]
    if phase == "eval":
        cmd = [py,"-B","-m","operations.p012.a11_gpu_exec","--worker","0",device_uuid(0),*cmd]
    env=environment(phase)
    old=os.environ.copy()
    try:
        os.environ.clear()
        os.environ.update(env)
        launch(path, "generation" if phase=="eval" else "teacher_forcing", cmd, 0, "GPU-1")
    finally:
        os.environ.clear()
        os.environ.update(old)


def score(job, request):
    out = job/request["mode"]
    out.mkdir(exist_ok=True)
    publish(out/"REQUEST.json", encode(request))
    gpu(out,"eval",EVAL,["generate",out])
    if not (out/"row.json").exists():
        with (out/"score.log").open("a") as f:
            sp.run([gate.PY["eval"],"-B","-m",EVAL,"score",str(out)],check=True,
                   env=environment("eval"),stdout=f,stderr=sp.STDOUT)
    return tr.read(out/"row.json")


def measure(name, announce, replay_path=None, replay=None):
    if (NOTE/"ready"/(name+".json")).exists():
        return
    if name in notes.pre_note() and replay is None:
        # The pre-Note checkpoints are handled by the separate closed replay list.
        return
    gate.admit(0)
    sig=tr.read(ROOT/"completed"/(name+".json"))
    req=tr.read(ROOT/"evaluations"/name/"REQUEST.json")
    run=sig["run"]
    task,model=req["task"],req["model"]
    draws=(req["draw"],) if run else tr.DRAWS
    family=tr.FAMILIES[model]
    base=tr.model_spec(family)
    tokenizer=ROOT.parent/"assets"/base["repo"].replace("/","__")
    checkpoint=tokenizer
    measured={}
    announce("note1_m1",endpoint=name)
    if run:
        checkpoint=replay_path or ROOT/"training"/run/"checkpoint"
        measured=notes.shards(checkpoint)
        require(measured==notes.original(ROOT,name,run), "Wrong M1 weights")
        require(sha256_file(ROOT/"training"/run/"CHECKPOINT_FILES.json")==sig["checkpoint_manifest_sha256"],
                "Unbound M1 source")
    else:
        for f in base["files"]:
            require(sha256_file(tokenizer/f["path"])==f["sha256"], "Untuned source changed")
    job=NOTE/"jobs"/name
    job.mkdir(exist_ok=True)
    measure_dir=job/"teacher_forcing"
    measure_dir.mkdir(exist_ok=True)
    args=["forward","--family",family,"--model",checkpoint,"--tokenizer",tokenizer,"--out",job/"m1"]
    for key,path in data_files(task,draws).items():
        args.extend(["--data",f"{key}={path}"])
    gpu(measure_dir,"train",M1,args)
    if notes.is_m3(req):
        announce("note1_m3",endpoint=name)
        score(job,ne.m3_request(model,req["draw"],req["arm"],req["attempt"]))
    elif not run:
        announce("note1_m2",endpoint=name)
        a=tr.read(ROOT/"evaluations"/name/"baseline.json")["val_correct"]
        bc=score(job,dict(mode="m2_val",model=model,task=task))
        counts=dict(a=a,b=bc["b"],c=bc["c"])
        choice=dict(validation_correct=counts,selected=ne.select(counts))
        publish(job/"VALIDATION_DECISION.json",encode(choice))
        score(job,dict(mode="m2_test",model=model,task=task,validation_correct=counts))
    notes.pack(ROOT,name,measured,replay)
    announce("note1_ready",endpoint=name)


def recover(announce,hold_for_space):
    from operations.p012 import a11_note1_rebuild as replay
    # Prioritize the registered 3e-6 stratum. Do not consult an outcome when scheduling.
    for source in sorted(replay.sources(),key=lambda s:"_lr3em06_" not in s):
        endpoints=replay.endpoints(source)
        if all((NOTE/"ready"/(n+".json")).is_file() for n in endpoints):
            continue
        if not replay.receipt_path(source).exists():
            notified=False
            while any(replay.REPLAY.glob("*/checkpoint/*.safetensors")):
                gate.admit(0)
                if not notified:
                    announce("note1_waiting_for_retirement",run=source)
                    notified=True
                time.sleep(5)
            hold_for_space(32 if len(endpoints)==4 else 10)
        announce("note1_replay",run=source)
        weights=replay.rebuild(source)
        report=tr.read(replay.receipt_path(source))
        for name in endpoints:
            if (NOTE/"ready"/(name+".json")).is_file():
                continue
            measure(name,announce,weights[name],report)
    require(all((NOTE/"ready"/(n+".json")).is_file() for n in notes.pre_note()), "Incomplete M1 replays")
    announce("note1_replay_complete")
