"""Additional audit conditions for accepted B v3. Keep the reviewed worker sources frozen."""
from __future__ import annotations
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import time

from experiments.p012 import a11_addendum9 as tr
from operations.p012 import (a11_note1_control as ctrl, a11_note1_rebuild as replay,
                             a11_note1_smoke as smoke, a11_addendum9_evidence as ev)

L = tr.run_id("qwen_instruct","gsm8k",20261203,"L",3e-6)
BASE = tr.ROOT/"note1"
PAIR = "CONTROL_PAIR_3E6.json"


# Independently recomputed from the original two published trainer_state files.
R_LOSSES_SHA = "661c37cdb8afb130001dda6ae93eaf147bf41d7dec558f1067315f2f60ed2500"
L_TRACE_SHA = "44fe1f15f8deb30546844da32de58fb6232d0c6d106036ca08ea4379f82194fd"


def validate(proof):
    r,l=proof["final_r"],proof["l_replay"]
    ev.require(r["pass"] and r["control_intermediate_steps"]==[] and r["trace"]["steps"]==1024 and
               r["trace"]["matched"] and r["trace"]["max_abs_error"]==0 and
               r["trace"]["original_sha256"]==r["trace"]["control_sha256"]==
               replay.fingerprint(r["trace"]["control_losses"]) and len(r["trace"]["control_losses"])==1024
               and set(r["endpoints"])=={ctrl.SOURCE} and r["source"]==ctrl.SOURCE and r["verdict_sha256"]==ctrl.VERDICT_SHA and
               l["pass"] and l["source"]==L and l["trace"]["matched"],"Unverified 3e-6 control")
    ev.require(r["trace"]["original_sha256"]==R_LOSSES_SHA and l["trace"]["steps"]==128 and
               l["trace"]["original_sha256"]==l["trace"]["replay_sha256"]==L_TRACE_SHA,
               "Control trajectories differ from the original releases")
    for row,key in ((l,L),(r,ctrl.SOURCE)):
        ev.require(row["original_training_commit"]==replay.B2 and row["worker_sha256"]==replay.WORKER_SHA
                   and row["before_note_sha256"]==replay.BEFORE_SHA and
                   (row["original_manifest_sha256"],row["original_state_sha256"])==replay.PINS[key],
                   "Unbound original control source")
    refs=replay.prior()
    for name in (*ctrl.ENDPOINTS,L):
        row=(l if name==L else r)["endpoints"][name]
        ev.require(row["matched"] and row["weights_sha256"]==row["original_weights_sha256"]==
                   refs[name]["original_shards"],"Wrong control weights")


def controls(announce,hold):
    ready=BASE/PAIR
    if not ready.exists():
        if not (ctrl.CONTROL/ctrl.SOURCE).exists():
            hold(10)
        announce("note1_final_control",run=ctrl.SOURCE)
        ctrl.run()
        if not (replay.REPLAY/L).exists():
            hold(10)
        announce("note1_replay",run=L)
        replay.rebuild(L)
        evidence=dict(final_r=tr.read(ctrl.receipt_path()),l_replay=tr.read(replay.receipt_path(L)))
        validate(evidence)
        ev.publish(ready,ev.encode(evidence))
        announce("note1_controls_passed")
    validate(tr.read(ready))


def run_queue():
    """Same C1 training and evaluation functions, with two extra admission checks."""
    from operations.p012 import a11_addendum9_queue as q
    normal_train, normal_recover = q.train, q.note.recover
    def checked_train(*args,**kwargs):
        fit=normal_train(*args,**kwargs)
        smoke.verify_host(tr.ROOT,fit[0],minimum=1)
        return fit
    def checked_recover(announce,hold):
        controls(announce,hold)
        normal_recover(announce,hold)
    q.train,q.note.recover=checked_train,checked_recover
    try:
        q.run_queue()
    finally:
        q.train,q.note.recover=normal_train,normal_recover


def retire_control(commit,digest):
    """Remove only verified final-only control copies after confirmed publication of both comparisons."""
    ev.require(re.fullmatch("[a-f0-9]{40}",commit) and ev.sha256_file(BASE/PAIR)==digest,"Unbound pair")
    proof=tr.read(BASE/PAIR)
    validate(proof)
    ev.require(proof["final_r"]==tr.read(ctrl.receipt_path()) and
               proof["l_replay"]==tr.read(replay.receipt_path(L)), "Host control receipts differ")
    dest=BASE/"CONTROL_FINAL_RETIRED.json"
    intent=dest.with_suffix(".intent")
    plan=dict(commit=commit,pair_sha256=digest,shards={})
    dirs={}
    for name in ctrl.ENDPOINTS:
        ckpt=ev.directory(tr.ROOT,"training","note1_control",name,"checkpoint")
        dirs[name]=ckpt
        expected=proof["final_r"]["endpoints"][name]["weights_sha256"]
        found=replay.shard_hashes(ckpt)
        ev.require((found==expected or intent.exists()) and set(found.items())<=set(expected.items()),
                   "Final control weight changed")
        plan["shards"][name]=expected
    ev.publish(intent,ev.encode(plan))
    for name,ckpt in dirs.items():
        for key,dg in plan["shards"][name].items():
            ev.require(ev.SHARD.fullmatch(key),"Invalid control shard name")
            path=ckpt/key
            if not path.exists():
                continue
            info=path.lstat()
            ev.require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and ev.sha256_file(path)==dg,
                       "Changed control shard")
            path.unlink()
        ev.syncdir(ckpt)
    ev.publish(dest,ev.encode(plan))
    return plan


def collect_pair(pub):
    target=pub.BASE/"note1"/"controls"
    if (pub.HERE/"control_pair_done").exists():
        return
    if not pub.remote("if test -f note1/"+PAIR+"; then echo ready; fi").strip():
        return
    raw=pub.remote("cat note1/"+PAIR)
    ev.require(not ev.SENSITIVE.search(raw),"Private fields in control report")
    validate(json.loads(raw))
    path=pub.store(target/PAIR,raw)
    receipt=target/"CONTROL_FINAL_RETIRED.json"
    if receipt.is_file():
        # A failed push after a successful unlink must resume at the last local commit.
        prior=tr.read(receipt)
        rev=pub.git("log","-1","--format=%H","HEAD","--",path)
        ev.require(prior["pair_sha256"]==ev.sha(raw) and prior["commit"]==rev and
                   pub.git("rev-parse",rev+":"+str(path))==pub.git("hash-object",path) and
                   prior==json.loads(pub.remote("cat note1/CONTROL_FINAL_RETIRED.json")),
                   "Retirement changed during publication recovery")
        pub.release([receipt],"Record final-only R control retirement")
        pub.store(pub.HERE/"control_pair_done",ev.encode(prior))
        return
    revision=pub.release([path],"Publish the final-only R and exact L controls at 3e-6")
    revision=pub.git("log","-1","--format=%H",revision,"--",path)
    cmd=("cd code && /root/p012-a11-envs/train/bin/python -B -m operations.p012.a11_note1_conditions "
         "retire "+revision+" "+ev.sha(raw)+" 2>>../logs/note_ack.log")
    ack=json.loads(pub.remote(cmd))
    ev.require(ack["pair_sha256"]==ev.sha(raw) and ack["commit"]==revision,"Wrong control retirement")
    pub.release([pub.store(target/"CONTROL_FINAL_RETIRED.json",ev.encode(ack))],"Record final-only R control retirement")
    pub.store(pub.HERE/"control_pair_done",ev.encode(ack))


def collect():
    from operations.p012 import a11_addendum9_publish as pub
    with (pub.HERE/"publisher.lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        last=0.
        while True:
            if time.monotonic()-last>=290:
                try:
                    pub.audit()
                    last=time.monotonic()
                except Exception as e:
                    pub.log("audit check",type(e).__name__)
            try:
                collect_pair(pub)
                if pub.cycle():
                    ev.require((pub.HERE/"control_pair_done").exists(),"Missing second control")
                    result=smoke.verify_published(pub.BASE,minimum=144)
                    pub.release([pub.store(pub.BASE/"note1"/"FIRST_LOSSES.json",ev.encode(result))],
                                "Recheck the initial losses for all original C1 fits")
                    pub.log("all releases complete")
                    return
                (pub.HERE/"heartbeat").write_text(pub.stamp()+"\n")
            except Exception as e:
                pub.log("publication pending",type(e).__name__,str(e) if isinstance(e,ValueError) else "")
            time.sleep(20)


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["collect","retire"])
    parser.add_argument("proof",nargs="*")
    opt=parser.parse_args()
    if opt.mode=="collect":
        collect()
    else:
        print(json.dumps(retire_control(*opt.proof)))
