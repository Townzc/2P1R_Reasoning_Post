"""Independent checks of the one-question rule for the C1 credential scan.

Usage: probe_question_rule.py CHECKOUT
1. Decisions on every published MATH archive, and on altered copies of the two real cases.
2. The real C1 queue with the rule, the handoff adapter and rule E, stand-in GPU jobs, and a flagged
   answer at every endpoint. No endpoint may be held, and every job must run exactly once.
"""
import hashlib, io, json, os, sys, tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

top = Path(sys.argv[1]); os.chdir(top); sys.path.insert(0, str(top))
from operations.p012 import a11_addendum9_heading_controller as c
hp, handoff, h, q, s = c.policy, c.handoff, c.h, c.q, c.s
ev, tr = q.ev, q.tr
os.environ["P012_CODE_COMMIT"] = COMMIT = s.B2
sha = lambda b: hashlib.sha256(b).hexdigest()
base = top / "reports/p012_20261111/amendment11_addendum9_results_v1"
active = json.loads((base / "verification/MATH_HEADING_POLICY_ACTIVE.json").read_text())
print("running sources match the repository:", all(sha((top / "operations/p012" / k).read_bytes()) == v for k, v in active["source_sha256"].items()),
      "| scanner unchanged:", ev.SENSITIVE is hp.ORIGINAL)

# 1a. Published archives.
released = {}
for f in sorted((base / "evidence").glob("*_math_*.zip")):
    z = ZipFile(f); files = {n: z.read(n) for n in z.namelist()}
    r = hp.inspect(f.stem, files)
    assert (r is None) == (not ev.SENSITIVE.search(files[hp.MEMBER])), f.stem
    if r: released[f.stem] = {k: v if len(v) < 5_000_000 or k == hp.MEMBER else v[:200_000] for k, v in files.items()}, r
print("published archives:", len(list((base / "evidence").glob("*_math_*.zip"))), "| let through:", [k[36:] for k in released])

# 1b. Altered copies of each real case. Every one must be refused.
def change(files, edit=None, row=130, member=hp.MEMBER, raw=None):
    lines = files[hp.MEMBER].splitlines(keepends=True); d = json.loads(lines[row])
    if edit: edit(d); lines[row] = ev.encode(d)
    out = dict(files); out[member] = raw(b"".join(lines)) if raw else b"".join(lines); return out
add = lambda t: lambda d: d.__setitem__("text", d["text"] + t)
CASES = {
    "token after the word": dict(edit=add("\npassword: hunter2hunter2")), "github token": dict(edit=add(" ghp_" + "a1" * 12)),
    "host path": dict(edit=add(" /root/x")), "equals sign": dict(edit=add("\npassword = x")), "api_key": dict(edit=add("\napi_key: x")),
    "another row": dict(edit=add("\npassword: ten choices"), row=131), "first row": dict(edit=add("\npassword: ten choices"), row=0),
    "other question at the place": dict(edit=lambda d: d.__setitem__("id", "math/" + "0" * 64)),
    "another field": dict(edit=lambda d: d.__setitem__("note", "password: ten")), "field name": dict(edit=lambda d: d.__setitem__("password", 1)),
    "second draw": dict(edit=lambda d: d.__setitem__("draw", 1)), "one row fewer": dict(raw=lambda b: b[:b.rstrip().rindex(b"\n") + 1]),
    "one row more": dict(raw=lambda b: b + b.splitlines(keepends=True)[0]), "no final newline": dict(raw=lambda b: b[:-1]),
    "respaced row": dict(raw=lambda b: b.replace(b'"draw":0,"', b'"draw": 0,"')),
}
passed = []
for name, (files, _) in released.items():
    for label, kw in CASES.items():
        try: hp.inspect(name, change(files, **kw)); passed.append((name, label))
        except (ValueError, KeyError, TypeError): pass
    for m in ("greedy/generation/raw.jsonl", "row.json", "training/MANIFEST.json"):
        try: hp.inspect(name, dict(files, **{m: files[m] + b"password: x"})); passed.append((name, m))
        except ValueError: pass
    for wrong in (name.replace("_math_", "_gsm8k_"), name + "_x", "a11_a10_s1_x"):
        try: hp.inspect(wrong, files); passed.append((name, wrong))
        except ValueError: pass
print("altered copies:", len(released) * (len(CASES) + 6), "| wrongly let through:", passed)

# 2. The queue.
flagged = next(files[hp.MEMBER] for files, _ in released.values())
class Host:
    def __init__(self, hits): self.hits, self.trained, self.generated, self.measured, self.log = hits, [], [], [], []
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = root = Path(self.tmp.name)
        for d in ("training", "evaluations", "completed", "archive", "receipts", "decisions", "logs", "note1"): (root / d).mkdir()
        for m in tr.FAMILIES: (root / f"ASSIGNED_ELSEWHERE_gsm8k_{m}").touch()
        (root / "CONTROL_PASS.json").write_text(json.dumps({"pass": True, "code_commit": COMMIT})); (root / "note1/REQUIRED").touch()
        self.st = ExitStack().__enter__(); P = lambda o, n, v: self.st.enter_context(patch.object(o, n, v))
        for o in (q,): P(o, "ROOT", root)
        P(handoff, "root", root); P(q, "execution_commit", lambda: COMMIT); P(q.gate, "check", lambda *a: None); P(q.gate, "admit", lambda g: None)
        P(q.note, "check", lambda: None); P(s, "check", lambda r: None); P(s.conditions.smoke, "verify_host", lambda *a, **k: None)
        P(q, "hold_for_space", lambda g: None); P(q, "announce", lambda e, **k: self.log.append(e)); P(tr, "describe", lambda *i: dict(item=list(i)))
        P(q, "generate", self.generate); P(q.subprocess, "run", self.child); P(q.note, "measure", lambda n, *a: n in self.measured or self.measured.append(n))
        P(ev, "members", self.members()); P(ev, "package", self.package)
        return self
    def __exit__(self, *a): self.st.__exit__(*a); self.tmp.cleanup()
    def child(self, cmd, **k):
        if q.EVAL in cmd:
            out = Path(cmd[-1]); r = json.loads((out / "REQUEST.json").read_text())
            (out / ("row.json" if "arm" in r else "baseline.json")).write_text(json.dumps(dict(r, val_correct=200 if r["epoch"] == 0 else 300 + (r["lr"] == 1e-6)))); return
        v = {cmd[i][2:]: cmd[i + 1] for i in range(len(cmd) - 1) if cmd[i].startswith("--")}
        item = v["model"], v["task"], int(v["draw"]), v["cell"], float(v["lr"]); run = tr.run_id(*item, attempt=int(v["attempt"]))
        self.trained.append(run); w = self.root / "training" / run; w.mkdir()
        for n, d in (("STATUS", dict(success=True)), ("TIMING", dict(wall_seconds=1.)), ("MANIFEST", dict(code_commit=COMMIT, c1=tr.describe(*item)))): (w / (n + ".json")).write_text(json.dumps(d))
    def generate(self, out): self.generated.append(out.name); (out / "TIMING.json").write_text(json.dumps(dict(success=True, wall_seconds=1.)))
    def members(self):
        host = self
        def members(root, name, run):
            row = root / "evaluations" / name / ("row.json" if run else "baseline.json")
            req = json.loads((row.parent / "REQUEST.json").read_text())
            files = {"row.json": row.read_bytes(), hp.MEMBER: flagged if host.hits else b"{}\n"}
            for data in files.values(): ev.require(not ev.SENSITIVE.search(data), "Potential private material in numeric evidence")
            return files, dict(name=name)
        return members
    def package(self, root, out, run):
        files, sig = ev.members(root, out.name, run); b = io.BytesIO()
        with ZipFile(b, "w") as z: [z.writestr(k, v) for k, v in files.items()]
        (root / "archive" / (out.name + ".zip")).write_bytes(b.getvalue())
        (root / "completed" / (out.name + ".json")).write_bytes(ev.encode(dict(sig, row_sha256=sha(files["row.json"]))))

def go(hits):
    with Host(hits) as x:
        with hp.packager(), h.e.scheduler():
            try: handoff.run(); end = "finished"
            except Exception as e: end = f"{type(e).__name__}: {e}"
        folder = x.root / "heading_records"
        return end, x.trained, x.generated, x.measured, x.log.count("evidence_review_pending"), len(list(folder.iterdir())) if folder.exists() else 0

a, b = go(False), go(True)
print("clean course:", a[0], "| fits", len(a[1]), "| endpoints", len(a[2]), "| records", a[5])
print("every endpoint flagged:", b[0], "| same jobs in the same order:", a[1:4] == b[1:4], "| held", b[4], "| records", b[5])
print("restored:", ev.SENSITIVE is hp.ORIGINAL)
