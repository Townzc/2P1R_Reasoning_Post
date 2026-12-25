"""Frozen scoring contract. No service, raw pilot outputs or public text in this module."""
from __future__ import annotations

from fractions import Fraction
from statistics import fmean
from experiments.p012.evaluation import last_boxed, score_answer
from operations.p012.a11_addendum11_pilot_data import SSTOP, LIMIT, fingerprint, check

N = 1000
CONTENT_TEXT = 200004


def body_tokens(ids, tokenizer):
    """Only explicit Inkling content_text spans, including an unclosed last span."""
    spans = []
    active = False
    for token in ids:
        if token == CONTENT_TEXT:
            active = True
            spans.append([])
        elif tokenizer.is_special_token(token):
            active = False
        elif active:
            spans[-1].append(token)
    return spans


def label(response, gold, tokenizer):
    ids = response["tokens"]
    reason = response["stop_reason"]
    check(reason in ("length", "stop") and len(ids) <= LIMIT, "Invalid model response")
    full = tokenizer.decode(ids)
    body = "\n".join(tokenizer.decode(tokens) for tokens in body_tokens(ids, tokenizer))
    answer = last_boxed(full)
    alternate = last_boxed(body)
    normal = reason == "stop" and ids[-1:] == [SSTOP]
    correct = score_answer(answer, gold, "math")
    body_correct = correct if answer == alternate else score_answer(alternate, gold, "math")
    return dict(correct=correct, body_correct=body_correct, boxed=answer is not None,
                body_boxed=alternate is not None, finished=normal, completion_tokens=len(ids),
                sdk_stop=reason == "stop", terminal=ids[-1:] == [SSTOP],
                completion_sha256=fingerprint(ids))


def aggregate(rows, cards):
    check(len(rows) == len(cards) == len({c["uid"] for c in cards}) == N, "Incomplete 1,000-question evaluation")
    for row, card in zip(rows, cards, strict=True):
        check((row["uid"], row["seed"]) == (card["uid"], card["seed"]), "Question or seed mismatch")
        check(all(type(row[k]) is bool for k in ("correct", "body_correct", "boxed", "body_boxed",
                                                "finished", "sdk_stop", "terminal")), "Expected flags")
        check(row["finished"] == (row["sdk_stop"] and row["terminal"]), "Incorrect stop flag")
    count = sum(r["finished"] for r in rows)
    stats = dict(questions=N, finished=count, finish_rate=count/N,
                 mean_output_tokens=fmean(r["completion_tokens"] for r in rows),
                 output_tokens=sum(r["completion_tokens"] for r in rows))
    for prefix in ("", "body_"):
        hits = sum(r[prefix+"correct"] for r in rows)
        boxed = sum(r[prefix+"boxed"] for r in rows)
        finished_hits = sum(r[prefix+"correct"] and r["finished"] for r in rows)
        stats[prefix+"correct"] = hits
        stats[prefix+"accuracy"] = hits/N
        stats[prefix+"boxed"] = boxed
        stats[prefix+"boxed_rate"] = boxed/N
        stats[prefix+"finished_correct"] = finished_hits
        stats[prefix+"accuracy_given_finished"] = finished_hits/count if count else None
    return stats


def sensitivity(outcomes):
    """Both registered seeds required. Compare exact integer contrasts at all boundaries."""
    analyses = {}
    for mode, key in (("full", "correct"), ("body", "body_correct")):
        def gain(kind):
            cells = [outcomes[f"t3_{kind}_{arm}_s{seed}"] for seed in (17,29) for arm in ("r","l")]
            check(all(x["questions"] == N and 0 <= x[key] <= N for x in cells), "Bad outcome table")
            return Fraction(sum((1 if i%2==0 else -1)*x[key] for i,x in enumerate(cells)),2*N)
        thought, short = gain("thinking"), gain("concise")
        analyses[mode] = dict(thinking_pp=float(100*thought), concise_pp=float(100*short),
                               difference_pp=float(100*(thought-short)),
                               decisions={"T3-a":100*thought>=3,"T3-c":100*short>=-3,"T3-d":100*(thought-short)>=8})
    analyses["changed"] = [k for k,v in analyses["full"]["decisions"].items()
                           if analyses["body"]["decisions"][k] != v]
    return analyses
