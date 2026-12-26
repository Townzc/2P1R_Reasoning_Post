"""T3 formal entry point. Only the 'run' action can call Tinker."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import io as streams
import json
import logging
import os
from pathlib import Path
import re
import unittest

from operations.p012 import a11_addendum11_t3_data as data
from operations.p012 import a11_addendum11_t3_public as public
from operations.p012 import a11_addendum11_t3_runner as runner
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012.a11_addendum11_pilot_data import check, encode, sha256_file, fingerprint

ORIGIN = "origin/codex/icml-acl-2027"
TESTS = ("test_p012_a11_addendum11_t3_scoring.py","test_p012_a11_addendum11_t3_teacher.py",
         "test_p012_a11_addendum11_t3_runner.py")


def sources():
    root = Path("operations/p012")
    files = [root/("a11_addendum11_"+stem+".py") for stem in
             ("ledger","t1p","pilot","pilot_data","t3_io","t3_scoring","t3_teacher","t3_analysis",
              "t3_data","t3_fit","t3_runner","t3_public","t3")]
    files += [Path("experiments/p012")/name for name in ("evaluation.py","tinker_lora.py","a11_addendum9_t12.py")]
    files += [Path("tests")/name for name in TESTS]
    return {str(f):sha256_file(f) for f in files}


def tests():
    cases = unittest.TestSuite()
    for name in TESTS:
        cases.addTests(unittest.TestLoader().discover("tests",pattern=name))
    output = streams.StringIO()
    with redirect_stdout(output):
        result = unittest.TextTestRunner(stream=output).run(cases)
    check(result.wasSuccessful() and result.testsRun>=18 and not result.skipped,"T3 CPU suite failed")
    return dict(passed=result.testsRun,failed=0,skipped=0,provider_requests=0,files=list(TESTS),
                replay="Synthetic teacher ordering, two optimizer steps, full 1,000-question sampling and tamper tests.")


def files(bundle,cpu):
    jobs = runner.plans(bundle)
    items = dict(bundle["files"])
    items["REQUESTS.json"] = encode(jobs)
    items["CPU_TESTS.json"] = encode(cpu)
    items["BINDINGS.json"] = encode(dict(code_sha256=sources(),files_sha256=data.byte_index(items),
                                          released_order=list(runner.FIRST),protocol=d.PROTOCOL))
    return items


def publishable(folder,items):
    folder.mkdir(parents=True,exist_ok=True)
    check(not folder.is_symlink(),"Unexpected T3 output link")
    for name,raw in items.items():
        dest = folder/name
        check(Path(name).name==name and not dest.is_symlink(),"Unsafe T3 path")
        if not dest.exists():
            # Immutable evidence. A write never shadows a different recorded request or result.
            with dest.open("xb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
    data.check_files(folder,items)


def at_release(commit,paths):
    check(re.fullmatch("[a-f0-9]{40}",commit), "Full publication commit required")
    data.teacher.t0.git("merge-base","--is-ancestor",commit,ORIGIN)
    for path in paths:
        data.teacher.pinned(path,commit)


def prior(name,jobset,release):
    jobs,roster,cards = jobset
    check(name in runner.FIRST, "T3 cell on hold")
    complete = []
    for predecessor in runner.FIRST[:runner.FIRST.index(name)]:
        folder = runner.BASE/predecessor
        result = public.read(folder/"RESULT.json")
        check(result["execution_commit"]==release, "Previous job used a different release")
        names = ["REQUEST.json","OBSERVATIONS.jsonl","RESULT.json"]
        if predecessor!="t3_untuned":
            names.append("TRAINING.jsonl")
        rev = data.teacher.t0.git("log","-1","--format=%H",ORIGIN,"--",str(folder/"RESULT.json")).decode().strip()
        at_release(rev,[folder/key for key in names])
        public.cell(predecessor,jobs,roster,cards)
        complete.append(predecessor)
    runner.authorize(name,jobs,complete)
    return tuple(complete)


def check_execution(bundle,release):
    expected = files(bundle,tests())
    data.check_files(data.BASE,expected)
    at_release(release,[*map(Path,sources()),*(data.BASE/name for name in expected)])
    return public.manifests()


def execute(action,name=None,release=None):
    check(action in ("prepare","verify","run","replay"), "Unknown T3 operation")
    if action=="run":
        check(name in runner.FIRST,"No release for this fit")
    bundle = data.build()
    if action=="prepare":
        items = files(bundle,tests())
        publishable(data.BASE,items)
        public.manifests()
        return dict(files=data.byte_index(items),counts={k:v["rows"] for k,v in bundle["report"]["datasets"].items()})
    jobs = check_execution(bundle,release)
    if action=="verify":
        return dict(verified=True,release=release,requests=len(jobs[0]),order=list(runner.FIRST))
    check(name in jobs[0],"Unknown formal T3 cell")
    request = jobs[0][name]
    folder = runner.BASE/name
    if action=="run":
        complete = prior(name,jobs,release)
        check(not (folder/"RESULT.json").exists(),"T3 result already exists. Use replay")
        live = runner.run(bundle,request,release,live=True,completed=complete)
        # Close the paid client and reopen the journal read-only. The raw teacher and
        # student token streams remain private. Only redacted records are exported.
        replay = runner.run(bundle,request,release)
        check(live==replay,"Live and offline formal evidence disagree")
        publishable(folder,replay)
    else:
        replay = runner.run(bundle,request,release)
        data.check_files(folder,replay)
    stats = public.cell(name,*jobs)
    result = json.loads(replay["RESULT.json"])
    return dict(id=name,verified=True,result_sha256=fingerprint(result),
                uncached_upper_usd=result["uncached_upper_usd"],summary=stats)


def main():
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("prepare","verify","run","replay"))
    parser.add_argument("--release")
    parser.add_argument("--cell")
    args = parser.parse_args()
    if args.action!="prepare" and not args.release:
        parser.error("Supply the complete published release id")
    if (args.action in ("run","replay")) != bool(args.cell):
        parser.error("Exactly one cell for run or replay")
    print(encode(execute(args.action,args.cell,args.release)).decode(),end="")


if __name__=="__main__":
    try:
        main()
    except d.Stop as exc:
        raise SystemExit(str(exc)) from None
    except Exception as exc:
        raise SystemExit("T3 stopped. "+type(exc).__name__+". Inspect local journal before any recovery.") from None
