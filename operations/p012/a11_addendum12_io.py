"""Up to three explicit recoveries. Service handshake first, separate evidence for every attempt."""
from __future__ import annotations

from contextlib import closing, contextmanager, ExitStack
from decimal import Decimal as D
import fcntl
import json
import os
import sqlite3

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12_fit as fit
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, cost, sha256


def readonly(path):
    check(path.is_file() and not path.is_symlink(),"Expected private SQLite evidence")
    return sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)


MAX_ATTEMPTS=3


def debit_name(name,index):
    check(1<=index<=MAX_ATTEMPTS,"Invalid recovery number")
    return "a11_11_"+name+"_interruption"+("" if index==1 else "_"+str(index))


def charge_loss(name,event,live,index):
    """Charge the abandoned part separately, keeping the original cell reservation open."""
    key=debit_name(name,index)
    missing=event["missing_samples"]
    amount=cost("student",prefill=sum(x["prefill"] for x in missing),sample=d.LIMIT*len(missing),
                train=event["extra_train_tokens"])
    if not amount:
        return None
    if live and not any(k==key for k,_,_ in io.ledger.snapshot()["jobs"]):
        io.admit(key,amount)
    return io.charge(key,amount,amount,live)


def request_spec(test,adapter):
    return dict(model=d.STUDENT,prefix_sha256=fingerprint(test["prompt"]),prefill=len(test["prompt"]),
                adapter_sha256=fingerprint(adapter) if adapter else None,parameters=d.parameters(test["seed"]))


def inspect_source(db,plan,bundle):
    """Reconstruct every original request before reissuing anything. No service calls."""
    req=plan["request"]
    plan_hash=fingerprint(plan)
    jobs={k:(p,h,t,r,s,a) for k,p,h,t,r,s,a in db.execute("SELECT * FROM jobs")}
    check(jobs and all(item[0]==plan_hash for item in jobs.values()),"Wrong journal or original execution")
    missing=[]
    adapter=None
    fit_job=jobs.pop("fit",None)
    if req["spec"]:
        check(fit_job is not None and fit_job[1]==fingerprint(req["training"]),"Wrong fit on disk")
        examples=bundle["data"][req["spec"]["data_key"]]
        if fit_job[3] is None:
            check(not jobs and fit_job[4:]==(None,None),"Mixed fit and evaluation interruption")
            return fit.training_loss(db,req,examples,plan_hash)
        check(sha256(fit_job[3]).hexdigest()==fit_job[4],"Corrupt saved final weights reference")
        done=json.loads(fit_job[3])
        adapter=done["adapter"]
        trace,following=fit.verified_prefix(db,req["spec"],examples,req["training"])
        check(adapter.startswith("tinker://") and following is None and fingerprint(trace)==done["trace_sha256"]
              and D(fit_job[5])==D(req["training"]["train_upper_usd"]), "Inconsistent completed fit")
        if fit.exists(db,"optimizer_states"):
            fit.audit_states(db,req["spec"],trace,plan_hash,complete=True)
    else:
        check(fit_job is None, "Unexpected fit in untuned evaluation")
    n=len(jobs)
    check(0<n<=len(bundle["tests"]) and (n%io.WAVE==0 or n==len(bundle["tests"])),
          "Missing key or incomplete request inventory")
    for i,test in enumerate(bundle["tests"][:n]):
        key=f"eval_{i:04d}"
        spec=request_spec(test,adapter)
        check(key in jobs and jobs[key][1]==fingerprint(spec),"Changed sampling input, adapter or seed")
        _,h,_,raw,stamp,amt=jobs[key]
        if raw is None:
            check(stamp is None and amt is None and i//io.WAVE==(n-1)//io.WAVE,
                  "Ambiguous sampling entry outside final wave")
            missing.append(dict(id=key,seed=test["seed"],prefill=spec["prefill"],request_sha256=h,
                                max_tokens=d.LIMIT))
        else:
            check(sha256(raw).hexdigest()==stamp, "Corrupt completed answer")
            reply=json.loads(raw)
            check(reply["stop_reason"] in ("length","stop") and len(reply["tokens"])<=d.LIMIT
                  and all(type(v) is int and v>=0 for v in reply["tokens"])
                  and D(amt)==cost("student",spec["prefill"],len(reply["tokens"])),
                  "Invalid completed answer or charge")
    check(missing, "No unknown answers. Use normal continuation for complete waves")
    return dict(kind="sampling",missing_samples=missing,retained_samples=n-len(missing),
                extra_train_tokens=0,discarded_steps=[],uncertain_step=None)


def fork(original,target,plan,bundle,name,index):
    """The old journal is only opened read-only. Tail removal is confined to a fresh private copy."""
    check(not target.exists() and not target.is_symlink(),"Recovery copy already exists")
    with closing(readonly(original)) as source:
        event=inspect_source(source,plan,bundle)
        receipt=charge_loss(name,event,True,index)
        record=encode(dict(details=event,admission=receipt))
        temp=target.with_suffix(f".{os.getpid()}.tmp")
        check(not temp.exists() and not temp.is_symlink(),"Unexpected recovery file")
        with closing(sqlite3.connect(temp)) as dest:
            source.backup(dest)
            dest.execute("PRAGMA journal_mode=DELETE")
            dest.execute("PRAGMA synchronous=FULL")
            with dest:
                # Only the fork is changed. All earlier journals remain available for replay.
                dest.execute("DROP TABLE IF EXISTS interruption")
                dest.execute("DROP TABLE IF EXISTS retained")
                dest.execute("CREATE TABLE interruption(id INTEGER PRIMARY KEY CHECK(id=1), record BLOB)")
                dest.execute("INSERT INTO interruption VALUES(1,?)",(record,))
                if event["kind"]=="training":
                    dest.execute("DELETE FROM steps WHERE step>?",(event["resume_step"],))
                    if fit.exists(dest,"pending_update"):
                        dest.execute("DELETE FROM pending_update")
                else:
                    dest.execute("CREATE TABLE retained(id TEXT PRIMARY KEY, response_sha TEXT NOT NULL)")
                    dest.execute("INSERT INTO retained SELECT id,response_sha FROM jobs WHERE response IS NOT NULL")
                n=dest.execute("DELETE FROM jobs WHERE response IS NULL").rowcount
                check(n==(1 if event["kind"]=="training" else len(event["missing_samples"])),
                      "Recovery inventory changed during snapshot")
            check(dest.execute("PRAGMA quick_check").fetchone()==("ok",),"Corrupt recovery copy")
        temp.replace(target)


class Journal(io.Journal):
    def sample(self,requests,*,teacher=False,adapter=None,reservation=None):
        check(not teacher and reservation is None and 1<=len(requests)<=io.WAVE,
              "Student-only recovery")
        found={r[0] for r in self.db.execute("SELECT id FROM jobs")}
        previous=[q for q in requests if q[0] in found]
        new=[q for q in requests if q[0] not in found]
        event=self.interruption["details"] if self.interruption else None
        missing={a["id"]:a["request_sha256"] for a in event["missing_samples"]} if event else {}
        new_ids={q[0] for q in new}
        if not new or (not previous and new_ids.isdisjoint(missing)):
            return super().sample(requests,adapter=adapter)
        check(self.live and event and event["kind"]=="sampling","Mixed wave requires a recovery receipt")
        check(set(missing)==new_ids and len(new)==len(missing),
              "Unregistered partial sampling wave")
        for key,prompt,seed in new:
            check(fingerprint(request_spec(dict(prompt=prompt,seed=seed),adapter))==missing[key],
                  "Reissue must preserve every sampling parameter")
        if not previous:
            return super().sample(requests,adapter=adapter)
        cached,a,_=super().sample(previous,adapter=adapter)
        fresh,b,_=super().sample(new,adapter=adapter)
        by_key={q[0]:r for q,r in zip(previous+new,cached+fresh,strict=True)}
        return [by_key[key] for key,_,_ in requests],a+b,None


def verify_fork(j,original,plan,bundle,name,index):
    """Offline as well as live. The original evidence must still reproduce the extra debit."""
    row=j.db.execute("SELECT record FROM interruption WHERE id=1").fetchone()
    check(row is not None,"Missing recovery record")
    with closing(readonly(original)) as old:
        event=inspect_source(old,plan,bundle)
        expected=encode(dict(details=event,admission=charge_loss(name,event,False,index)))
        check(row[0]==expected,"Interruption receipt differs from original evidence")
        if event["kind"]=="sampling":
            retained=dict(old.execute("SELECT id,response_sha FROM jobs WHERE response IS NOT NULL"))
            current=dict(j.db.execute("SELECT id,response_sha FROM jobs"))
            check(dict(j.db.execute("SELECT * FROM retained"))==retained and
                  all(current.get(k)==h for k,h in retained.items()),
                  "Previously received answer or sampler changed")
        else:
            n=event["resume_step"]
            prefix=[json.loads(r) for r, in j.db.execute("SELECT record FROM steps WHERE step<=? ORDER BY step",(n,))]
            check(fingerprint(prefix)==event["prefix_sha256"],"Recovered prefix differs from saved trajectory")
            if n:
                path=j.db.execute("SELECT adapter FROM optimizer_states WHERE step=?",(n,)).fetchone()
                check(path and fingerprint(path[0])==event["state_sha256"],"Wrong optimizer state selected")
    return json.loads(row[0])


@contextmanager
def writer(name):
    """One private writer per cell. Older v1 exclusively holds writer.lock during its own calls."""
    check(name.replace("_","").isalnum(),"Invalid writer ID")
    io.WORK.mkdir(mode=0o700,parents=True,exist_ok=True)
    with ExitStack() as group:
        if name.startswith("t3_") and name!=fit.TRIAL:
            from operations.p012.a11_addendum11_t3_runner import FIRST
            if name in FIRST:
                legacy=group.enter_context((io.WORK/"writer.lock").open("a+"))
                fcntl.flock(legacy,fcntl.LOCK_SH|fcntl.LOCK_NB)
        key="resume_check.lock" if name==fit.TRIAL else name+".writer.lock"
        lock=group.enter_context((io.WORK/key).open("a+"))
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def lineage(name):
    check(name.replace("_","").isalnum(),"Invalid journal name")
    choices=[io.WORK/(name+s+".sqlite") for s in ("",".resumed",".resumed2",".resumed3")]
    check(not any(p.is_symlink() for p in choices),"Linked journal")
    paths=[p for p in choices if p.is_file()]
    check(paths==choices[:len(paths)],"Missing earlier journal")
    return choices,paths


def history(paths,plan,bundle,name):
    """Validate each immediate parent independently, including earlier discarded tails and debits."""
    from types import SimpleNamespace
    out=[]
    for index,child in enumerate(paths[1:],1):
        with closing(readonly(child)) as db:
            check(not db.execute("SELECT 1 FROM jobs WHERE plan!=?",(fingerprint(plan),)).fetchone(),
                  "Changed plan in recovery chain")
            item=verify_fork(SimpleNamespace(db=db),paths[index-1],plan,bundle,name,index)
            receipt=item["admission"]
            out.append(dict(attempt=index,details=item["details"],admission=receipt,
                            extra_uncached_usd=receipt["uncached_upper_usd"] if receipt else "0"))
    return out


@contextmanager
def journal(name,plan,bundle,*,live=False,recover=False,admit=None):
    """No outbound calls on replay. A failed connection cannot consume a recovery or a debit."""
    os.umask(0o077)
    with ExitStack() as stack:
        if live:
            check(io.pilot.now()<io.pilot.DEADLINE,"Tinker window ended")
            stack.enter_context(writer(name))
        choices,paths=lineage(name)
        service=None
        if live:
            check(paths or not recover,"Original journal missing")
            pending=False
            if paths:
                with closing(readonly(paths[-1])) as latest:
                    if fit.exists(latest,"jobs"):
                        pending=bool(latest.execute("SELECT 1 FROM jobs WHERE response IS NULL").fetchone())
            if pending:
                check(recover,"Unknown outcome. Explicit recovery required")
                check(len(paths)<=MAX_ATTEMPTS,"Recovery limit reached")
                # No new reservation, copy or counter until the handshake succeeds.
                service=io.pilot.connect(stack)
                check(service is not None,"No live service session")
            if admit is not None:
                admit()
            if pending:
                history(paths,plan,bundle,name)
                fork(paths[-1],choices[len(paths)],plan,bundle,name,len(paths))
                paths.append(choices[len(paths)])
            elif not paths:
                paths=[choices[0]]
            # An empty copy, a completed fit and complete waves can all continue
            # in place. --recover is harmless in those cases, even at the limit.
        else:
            check(paths,"No journal to replay")
        db=stack.enter_context(closing(sqlite3.connect(paths[-1]) if live else readonly(paths[-1])))
        j=Journal(db,stack,plan,live)
        if service is not None:
            j.client=service
        j.interruptions=history(paths,plan,bundle,name)
        j.interruption=j.interruptions[-1] if j.interruptions else None
        yield j
        check(j.keys=={k for k, in db.execute("SELECT id FROM jobs")},"Extra T3 or T6 job")
        if live and len(paths)>1:
            check(history(paths,plan,bundle,name)==j.interruptions,"Recovered history changed during execution")
