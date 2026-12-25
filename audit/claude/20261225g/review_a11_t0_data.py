"""Independent CPU review of the two 4,096-row T0 files (Addendum 9 section 3.1).

    python -B review_a11_t0_data.py --out REVIEW_T0.json      (from an unpacked tree of the target commit)
Needs math-verify. The token totals are not recomputed here, because the Qwen tokenizer is not available offline.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import re
import statistics as st
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path.cwd()))
from math_verify import parse, verify, LatexExtractionConfig, ExprExtractionConfig

R = Path("reports/p012_20261111")
T0 = R/"amendment11_addendum9_t0_v1"
OUT = {}
sha = lambda b: sha256(b).hexdigest()
rows = lambda b: [json.loads(x) for x in b.splitlines()]
LONG_RAW, SHORT_RAW = (T0/"long.jsonl").read_bytes(), (T0/"concise.jsonl").read_bytes()
LONG, SHORT = rows(LONG_RAW), rows(SHORT_RAW)
REP = json.loads((T0/"REPORT.json").read_bytes())
LEAD = "Solve the following math problem. Make sure to put the answer (and only answer) inside \\boxed{}.\n\n"


def check(f):
    try:
        OUT[f.__name__] = dict(passed=True, **(f() or {}))
    except Exception as e:
        OUT[f.__name__] = dict(passed=False, error=type(e).__name__+": "+str(e)[:600])
    print(f.__name__, OUT[f.__name__]["passed"], flush=True)


def last_box(text):
    at = len(text)
    while True:
        at = text.rfind("\\boxed", 0, at)
        if at < 0:
            return None, None
        rest = text[at+6:].lstrip()
        if rest.startswith("{"):
            break
    depth, escaped = 0, False
    for j, c in enumerate(rest):
        if not escaped:
            depth += (c == "{")-(c == "}")
        escaped = c == "\\" and not escaped
        if depth == 0:
            return rest[1:j].strip() or None, rest[j+1:]
    return None, None


def test_problems():
    z = ZipFile(R/"tier1_llama_instruct_math_s17_v1/L_evidence.zip")
    return [r["problem"] for r in rows(z.read("evaluation/inputs.jsonl"))]


@check
def files():
    assert (sha(LONG_RAW), sha(SHORT_RAW)) == (REP["files_sha256"]["long"], REP["files_sha256"]["concise"])
    assert len(LONG) == len(SHORT) == 4096 and len({r["parent_id"] for r in LONG}) == len({r["raw_problem"] for r in LONG}) == 4096
    for a, b in zip(LONG, SHORT):
        assert all(a[k] == b[k] for k in ("parent_id", "raw_problem", "problem", "gold", "level", "task"))
        assert a["problem"] == LEAD+a["raw_problem"]
        assert b["provenance"]["source_long_solution_sha256"] == a["solution_hash"] == sha(a["solution"].encode())
        assert b["solution_hash"] == sha(b["solution"].encode())
    return dict(rows=4096, distinct_problems=4096)


@check
def first_512_are_the_frozen_files():
    """The T1 L and R requests name the hashes of the files frozen earlier."""
    got = {}
    for kind, raw in (("long", LONG_RAW), ("concise", SHORT_RAW)):
        head = sha(b"".join(raw.splitlines(keepends=True)[:512]))
        for arm in "lr":
            for s in (17, 29):
                q = json.loads((R/f"amendment11_addendum11_results_v1/a11_9_t1_{kind}_{arm}_s{s}/REQUEST.json").read_bytes())
                assert q["dataset_sha256"] == head
        got[kind] = head
    return got


@check
def question_order():
    """Accepted questions follow the frozen order: the 4,096-problem file of the main grid, then the rest."""
    z = ZipFile(R/"tier1_llama_instruct_math_s17_v1/P_evidence.zip")
    main = [r["parent_id"] for r in rows(z.read("training/inputs/examples.jsonl"))]
    assert len(main) == 4096
    place = {p: i+1 for i, p in enumerate(main)}
    q = [r["provenance"]["question_number"] for r in LONG]
    assert q == sorted(q) and len(set(q)) == 4096 and q[-1] == REP["complete_long"]["processed"] == 4548 and q[511] == 570
    for r, n in zip(LONG, q):
        assert place.get(r["parent_id"], n) == n and (n > 4096) == (r["parent_id"] not in place)
    return dict(from_main_4096=sum(n <= 4096 for n in q), from_the_rest=sum(n > 4096 for n in q), accepted_of_processed=round(4096/4548, 4))


@check
def seeds_and_attempts():
    a, b = Counter(), Counter()
    for i, (x, y) in enumerate(zip(LONG, SHORT)):
        p, s = x["provenance"], y["provenance"]
        assert p["attempt"] in (1, 2, 3, 4) and p["sampling_seed"] == 17+4*p["question_number"]+p["attempt"]
        assert s["row_number"] == i+1 and s["attempt"] in (1, 2, 3, 4) and s["sampling_seed"] == 7000+4*(i+1)+s["attempt"]
        a[p["attempt"]] += 1
        b[s["attempt"]] += 1
    return dict(long_attempts=dict(sorted(a.items())), concise_attempts=dict(sorted(b.items())))


@check
def answers():
    """Score every last box again with my own extraction."""
    cfg = [LatexExtractionConfig(), ExprExtractionConfig()]
    bad, tail = defaultdict(list), Counter()
    from experiments.p012.evaluation import score_answer
    for kind, data in (("long", LONG), ("concise", SHORT)):
        for i, r in enumerate(data):
            x, after = last_box(r["solution"])
            assert x is not None, (kind, i)
            tail[kind, bool(after.strip(" .$*\n)]\\"))] += 1
            norm = lambda s: re.sub(r"\s+|\\left|\\right|\\!|\\,|\\ ", "", s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac"))
            if norm(x) == norm(r["gold"]):
                continue
            g, a = parse("$"+r["gold"]+"$", cfg), parse("$"+x+"$", cfg)
            if not verify(g, a):
                bad[kind].append((i, r["gold"], x))
    # The rest are decided by the project's frozen scorer and listed.
    left = {k: [(i, g, x) for i, g, x in v if not score_answer(x, g)] for k, v in bad.items()}
    assert not any(left.values()), left
    return dict(rescored=8192, settled_only_by_project_scorer={k: v for k, v in bad.items()},
                text_after_last_box={k: tail[k, True] for k in ("long", "concise")})


@check
def rewrites_look_like_solutions():
    ratio = [len(b["solution"])/len(a["solution"]) for a, b in zip(LONG, SHORT)]
    talk = re.compile(r"(?i)rewrit|original solution|concise version|as an ai|here is|here's|<think>|</think>|word count|words\)")
    odd = [i for i, r in enumerate(SHORT) if talk.search(r["solution"])]
    think = [i for i, r in enumerate(LONG) if re.search(r"</?think>|<\|", r["solution"])]
    assert not think
    return dict(median_length_ratio=round(st.median(ratio), 3), not_shorter=sum(x >= 1 for x in ratio), phrases_to_read=odd[:40], phrases=len(odd))


@check
def no_test_overlap():
    """The frozen rule (any 13 consecutive \\w+ tokens) and a looser one that splits subscripts and signs."""
    tests = test_problems()
    out = {}
    for name, pattern in (("frozen_rule", r"\w+"), ("looser_rule", r"[a-z0-9]+")):
        words = lambda s: re.findall(pattern, s.lower())
        grams, exact = set(), {" ".join(words(t)) for t in tests}
        for t in tests:
            w = words(t)
            grams.update(tuple(w[i:i+13]) for i in range(len(w)-12))
        out[name] = []
        for i, r in enumerate(LONG):
            w = words(r["raw_problem"])
            same, run = " ".join(w) in exact, any(tuple(w[k:k+13]) in grams for k in range(len(w)-12))
            if run or same:
                out[name].append((i, "same words" if same else "13 words"))
    # Read by hand. Row 450 shares the index run a1, a2, ... with an unrelated problem.
    # Row 2450 asks for cos(150 deg), and one test problem asks for cos(-150 deg).
    assert out["frozen_rule"] == [(2450, "same words")] and out["looser_rule"] == [(450, "13 words"), (2450, "same words")], out
    return dict(test_problems=len(tests), shared_13_word_runs_under_frozen_rule=0, flagged_and_read_by_hand=out["looser_rule"])


@check
def costs_and_gates():
    total = D(0)
    for k in ("complete_long", "complete_concise"):
        u = REP[k]["new_usage"]
        c = (D(u["uncached_prefill"])*D("0.30")+D(u["sampled"])*D("0.807"))/1_000_000
        assert c == D(u["uncached_upper_usd"])
        total += c
    assert REP["complete_concise"]["fallback_rows"] == 0 and REP["complete_long"]["T0-a"] is True
    s = Counter(r["provenance"]["attempt"] for r in SHORT[512:])
    assert sum(k*v for k, v in s.items()) == REP["complete_concise"]["new_usage"]["responses"]
    t = REP["complete_long"]["tokens"]["full_tokens"]
    assert t["max"] <= 2300 and REP["complete_long"]["processed"] == 4548
    return dict(cost_usd=str(total), longest_training_sequence=t["max"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    ok = sum(v["passed"] for v in OUT.values())
    a.out.write_text(json.dumps(dict(passed=ok, total=len(OUT), checks=OUT), indent=2, ensure_ascii=False)+"\n")
    print(ok, "of", len(OUT))
