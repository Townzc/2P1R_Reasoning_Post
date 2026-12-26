"""Check every record written by the one-question rule.   env -u PYTHONSAFEPATH python -B check_live_heading_records.py CHECKOUT

For each record: the credential scanner is run again over the whole archive, the hit must lie in the recorded answer to the
recorded question, the hashes must match, and the reviewed policy must produce the same record from the archive alone.
"""
import hashlib, json, sys
from pathlib import Path
from zipfile import ZipFile

top = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(top))
from operations.p012 import a11_addendum9_evidence as ev, a11_addendum9_heading_policy as hp

h = lambda b: hashlib.sha256(b).hexdigest()
base = top/"reports/p012_20261111/amendment11_addendum9_results_v1"
bad = 0
for f in sorted((base/"verification/heading_records").glob("*.json")):
    r = json.loads(f.read_bytes())
    if "policy_sha256" not in r:            # the two one-shot records were checked in 20261226c and 20261226d
        continue
    z = ZipFile(base/"evidence"/(r["name"]+".zip"))
    files = {n: z.read(n) for n in z.namelist()}
    hits = [(n, m.start()) for n, b in files.items() for m in ev.SENSITIVE.finditer(b)]
    lines = files[r["member"]].splitlines()
    row = json.loads(lines[r["index"]])
    start = sum(len(x)+1 for x in lines[:r["index"]])
    ok = dict(hits=len(hits), hits_in_recorded_answer=bool(hits) and all(n == r["member"] and start <= at < start+len(lines[r["index"]]) for n, at in hits),
              hashes=(h(files[r["member"]]), h(lines[r["index"]]), h(row["text"].encode())) == (r["stream_sha256"], r["row_sha256"], r["text_sha256"]),
              question=row["id"] == r["uid"] or row.get("uid") == r["uid"],
              context=all(row["text"][c["span"][0]:c["span"][1]].lower().startswith(c["word"].lower()) and
                          row["text"][:c["span"][0]].endswith(c["before"][-20:]) for c in r["contexts"]),
              policy=h((top/"operations/p012/a11_addendum9_heading_policy.py").read_bytes()) == r["policy_sha256"],
              same_record_again=hp.inspect(r["name"], files) == r)
    ok["passed"] = all(v for k, v in ok.items())
    bad += not ok["passed"]
    print(r["name"], ok, [c["before"][-24:]+"["+c["word"]+"]"+c["after"][:40].replace("\n", " ") for c in r["contexts"]])
print("records that fail:", bad)
