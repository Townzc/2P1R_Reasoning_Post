"""Independent CPU review of the T3 pilot packet (Addendum 11, e105faec2).

Run from an unpacked tree of the target commit, in an environment with tinker 0.43.0, tinker-cookbook 0.9.0,
tml-renderers 0.5.3 and math-verify 0.9.0:
    python -B review_a11_addendum11_pilot.py --out REVIEW_T3.json
No provider is contacted. Grid, prices, budget and gates are rewritten here from the protocol text.
"""
import argparse
from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import re
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path.cwd()))
R = Path("reports/p012_20261111")
P = R/"amendment11_addendum11_review_v1"
OUT = {}
sha = lambda b: sha256(b).hexdigest()
enc = lambda o: (json.dumps(o, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n").encode()
fp = lambda o: sha(enc(o))
load = lambda n: json.loads((P/(n+".json")).read_bytes())
PLAN, PILOT, REN, REQ, EVAL, BUD, PRED = map(load, ("PLAN", "PILOT", "RENDERING", "REQUESTS", "EVALUATION", "BUDGET", "PREDICTIONS"))
M = D(1_000_000)
TP, TS, SP, SS, ST = map(D, ("0.30", "0.807", "0.15", "0.50", "0.75"))


def check(f):
    try:
        OUT[f.__name__] = dict(passed=True, **(f() or {}))
    except Exception as e:
        OUT[f.__name__] = dict(passed=False, error=type(e).__name__+": "+str(e)[:400])
    print(f.__name__, OUT[f.__name__]["passed"], flush=True)


@check
def bindings():
    b = load("BINDINGS")
    for n, h in b["files_sha256"].items():
        assert sha((P/n).read_bytes()) == h, n
    for n, h in b["code_sha256"].items():
        hit = [p for p in (Path("operations/p012")/n, Path("experiments/p012")/n) if p.is_file()]
        assert len(hit) == 1 and sha(hit[0].read_bytes()) == h, n
    assert b["protocol"].startswith("27effac9a")
    return dict(files=len(b["files_sha256"]), code=len(b["code_sha256"]))


@check
def grid_and_recipe():
    want = []
    for phase, seed in ((1, 17), (2, 29)):
        want += [(phase, seed, "concise", a) for a in "LRP"]+[(phase, seed, k, a) for k in ("long", "thinking") for a in "LR"]
    want += [(3, 17, "thinking", "P"), (4, 29, "thinking", "P")]
    got = [(g["phase"], g["seed"], g["solution_type"], g["arm"]) for g in REQ["grid"]]
    assert got == want and len(got) == 16
    for g in REQ["grid"]:
        n, e = {"L": (512, 2), "R": (512, 16), "P": (4096, 2)}[g["arm"]]
        assert (g["n"], g["epochs"], g["expected_steps"]) == (n, e, n*e//8) and g["admitted"] is False
    s, t = REQ["student"], REQ["data"]["teacher"]
    assert (s["base_model"], s["rank"], s["batch_size"], s["schedule"], s["warmup_steps"], s["lr"]) == (
        "thinkingmachines/Inkling-2-Mini-Base", 32, 8, "cosine", 0, 4.725e-4)
    assert (t["temperature"], t["top_p"], t["max_tokens"], t["attempts"]) == (.7, 1.0, 16384, 4)
    e = EVAL["parameters"]
    assert (e["temperature"], e["top_p"], e["max_tokens"]) == (.7, 1.0, 16384)
    return dict(fits=16)


@check
def predictions():
    want = dict(zip(["T3-a", "T3-b", "T3-c", "T3-d", "T3-e", "T3-f", "T3-g", "T3-h", "T4-a", "T4-b", "T4-c", "T5-a"],
                    [60, 55, 70, 65, 60, 60, 75, 50, 80, 60, 80, 85]))
    assert {k: v["confidence_pct"] for k, v in PRED["frozen"].items()} == want
    assert set(PRED["cancelled"]) == {"T2-0", "T2-a", "T2-b"}


def math_tests():
    z = ZipFile(R/"tier1_llama_instruct_math_s17_v1/L_evidence.zip")
    return [json.loads(x) for x in z.read("evaluation/inputs.jsonl").splitlines()]


@check
def evaluation_questions_and_prompts():
    """Rebuild the 1,000 questions and render every prompt from the public MATH file."""
    from tml_renderers import renderers, tinker as tt
    from tinker_cookbook.third_party.tml_renderers_compat import tinker_messages_to_message_list
    tests = math_tests()
    first = [r for r in tests if r["math500_id"] is not None]
    rest = [r for r in tests if r["math500_id"] is None]
    chosen = first+random.Random(20261225).sample(rest, 500)
    assert (len(first), len(rest)) == (500, 4500)
    r = renderers.Inkling2()
    lead = ("Solve the following math problem. Make sure to put the answer (and only answer) inside \\boxed{}.\n\n")
    for i, (q, row) in enumerate(zip(EVAL["questions"], chosen, strict=True)):
        spans, _ = r.render_for_completion(tinker_messages_to_message_list([dict(role="user", content=lead+row["problem"])]))
        ids = tt.token_spans_to_tinker_model_input(spans).to_ints()
        assert (q["uid"], q["seed"], q["prefill"], q["prefix_sha256"]) == (row["id"], 20261225+i, len(ids), fp(ids)), i
    assert PLAN["eval_ids"] == EVAL["questions"]
    return dict(prompts_rebuilt=len(chosen), prefill_tokens=sum(q["prefill"] for q in EVAL["questions"]))


@check
def training_format():
    """The pilot's own format code against the official recipe's conversion, on made-up solutions."""
    from tml_renderers import renderers
    from tinker_cookbook.supervised.data import build_supervised_examples
    from tinker_cookbook.messages import TrainOnWhat
    from tinker_cookbook.hyperparam_utils import get_lr
    from operations.p012 import a11_addendum11_pilot_data as d
    f = d.Format.__new__(d.Format)
    f.student = renderers.Inkling2()
    assert get_lr(d.STUDENT) == 4.725e-4
    rng = random.Random(7)
    tests = math_tests()
    n = 0
    for row in rng.sample(tests, 150):
        body = " ".join(rng.choice(tests)["problem"] for _ in range(rng.randint(1, 4)))+f"\n\n\\boxed{{{row['gold']}}}"
        for thinking in (None, "\n\n".join(rng.choice(tests)["problem"] for _ in range(rng.randint(1, 12)))):
            problem = d.prompt_text(row["problem"], "omi2")
            ex = f.training(problem, body, thinking)
            content = body if thinking is None else [dict(type="thinking", thinking=thinking), dict(type="text", text=body)]
            (mi, w), = build_supervised_examples([dict(role="user", content=problem), dict(role="assistant", content=content)],
                                                f.student, TrainOnWhat.ALL_ASSISTANT_MESSAGES)
            ids = mi.to_ints()
            assert ids == ex["ids"] and [i for i, x in enumerate(w.tolist()) if x] == list(range(ex["prefix"], len(ids)))
            text = f.student.tokenizer.decode(ids)
            assert text.count("<|message_user|>") == 1 and ("<|content_thinking|>" in text) == (thinking is not None)
            x = d.datum(ex)
            assert x.model_input.to_ints() == ids[:-1] and x.loss_fn_inputs["target_tokens"].data == ids[1:]
            assert sum(x.loss_fn_inputs["weights"].data) == len(ids)-ex["prefix"]
            n += 1
    return dict(sequences=n)


@check
def generation_accounting():
    """Attempts stop at the first success, and the gates, lengths and charges follow from the counts."""
    parents = {p["source_index"]: p for p in PLAN["pilot_parents"]}
    assert len(parents) == 64 and all(p["seeds"] == [30000+4*i+a for a in range(1, 5)] for i, p in parents.items())
    seen = defaultdict(list)
    for a in PILOT["generation"]["attempts"]:
        seen[a["index"]].append(a)
    assert set(seen) == set(parents)
    ok = {}
    for i, group in seen.items():
        states = [a["state"] for a in sorted(group, key=lambda a: a["attempt"])]
        assert [a["attempt"] for a in sorted(group, key=lambda a: a["attempt"])] == list(range(1, len(group)+1))
        assert "accepted" not in states[:-1] and (states[-1] == "accepted" or len(states) == 4)
        if states[-1] == "accepted":
            ok[i] = max(group, key=lambda a: a["attempt"])["tokens"]
    pairs = {r["source_index"]: r for r in REN["paired"]}
    assert set(ok) == set(pairs) and len(ok) == 53 >= 45
    assert all(ok[i]-pairs[i]["teacher_tokens"] in (0, 1) for i in ok)
    mean = sum(r["teacher_tokens"] for r in pairs.values())/len(pairs)
    assert abs(mean-PILOT["generation"]["mean_teacher_tokens"]) < 1e-9 and mean >= 2200
    for r in pairs.values():
        for k in ("concise", "long", "thinking"):
            assert r[k]["sequence_tokens"] <= 8192 and r[k]["target_tokens"] == r[k]["sequence_tokens"]-r["prefix_tokens"]
            assert r[k]["end_token"] == 200006 and r[k]["prefix_matches"]
        p = parents[r["source_index"]]
        assert (r["concise"]["sequence_tokens"], r["long"]["sequence_tokens"]) == (p["short_tokens"], p["long_tokens"])
    teacher = sum(TP*parents[i]["teacher_prefill"]*len(g)+TS*sum(a["tokens"] for a in g) for i, g in seen.items())/M
    by_uid = {r["uid"]: r for r in pairs.values()}
    train = D(0)
    for k in ("concise", "thinking"):
        t = sum(by_uid[u][k]["sequence_tokens"] for u in PILOT["paired_training_order"])
        assert t == PILOT["training"][k]["total_training_tokens"]
        train += ST*t/M
        for s in PILOT["training"][k]["steps"]:
            assert math.isclose(s["lr"], 4.725e-4*.5*(1+math.cos(math.pi*(s["step"]-1)/8)), rel_tol=1e-9)
    assert len(PILOT["paired_training_order"]) == 64 and len(set(PILOT["paired_training_order"][:53])) == 53
    ev = sum(SP*sum(q["prefill"] for q in EVAL["questions"][:20])+SS*sum(x["tokens"] for x in v) for v in PILOT["evaluation"].values())/M
    assert teacher+train+ev == D(PILOT["usage"]["uncached_upper_usd"]) <= 5
    assert teacher.quantize(D("1e-9")) == D(BUD["pilot_teacher_usd"]).quantize(D("1e-9"))
    return dict(qualified=len(ok), mean_teacher_tokens=round(mean, 2), charge_usd=str(teacher+train+ev))


@check
def endings():
    out = {}
    for k, v in REN["pilot_samples"].items():
        rec = v["records"]
        assert v["normal_stop"] == sum(r["stopped"] and r["terminal"] for r in rec)
        assert v["parsed_text_and_end"] == sum(r["parsed_text_and_end"] for r in rec)
        out[k] = dict(normal=v["normal_stop"], hit_16384=sum(not r["stopped"] for r in rec),
                      stopped_without_end_token=sum(r["stopped"] and not r["terminal"] for r in rec),
                      ended_but_no_answer_text=sum(r["terminal"] and not r["parsed_text_and_end"] for r in rec))
    return out


@check
def forecast():
    n = 53
    mean_up = lambda x: math.ceil(sum(x)/len(x))
    length = {k: mean_up([r[k]["sequence_tokens"] for r in REN["paired"]]) for k in ("concise", "long", "thinking")}
    out = {k: mean_up([r["tokens"] for r in v]) for k, v in PILOT["evaluation"].items()}
    out["long"] = max(out.values())
    pre = sum(q["prefill"] for q in EVAL["questions"])
    per = D(BUD["pilot_teacher_usd"])/n
    cost = {(g["phase"], g["id"]): (SP*pre+SS*1000*out[g["solution_type"]]+ST*length[g["solution_type"]]*g["n"]*g["epochs"])/M
            for g in REQ["grid"]}
    first = sum(v for (p, _), v in cost.items() if p <= 2)+per*(512-n)+(SP*pre+SS*1000*16384)/M
    other = D(BUD["spent_and_forecast_other_usd"])+D(BUD["pilot_usd"])
    third = sum(v for (p, _), v in cost.items() if p == 3)+per*3584
    fourth = sum(v for (p, _), v in cost.items() if p == 4)
    assert abs(other+first-D(BUD["after_optional_cuts_usd"])) < D("1e-6")
    assert abs(other+first+third+fourth-D(BUD["all_phases_usd"])) < D("1e-6")
    assert other+first <= 280 < other+first+third and BUD["retained_phases"] == [1, 2]
    # A shorter teacher limit: attempts above it were rejected anyway.
    att = PILOT["generation"]["attempts"]
    top = max(a["tokens"] for a in att if a["state"] == "accepted")
    ratio = min((r["thinking"]["sequence_tokens"]-r["prefix_tokens"])/r["teacher_tokens"] for r in REN["paired"])
    total = sum(a["tokens"] for a in att)
    cap = {c: round(1-sum(min(a["tokens"], c) for a in att)/total, 3) for c in (9216, 10240, 12288)}
    return dict(phase_1_2=str(round(first, 2)), phase_3=str(round(third, 2)), phase_4=str(round(fourth, 2)), other=str(round(other, 2)),
                longest_accepted=top, least_student_tokens_per_teacher_token=round(ratio, 3), teacher_tokens_saved_by_limit=cap)


@check
def nothing_private():
    bad = re.compile(rb"tinker://|(?<![\w])/(?:Users|home|root)/|[\w.]+@[\w-]+\.(?:com|edu)|\"(?:problem|gold|solution|text|thinking_text)\"\s*:\s*\"")
    for f in P.iterdir():
        assert not bad.search(f.read_bytes()), f.name


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    ok = sum(v["passed"] for v in OUT.values())
    a.out.write_text(json.dumps(dict(target_commit="e105faec267569976e1faca1d43f066a3fdda5d1", passed=ok, total=len(OUT), checks=OUT), indent=2, ensure_ascii=False)+"\n")
    print(ok, "of", len(OUT))
