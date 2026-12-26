"""Run the real C1 queue functions around the MATH handoff adapter with stand-in GPU jobs.

Usage: probe_handoff.py CHECKOUT
Real: a11_addendum9_queue (run_queue, fit, evaluate, train, base_grid), a11_note1_conditions.run_queue,
a11_addendum10_e.scheduler and the adapter. Stand-ins: training, generation, scoring, packaging, storage.
The scan refusal is raised inside a stand-in for members() that holds a real published answer stream.
"""
import collections, json, os, sys, tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

top = Path(sys.argv[1]); os.chdir(top); sys.path.insert(0, str(top))
from operations.p012 import a11_addendum9_math_handoff as policy
h, q = policy.h, policy.q
ev, tr, s = q.ev, q.tr, h.s
BASE = top / "reports/p012_20261111/amendment11_addendum9_results_v1/evidence"
R_HELD, L_HELD = ("a11_c1_det_llama_instruct_math_20261203_%s_lr1em06_s17_v1" % a for a in "rl")
stream = {n: ZipFile(BASE / (n + ".zip")).read(policy.FIELD) for n in (R_HELD, L_HELD)}
COMMIT = s.B2
os.environ["P012_CODE_COMMIT"] = COMMIT


class Host:
    """hits: endpoint names whose first packaging is refused. release: when the reviewed package arrives."""
    def __init__(self, hits, release="next_job", form=R_HELD):
        self.hits, self.release, self.form = set(hits), release, form
        self.trained, self.generated, self.measured, self.log, self.refused = [], [], [], [], []

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = root = Path(self.tmp.name)
        for d in ("training", "evaluations", "completed", "archive", "receipts", "decisions", "logs"): (root / d).mkdir()
        for m in q.tr.FAMILIES: (root / f"ASSIGNED_ELSEWHERE_gsm8k_{m}").touch()
        (root / "CONTROL_PASS.json").write_text(json.dumps(dict(**{"pass": True}, code_commit=COMMIT)))
        (root / "note1").mkdir(); (root / "note1/REQUIRED").touch()
        self.stack = ExitStack().__enter__()
        P = lambda o, n, v: self.stack.enter_context(patch.object(o, n, v))
        P(q, "ROOT", root); P(policy, "root", root); P(q, "execution_commit", lambda: COMMIT)
        P(q.gate, "check", lambda *a: None); P(q.gate, "admit", lambda gib: None); P(q.note, "check", lambda: None)
        P(s, "check", lambda r: None); P(s.conditions.smoke, "verify_host", self.first_loss)
        P(q, "hold_for_space", lambda gib: None); P(q, "announce", lambda e, **k: self.log.append((e, k)))
        P(tr, "describe", lambda *item: dict(item=list(item))); P(q, "generate", self.generate)
        P(q.subprocess, "run", self.child); P(q.note, "measure", self.measure)
        P(ev, "members", self.members_factory()); P(ev, "package", self.package)
        self.stack.enter_context(h.e.scheduler())
        return self

    def __exit__(self, *a):
        self.stack.__exit__(*a); self.tmp.cleanup()

    def first_loss(self, root, run, minimum):
        assert (self.root / "training" / run / "STATUS.json").is_file(); self.log.append(("first_loss", run))

    def child(self, cmd, **k):
        """Training or scoring, told apart by the module name."""
        if q.EVAL in cmd:
            out = Path(cmd[-1]); req = json.loads((out / "REQUEST.json").read_text())
            (out / ("row.json" if "arm" in req else "baseline.json")).write_text(json.dumps(dict(req, val_correct=self.score(req))))
            return
        v = {cmd[i][2:]: cmd[i + 1] for i in range(len(cmd) - 1) if cmd[i].startswith("--")}
        item = v["model"], v["task"], int(v["draw"]), v["cell"], float(v["lr"])
        run = tr.run_id(*item, attempt=int(v["attempt"])); self.trained.append(run)
        work = self.root / "training" / run; work.mkdir()
        for n, d in (("STATUS", dict(success=True)), ("TIMING", dict(wall_seconds=1.)),
                     ("MANIFEST", dict(code_commit=COMMIT, c1=tr.describe(*item)))): (work / (n + ".json")).write_text(json.dumps(d))
        self.job_done()

    def score(self, req):  # interior optimum, so no boundary extension is triggered
        return 200 if req["epoch"] == 0 else 300 + (req["lr"] == 1e-6)

    def generate(self, out):
        self.generated.append(out.name); (out / "TIMING.json").write_text(json.dumps(dict(success=True, wall_seconds=1.)))
        self.job_done()

    def measure(self, name, announce, *a):
        assert (self.root / "completed" / (name + ".json")).is_file()
        if name not in self.measured: self.measured.append(name)

    def job_done(self):
        """The reviewer's package for an earlier refused endpoint arrives while the next GPU job runs."""
        if self.release == "next_job":
            for n in list(self.refused): self.write(n); self.refused.remove(n)

    def members_factory(self):
        host = self
        def members(root, name, run):
            req = json.loads((root / "evaluations" / name / "REQUEST.json").read_text())
            row = root / "evaluations" / name / ("row.json" if run else "baseline.json")
            files = {"row.json": row.read_bytes(), policy.FIELD: stream[host.form]}
            if name in host.hits:
                host.hits.discard(name); host.refused.append(name)
                for data in files.values(): ev.require(not ev.SENSITIVE.search(data), policy.REASON)
            return files, None
        return members

    def write(self, name):
        import io
        row = self.root / "evaluations" / name / "row.json"; row = row if row.exists() else row.with_name("baseline.json")
        b = io.BytesIO()
        with ZipFile(b, "w") as z: z.writestr("row.json", row.read_bytes())
        sig = dict(name=name, run=name, code_commit=COMMIT, row_file="row.json", row_sha256=ev.sha(row.read_bytes()),
                   members_sha256={"row.json": ev.sha(row.read_bytes())}, zip_sha256=ev.sha(b.getvalue()), zip_bytes=len(b.getvalue()))
        (self.root / "archive" / (name + ".zip")).write_bytes(b.getvalue()); (self.root / "completed" / (name + ".json")).write_bytes(ev.encode(sig))

    def package(self, root, out, run):
        ev.members(root, out.name, run); self.write(out.name)


def go(hits, **k):
    with Host(hits, **k) as host:
        try: policy.run(); end = "finished"
        except Exception as e: end = f"{type(e).__name__}: {e}"
        held = [n for n in host.refused]
        return dict(end=end, trained=host.trained, generated=host.generated, measured=host.measured, pending=held,
                    first=[r for e, r in host.log if e == "first_loss"], completed=sorted(p.stem for p in (host.root / "completed").iterdir()))


# 1. The adapter recognises both real cases and names the right next job.
for name, nxt in ((R_HELD, "_l_lr3em07_"), (L_HELD, "_p_lr1em06_")):
    req = json.loads(ZipFile(BASE / (name + ".zip")).read("REQUEST.json"))
    print("real stream", name[25:], "recognised:", policy.heading({policy.FIELD: stream[name]}), "| next:", policy.follow(req, name)[:2], nxt in policy.follow(req, name)[1])

# 2. No refusal: the reference course.
ref = go([])
print("reference:", ref["end"], "| fits", len(ref["trained"]), "| endpoints", len(ref["completed"]), "| measured", len(ref["measured"]))
names = ref["generated"]

# 3. One refusal at every endpoint in turn, with the reviewed package arriving during the next job.
kinds = collections.Counter(); bad = []
for n in names:
    r = go([n])
    same = r["end"] == "finished" and sorted(r["trained"]) == sorted(ref["trained"]) and sorted(r["generated"]) == sorted(ref["generated"]) \
        and sorted(r["measured"]) == sorted(ref["measured"]) and r["completed"] == ref["completed"] and set(r["first"]) == set(ref["first"])
    kinds["same jobs, each once" if same else r["end"]] += 1
    if not same: bad.append(n)
print("one refusal at each of", len(names), "endpoints:", dict(kinds)); print("  not carried on:", [b[11:] for b in bad])

# 4. The reviewed package never arrives, and two refusals in a row.
r = go([names[3]], release="never"); print("package never arrives:", r["end"][:90], "| extra jobs run", len(r["generated"]) - 4)
r = go(names[8:10]); print("two refusals in a row:", r["end"][:90], "| pending", len(r["pending"]))
