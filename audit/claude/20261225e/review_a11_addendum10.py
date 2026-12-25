"""Independent CPU review of packet C (Addendum 10 as revised by Addendum 11).

Run from an unpacked tree of the target commit:
    python -B review_a11_addendum10.py --out REVIEW_A10.json
Only numpy is needed. The expected grid, thresholds, box extraction, rule E, admission rule and prediction
tests below are written from the protocol text, not taken from the packet.
"""
import argparse
from decimal import Decimal
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import random
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path.cwd()))
import numpy as np

from experiments.p012 import a11_addendum10_run as run, a11_addendum9 as c1
from operations.p012 import (a11_addendum10_analysis as an, a11_addendum10_budget as budget,
                             a11_addendum10_e as rule_e, a11_addendum9_analysis as base)

R = Path("reports/p012_20261111")
REV = R/"amendment11_addendum10_review_v1"
P1 = R/"amendment11_p1_s17_v1"
OUT = {}


def sha(b):
    return sha256(b).hexdigest()


def load(p):
    return json.loads(Path(p).read_bytes())


def check(f):
    try:
        OUT[f.__name__] = dict(passed=True, **(f() or {}))
    except Exception as e:
        OUT[f.__name__] = dict(passed=False, error=type(e).__name__+": "+str(e)[:500])
    print(f.__name__, OUT[f.__name__]["passed"], flush=True)


def old_zip(m, t, n, e):
    if n == 512:
        return R/f"tier1_{m}_{t}_s17_v1"/("L_evidence.zip" if e == 2 else "R_evidence.zip")
    return P1/f"a11_p1_{m}_{t}_p{n}_k1_e2_s17_v1_greedy_v1.zip"


STUDENTS = [("llama_instruct", "math"), ("qwen_instruct", "math"), ("llama_base", "gsm8k")]
OLD = [(m, t, n, e) for m, t in STUDENTS for n, e in [(16, 2), (32, 2), (64, 2), (128, 2), (256, 2), (512, 2), (512, 16)]]


def last_box(text):
    """The frozen OMI-2 rule: only the final \\boxed{ counts, and it must close and be nonempty. Escaped braces are text."""
    at = len(text)
    while True:
        at = text.rfind("\\boxed", 0, at)
        if at < 0:
            return None
        rest = text[at+6:].lstrip()
        if rest.startswith("{"):
            break
    depth, escaped = 0, False
    for j, c in enumerate(rest):
        if not escaped:
            depth += (c == "{")-(c == "}")
        escaped = c == "\\" and not escaped
        if depth == 0:
            return rest[1:j].strip() or None
    return None


@check
def bindings():
    b = load(REV/"BINDINGS.json")
    n = 0
    for part in ("source_sha256", "input_sha256"):
        for name, dg in b[part].items():
            assert sha(Path(name).read_bytes()) == dg, name
            n += 1
    assert b["addendum10"].startswith("2148643bb") and b["amendment"].startswith("27effac9a")
    return dict(files=n)


@check
def requests_match_protocol():
    reqs = load(REV/"REQUESTS.json")
    want = [("S1", m, t, None, n, 16, 1e-5) for m, t in STUDENTS for n in (16, 32, 64, 128)]
    want += [("S2", "llama_instruct", "math", d, n, e, lr) for d in (20261203, 20261204, 20261205)
             for n, e in ((32, 2), (32, 16), (256, 2)) for lr in (1e-6, 3e-6, 1e-5)]
    got = [(r["block"], r["model"], r["task"], r["draw"], r["n"], r["epochs"], r["lr"]) for r in reqs]
    assert sorted(map(str, got)) == sorted(map(str, want)) and len(got) == 39
    steps = {}
    for r in reqs:
        assert r["steps"]*8 == r["n"]*r["epochs"] and r["seed"] == r["config"]["seed"] == r["config"]["data_seed"] == 17
        z = ZipFile(old_zip(r["model"], r["task"], 32, 2))
        ref = dict(json.loads(z.read("training/MANIFEST.json"))["config"])
        ours = dict(r["config"])
        diff = {k for k in set(ref) | set(ours) if ref.get(k) != ours.get(k)}
        assert diff <= {"num_train_epochs", "learning_rate"}, diff
        assert ours["num_train_epochs"] == r["epochs"] and ours["learning_rate"] == r["lr"]
        assert ours["lr_scheduler_type"] == "cosine" and ours["per_device_train_batch_size"] == 8
        steps.setdefault(r["block"], set()).add(r["steps"])
    assert steps == {"S1": {32, 64, 128, 256}, "S2": {8, 64}}
    return dict(requests=len(reqs), only_epochs_and_rate_differ_from_archived_recipe=True)


@check
def training_files():
    """S1 files are the bytes used by the archived two-epoch runs and prefixes of the main 512."""
    reqs = load(REV/"REQUESTS.json")
    checked = 0
    for r in reqs[:12]:
        small = ZipFile(old_zip(r["model"], r["task"], r["n"], 2)).read("training/inputs/examples.jsonl")
        full = ZipFile(old_zip(r["model"], r["task"], 512, 2)).read("training/inputs/examples.jsonl")
        assert r["data_sha256"] == sha(small) and small.count(b"\n") == r["n"]
        rows = lambda b: [(j["problem"], j["solution"]) for j in map(json.loads, b.splitlines())]
        assert rows(small) == rows(full)[:r["n"]]
        checked += 1
    drawn = load(REV/"DATA_CHECKS.json")["training"]["llama_instruct"]
    source = load(c1.DATA)["tasks"]["math"]["draws"]
    for r in reqs[12:]:
        d = drawn[r["data_file"]]
        assert d["sha256"] == r["data_sha256"] and d["rows"] == r["n"] == d["byte_identical_rows"]
        assert d["source_512_sha256"] == source[str(r["draw"])]["files"]["p512_k1.jsonl"]["sha256"]
        assert d["max_full_tokens"] <= 4096 and d["over_cutoff_rows"] == 0
    names = {r["data_file"]: r["data_sha256"] for r in reqs}
    assert len(names) == 14
    return dict(s1_files_from_archives=checked, distinct_files=len(names), s2_source_hashes_match_c1=True)


@check
def first_loss_reference():
    rows = []
    for r in load(REV/"REQUESTS.json")[:12]:
        raw = ZipFile(old_zip(r["model"], r["task"], r["n"], 2)).read("training/checkpoint/trainer_state.json")
        first = [x for x in json.loads(raw)["log_history"] if "loss" in x][0]
        assert first["step"] == 1 and first["loss"] == r["first_loss"] and sha(raw) == r["first_loss_sha256"]
    # Does the number of epochs change the first batch? The archived 512-row pairs answer this.
    for m, t in STUDENTS:
        pair = [json.loads(ZipFile(old_zip(m, t, 512, e)).read("training/checkpoint/trainer_state.json"))["log_history"][0]["loss"]
                for e in (2, 16)]
        assert abs(pair[0]-pair[1]) <= 2e-4+1e-9, (m, pair)
        rows.append(dict(model=m, epochs2=pair[0], epochs16=pair[1]))
    return dict(references=12, first_loss_same_for_2_and_16_epochs=rows)


@check
def references_rescored():
    """Re-extract the last box from the archived answers and compare each digit in REFERENCES.json."""
    doc = load(REV/"REFERENCES.json")
    table = {(r["model"], r["task"], r["n"], r["epochs"]): r for r in doc["rows"]}
    assert set(table) == set(OLD)
    total, acc = 0, {}
    for key in OLD:
        z = ZipFile(old_zip(*key))
        code = []
        for i, (a, b) in enumerate(zip(z.read("evaluation/generation/raw.jsonl").splitlines(),
                                       z.read("scores/labels.jsonl").splitlines(), strict=True)):
            a, b = json.loads(a), json.loads(b)
            assert a["id"] == b["id"] == doc["ids"][key[1]][i]
            code.append("0" if last_box(a["text"]) is None else "2" if b["correct"] else "1")
        code = "".join(code)
        bad = sum(x != y for x, y in zip(code, table[key]["labels"], strict=True))
        assert bad == 0, (key, bad)
        total += len(code)
        acc["_".join(map(str, key))] = [code.count("2"), len(code)-code.count("0"), len(code)]
    return dict(answers=total, correct_boxed_total=acc)


@check
def s2_gate():
    refs = an.load_references()
    ids = sorted(refs["llama_instruct", 32, 2]["greedy"])
    old = sum(refs["llama_instruct", 32, 2]["greedy"].values())
    def row(n, hits):
        g = {q: int(i < hits) for i, q in enumerate(ids)}
        return dict(block="S1", model="llama_instruct", task="math", draw=None, n=n, epochs=16, lr=1e-5,
                    solution="main", seed=17, greedy=g, boxed={q: 1 for q in ids}, val_correct=None)
    assert old == 533
    assert an.s2_gate([row(32, 683)], refs)["run"] and not an.s2_gate([row(32, 682)], refs)["run"]
    for n16 in (0, 690, 5000):
        assert an.s2_gate([row(16, n16), row(32, 683)], refs)["run"]
        assert not an.s2_gate([row(16, n16), row(32, 682)], refs)["run"]
    assert not an.s2_gate([row(16, 5000), row(64, 5000)], refs)["run"]
    return dict(two_epochs=old, needed=683)


@check
def admission():
    """Used plus remaining estimates above 62 drops S2, then S1. Second implementation in integer seconds."""
    est = {"S1": 5400, "S2": 8640}
    n = 0
    for nxt, used, cancelled, excluded in product(("S1", "S2"), range(0, 80*3600, 97),
                                                  ((), ("S2",)), ((), ("S2",))):
        left = [b for b in (("S1", "S2") if nxt == "S1" else ("S2",)) if b not in cancelled and b not in excluded]
        for b in ("S2", "S1"):
            if used+sum(est[x] for x in left) > 62*3600 and b in left:
                left.remove(b)
        got = budget.admission(nxt, used, cancelled=cancelled, excluded=excluded)
        assert got["remaining"] == left and got["admit"] == (nxt in left) and got["in_flight_stop"] is False
        n += 1
    assert (budget.PLAN, budget.LIMIT) == (55, 62) and budget.BASE == {"C1": 45.8, "note1": 5.3}
    return dict(cases=n)


@check
def rule_e_second_implementation():
    rng = random.Random(20261225)
    grid = (1e-6, 3e-6)
    rates = base.GRIDS["math"]
    seen = {"applies": 0, "suppressed": 0, "upper_kept": 0}
    for _ in range(4000):
        span = rng.choice((3, 12, 60))
        rows, best = [], {}
        for arm in ("L", "P", "K8", "R"):
            vals = [rng.randint(100, 100+span) for _ in rates]
            best[arm] = min(range(len(rates)), key=lambda i: (-vals[i], rates[i]))
            rows += [dict(task="math", model="llama_instruct", draw=20261203, arm=arm, lr=r, val_correct=v,
                          epoch=16 if arm == "R" else 2) for r, v in zip(rates, vals)]
        rows += [dict(rows[-1], epoch=8, val_correct=500), dict(rows[0], draw=20261204, val_correct=500)]
        top = max(r["val_correct"] for r in rows[:-2])
        untuned = rng.choice((top-1, top, top+1, rng.randint(90, 170)))
        applies = untuned >= top
        info = rule_e.rule(rule_e.initial("math", "llama_instruct", rows), untuned)
        assert info["applies"] == applies
        for arm in best:
            got = rule_e.amend(rule_e.q.boundary("math", "llama_instruct", arm, rows), info)
            edge = {0: 1e-7, len(rates)-1: 1e-5}.get(best[arm])
            want = None if applies and edge == 1e-7 else edge
            assert got["extra_lr"] == want, (rates, best[arm], got)
            seen["suppressed"] += applies and edge == 1e-7
            seen["upper_kept"] += applies and edge == 1e-5
        seen["applies"] += applies
    active = load(REV/"E_ACTIVE.json")
    assert active["math_completed"] == 0
    return dict(groups=4000, rates=list(rates), activation_utc=active["time"], **seen)


@check
def rule_e_whole_c1_schedule():
    """Run the real C1 queue loop under E with invented validation counts, then count what it would train."""
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    q = rule_e.q
    out = {}
    for case in range(24):
        rng = random.Random(case)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"decisions").mkdir()
            (root/"CONTROL_PASS.json").write_text(json.dumps(dict([("pass", True), ("code_commit", "1"*40)])))
            fits, untuned, order = [], {}, []
            vals = {}
            for t, m in q.ORDER:
                untuned[t, m] = rng.randint(100, 130)
                for arm in q.ARMS:
                    for r in base.GRIDS[t]:
                        vals[t, m, arm, r] = rng.randint(100, 126)
            def fit(item, trigger=None):
                m, t, d, arm, lr = item
                fits.append((t, m, d, arm, lr))
                order.append(("fit", t, m, d))
                v = vals.get((t, m, arm, lr), 90) if d == 20261203 else rng.randint(100, 200)
                return dict(task=t, model=m, draw=d, arm=arm, lr=lr, epoch=16 if arm == "R" else 2, val_correct=v), 1.
            def evaluate(req, run_name=None, retry_used=False):
                order.append(("untuned", req["task"], req["model"], None))
                return dict(req, val_correct=untuned[req["task"], req["model"]]), 1., False
            with patch.object(q, "ROOT", root), patch.object(q, "fit", fit), patch.object(q, "evaluate", evaluate), \
                    patch.object(q.gate, "check", lambda: None), patch.object(q.note, "check", lambda: None), \
                    patch.object(q, "execution_commit", lambda: "1"*40), patch.object(q, "announce", lambda *a, **k: None), \
                    rule_e.scheduler():
                q.run_queue()
            want = set()
            for t, m in q.ORDER:
                rates = sorted(base.GRIDS[t])
                ends = {"math": (1e-7, 1e-5), "gsm8k": None}[t]
                skip = t == "math" and untuned[t, m] >= max(vals[t, m, a, r] for a in q.ARMS for r in rates)
                for arm in q.ARMS:
                    best = min(rates, key=lambda r: (-vals[t, m, arm, r], r))
                    extra = c1.extension(t, {r: vals[t, m, arm, r] for r in rates}) if ends is None else \
                        ends[0] if best == rates[0] and not skip else ends[1] if best == rates[-1] else None
                    want |= {(t, m, d, arm, r) for d in (20261203, 20261204, 20261205) for r in rates+([extra] if extra else [])}
                    out["skipped" if skip and best == rates[0] else "other"] = out.get("skipped" if skip and best == rates[0] else "other", 0)+1
            assert set(fits) == want and len(fits) == len(want), (len(fits), len(want))
            assert sum(o[0] == "untuned" for o in order) == 4
            for t, m in q.ORDER:
                at = order.index(("untuned", t, m, None))
                assert sum(o == ("fit", t, m, 20261203) for o in order[:at]) == 12
    return dict(schedules=24, base_fits=144, arm_decisions=out)


def fake_labels(rng, ids, acc, box):
    u, v = rng.random(len(ids)), rng.random(len(ids))
    b = u < box
    g = b & (v < acc)
    return dict(greedy=dict(zip(ids, map(int, g))), boxed=dict(zip(ids, map(int, b))))


@check
def predictions_second_implementation():
    """Synthetic results across the thresholds, judged by the protocol text and by the packet."""
    base.REPLICATES = 512
    refs = an.load_references()
    rng = np.random.default_rng(20261225)
    reqs = load(REV/"REQUESTS.json")
    tally = {}
    def pc(x):
        g, b = sum(x["greedy"].values()), sum(x["boxed"].values())
        n = len(x["greedy"])
        return 100*g/n, 100*b/n, 100*g/b
    for trial in range(60):
        rows, new = [], {}
        for r in reqs[:12]:
            ids = list(refs[r["model"], r["n"], 2]["greedy"])
            a0, b0, c0 = pc(refs[r["model"], r["n"], 2])
            box = min(.99, b0/100+rng.choice((-.02, .1, .19, .21, .35)))
            x = fake_labels(rng, ids, min(.95, max(.01, c0/100+rng.choice((-.1, 0, .01, .03, .1)))), box)
            rows.append(dict({k: r[k] for k in run.FIELDS}, val_correct=None, **x))
            new[r["model"], r["n"]] = pc(x)
        gain = {k: v[0]-pc(refs[k[0], k[1], 2])[0] for k, v in new.items()}
        g512 = {m: pc(refs[m, 512, 16])[0]-pc(refs[m, 512, 2])[0] for m, _ in STUDENTS}
        two = lambda m, n: pc(refs[m, n, 2])
        li = "llama_instruct"
        eps = 1e-9
        want = {
            "S1-a": gain[li, 16] >= 3-eps and gain[li, 32] >= 3-eps,
            "S1-b": gain[li, 128] < 0,
            "S1-c": sum((gain[m, 16]+gain[m, 32])/2-(gain[m, 128]+g512[m])/2 >= 5-eps for m, _ in STUDENTS) >= 2,
            "S1-d": new[li, 32][1]-two(li, 32)[1] >= 20-eps and new[li, 32][2]-two(li, 32)[2] <= 2+eps,
            "S1-e": sum(two(m, 8*n)[0] >= new[m, n][0]-eps for m, _ in STUDENTS for n in (16, 32, 64)) >= 7}
        gate = gain[li, 32] >= 3-eps
        if gate:
            cells = {}
            effect = rng.choice((-.03, 0, .004, .05))
            for r in reqs[12:]:
                k = r["draw"], r["n"], r["epochs"]
                cells.setdefault(k, []).append(dict({q: r[q] for q in run.FIELDS}, val_correct=int(rng.integers(100, 104)),
                                                    greedy=None, boxed=None))
            pooled = {}
            for (d, n, e), group in cells.items():
                pick = sorted(group, key=lambda r: (-r["val_correct"], r["lr"]))[0]
                p = .2+(effect if e == 16 else 0)+(rng.choice((-.01, .01)) if n == 256 else 0)
                pick.update(fake_labels(rng, list(refs[li, 32, 2]["greedy"]), p, .8))
                pooled.setdefault((n, e), []).append(pc(pick)[0])
                rows += group
            want["S2-b"] = np.mean(pooled[256, 2]) > np.mean(pooled[32, 16])
        got = an.analyze(rows, refs)
        assert got["gates"]["S2"]["run"] == gate
        for k, v in want.items():
            assert got["predictions"][k]["holds"] == bool(v), (trial, k, v)
            tally.setdefault(k, [0, 0])[int(v)] += 1
        if gate:
            pooled_diff = got["blocks"]["S2"]["repeat_minus_two"]["pooled"]
            assert got["predictions"]["S2-a"]["holds"] == (pooled_diff["classification"] == "clear")
            assert abs(pooled_diff["delta_pp"]-(np.mean(pooled[32, 16])-np.mean(pooled[32, 2]))) < 1e-9
            tally.setdefault("S2-a", [0, 0])[int(got["predictions"]["S2-a"]["holds"])] += 1
    assert all(min(v) > 0 for v in tally.values()), tally
    return dict(trials=60, false_true=tally)


@check
def prediction_register():
    p = load(REV/"PREDICTIONS.json")["predictions"]
    assert {k: v["confidence_pct"] for k, v in p.items()} == {
        "S1-a": 80, "S1-b": 70, "S1-c": 70, "S1-d": 65, "S1-e": 70, "S2-a": 70, "S2-b": 75}
    assert (base.SEED, load(REV/"ANALYSIS_CHECKS.json")["replicates"]) == (20261217, 10000)


@check
def selection_order():
    reqs = load(REV/"REQUESTS.json")[12:15]
    n = 0
    for vals in product(range(98, 103), repeat=3):
        counts = {r["run_id"]: v for r, v in zip(reqs, vals)}
        want = min(zip(reqs, vals), key=lambda x: (-x[1], x[0]["lr"]))[0]["run_id"]
        assert run.decision(reqs, counts) == dict(winner=want, counts=counts, complete=True)
        live = []
        for k in range(1, 4):
            keep = run.decision(reqs[:k], {r["run_id"]: counts[r["run_id"]] for r in reqs[:k]})["winner"]
            live.append(keep)
        assert live[-1] == want
        n += 1
    return dict(orderings=n)


@check
def evaluation_settings_match_archives():
    """Same greedy settings, templates and test bytes as the archived two-epoch runs, for all three students."""
    out = {}
    for m, t in STUDENTS:
        r = next(x for x in load(REV/"REQUESTS.json") if (x["model"], x["task"]) == (m, t))
        cfg, _, count, digest = run.endpoint(r, "test")
        old = json.loads(ZipFile(old_zip(m, t, 32, 2)).read("evaluation/generation/MANIFEST.json"))
        new = run.asdict(cfg)
        diff = {k for k in new if new[k] != old["config"].get(k)}
        assert diff <= {"model", "chat_template_file", "training_run_id", "checkpoint_manifest_sha256"}, diff
        assert new["revision"] == old["checkpoint_verification"]["initialization_revision"]
        assert new["model"] == old["checkpoint_verification"]["initialization_repo"]
        assert old["chat_template_sha256"] == sha(Path(cfg.chat_template_file).read_bytes())
        assert (old["input_rows"], old["input_sha256"]) == (count, digest)
        out[m] = sorted(diff)
    return dict(differences_from_archived_settings=out)


@check
def ledger_layout():
    """Failed attempts are charged, step snapshots are not, and a job without timing blocks admission."""
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        want = Decimal(0)
        def job(path, phase, sec, ok=True):
            nonlocal want
            p = root/path
            p.mkdir(parents=True)
            (p/"TIMING.json").write_text(json.dumps(dict(phase=phase, device_index=0, wall_seconds=sec, success=ok)))
            want += Decimal(str(sec))
        job("training/a11_c1_det_x", "training", 100.25)
        (root/"training/a11_c1_det_x_step128").mkdir()
        (root/"training/a11_c1_det_x_step128/STATUS.json").write_text("{}")
        job("evaluations/x", "generation", 50.5)
        job("note1/jobs/x/teacher_forcing", "teacher_forcing", 15)
        (root/"note1/jobs/x/m1").mkdir()
        job("training/note1_replay/x", "training", 140)
        rid = load(REV/"REQUESTS.json")[13]["run_id"]
        job("training/a10/"+rid, "training", 7)
        job("training/a10/"+rid+"_retry", "training", 8.125, False)
        job(f"a10/jobs/{rid}/validation1", "generation", 9)
        (root/f"a10/jobs/{rid}/SELECTION.json").write_text("{}")
        got = budget.ledger(root)
        assert Decimal(got["used_seconds"]) == want and got["by_block"]["S2"]["failed"] == 1
        bad = root/"evaluations/y"
        bad.mkdir()
        (bad/"generation.log").write_text("")
        try:
            budget.ledger(root)
        except ValueError:
            pass
        else:
            raise AssertionError("missing timing accepted")
    return dict(charged_seconds=float(want))


@check
def no_private_material():
    import re
    bad = re.compile(rb"(?<![\w])/(?:Users|home)/\w|seetacloud|[\w.]+@[\w-]+\.(?:com|edu)|(?:hf_|ghp_|sk-)[A-Za-z0-9]{20,}|\"(?:problem|text|gold)\"\s*:|\"solution\"\s*:\s*\"(?!main\")")
    n = 0
    for p in REV.iterdir():
        assert not bad.search(p.read_bytes()), p.name
        n += 1
    return dict(files=n)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    ok = sum(v["passed"] for v in OUT.values())
    a.out.write_text(json.dumps(dict(target_commit="2f087bf449b8df74b1822b4b87e29d2460efd248", passed=ok, total=len(OUT),
                                     checks=OUT), indent=2, ensure_ascii=False)+"\n")
    print(ok, "of", len(OUT))
