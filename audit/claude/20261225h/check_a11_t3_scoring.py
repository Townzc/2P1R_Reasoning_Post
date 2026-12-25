"""Second implementation of the T3 scoring rules and of the T3-a, T3-c and T3-d decisions.

    python -B check_a11_t3_scoring.py --out CHECK_T3_SCORING.json   (tree of 9ad01e8f2; tml-renderers, math-verify)
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path.cwd()))
from tml_renderers import renderers
from operations.p012 import a11_addendum11_t3_scoring as s

TOK = renderers.Inkling2().tokenizer
MODEL, TEXT, THINK, CLOSE, END = 200001, 200004, 200008, 200010, 200006


def box(t):
    k = -1
    i = t.find("\\boxed")
    while i >= 0:
        if t[i+6:].lstrip().startswith("{"):
            k = i
        i = t.find("\\boxed", i+1)
    if k < 0:
        return None
    r = t[k+6:].lstrip()
    depth, esc = 0, False
    for j, c in enumerate(r):
        if not esc:
            depth += (c == "{")-(c == "}")
        esc = c == "\\" and not esc
        if depth == 0:
            return r[1:j].strip() or None
    return None


def main(out):
    rng = random.Random(20261225)
    parts = ["\\boxed{2}", "\\boxed{ 3 }", "\\boxed{2", "\\boxed{}", "so x = 2. ", "\\boxed{\\{2\\}}", "\\boxed {2}", "\\boxed{\\frac{4}{2}}", " then "]
    good = {"2", "\\frac{4}{2}", "\\{2\\}"}  # the shared MATH scorer accepts the set {2} for 2
    seen = dict(correct=0, body_correct=0, differ=0, finished=0)
    for _ in range(3000):
        ids, body = [], []
        for _ in range(rng.randint(0, 5)):
            kind = rng.choice((TEXT, THINK, TEXT, None))
            text = "".join(rng.choice(parts) for _ in range(rng.randint(0, 4)))
            if kind is None:
                ids += [MODEL]+TOK.encode_ordinary(text)
            else:
                ids += [MODEL, kind]+TOK.encode_ordinary(text)
                if kind == TEXT:
                    body.append(text)
            if rng.random() < .8:
                ids.append(CLOSE)
        end, reason = rng.random() < .6, rng.choice(("stop", "length"))
        ids += [END]*end
        got = s.label(dict(tokens=ids, stop_reason=reason), "2", TOK)
        full, part = box(TOK.decode(ids)), box("\n".join(body))
        want = dict(correct=full in good, body_correct=part in good, boxed=full is not None, body_boxed=part is not None,
                    finished=end and reason == "stop", completion_tokens=len(ids))
        assert {k: got[k] for k in want} == want, (ids, got, want)
        for k in ("correct", "body_correct", "finished"):
            seen[k] += want[k]
        seen["differ"] += want["correct"] != want["body_correct"]
    # Addendum 11: T3-a gain (R-L) at least 3 on thinking; T3-c gain at most -3 on concise; T3-d gap at least 8.
    wrong = {"T3-a": 0, "T3-c": 0, "T3-d": 0}
    n = 4000
    for _ in range(n):
        t = {}
        for z in (17, 29):
            for k, shift in (("thinking", 30), ("concise", -30)):
                for a in "lr":
                    t[f"t3_{k}_{a}_s{z}"] = {q: 500+rng.randint(-25, 25)+shift*(a == "r") for q in ("correct", "body_correct")} | dict(questions=1000)
        o = s.sensitivity(t)
        for mode, key in (("full", "correct"), ("body", "body_correct")):
            g = {k: sum(Fraction(t[f"t3_{k}_r_s{z}"][key]-t[f"t3_{k}_l_s{z}"][key], 10) for z in (17, 29))/2 for k in ("thinking", "concise")}
            want = {"T3-a": g["thinking"] >= 3, "T3-c": g["concise"] <= -3, "T3-d": g["thinking"]-g["concise"] >= 8}
            assert abs(o[mode]["thinking_pp"]-float(g["thinking"])) < 1e-9 and abs(o[mode]["concise_pp"]-float(g["concise"])) < 1e-9
            for k in want:
                wrong[k] += o[mode]["decisions"][k] != want[k]
    p = json.loads(Path("reports/p012_20261111/amendment11_addendum11_review_v1/PREDICTIONS.json").read_bytes())["frozen"]
    doc = dict(target_commit="9ad01e8f29dfc6da88ffcb411cab90e1fb0199d7", answer_scoring_passed=True,
               decisions_passed=not any(wrong.values()), sequences=3000, counts=seen, decisions_compared=2*n, decisions_wrong=wrong,
               frozen_text={k: p[k] for k in ("T3-a", "T3-c", "T3-d")})
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False)+"\n")
    print(json.dumps(doc, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, required=True)
    main(a.parse_args().out)
