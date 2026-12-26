"""Check one record that lets a single probability heading pass the C1 credential scan.

Usage: check_heading_record.py CHECKOUT RECORD.json
CHECKOUT is a worktree that holds the published evidence. The scan pattern comes from the
evidence module in that checkout. Every other rule here is written again from the record.
"""
import hashlib, json, re, sys
from pathlib import Path
from zipfile import ZipFile

top, record = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
sys.path.insert(0, str(top))
from operations.p012 import a11_addendum9_evidence as ev

h = lambda b: hashlib.sha256(b).hexdigest()
base = top / "reports/p012_20261111/amendment11_addendum9_results_v1"
name = record["name"]
z = ZipFile(base / "evidence" / (name + ".zip"))
hits = [(n, m.start(), m.group().decode()) for n in z.namelist() for m in ev.SENSITIVE.finditer(z.read(n))]
raw = z.read("validation/generation/raw.jsonl")
lines = raw.splitlines()
row = json.loads(lines[record["index"]])
a, b = record["heading_slice"]
heading = row["text"][a:b]
at = hits[0][1] if len(hits) == 1 else -1
start = sum(len(x) + 1 for x in lines[:record["index"]])

# Rebuild the one-shot source: five literals change, every other byte stays.
template = (top / record["template_file"]).read_text()
source = template
for key, value in dict(NAME=name, STREAM=record["stream_sha256"], ROW=record["row_sha256"],
                       TEXT=record["text_sha256"], HEADING=heading).items():
    source, n = re.subn(rf'^{key} = ".*"$', lambda _: f"{key} = {json.dumps(value)}", source, flags=re.M)
    assert n == 1, key

out = dict(
    name=name,
    scanner_matches=[(n, t) for n, _, t in hits],
    only_match_is_in_the_recorded_row=len(hits) == 1 and hits[0][0].startswith("validation/")
        and start <= at < start + len(lines[record["index"]]),
    stream=h(raw) == record["stream_sha256"], rows=len(lines),
    row=h(lines[record["index"]]) == record["row_sha256"],
    text=h(row["text"].encode()) == record["text_sha256"],
    heading=h(heading.encode()) == record["heading_sha256"] and row["text"].count(heading) == 1,
    scored_row=h(z.read("row.json")) == record["scored_row_sha256"],
    scanner_source=h(Path(ev.__file__).read_bytes()) == record["source_sha256"],
    template=h(template.encode()) == record["template_sha256"],
    resolved_source=h(source.encode()) == record["resolved_source_sha256"],
)
out["passed"] = all(v is True for k, v in out.items() if k not in ("name", "scanner_matches", "rows"))
print(json.dumps(out, indent=1))
i = row["text"].lower().index("password:")
print("context:", row["text"][max(0, i - 120):i + 160].replace("\n", " / "))
