"""Offline Addendum 9 T0 requests and deterministic replay. This module has no API client."""

from __future__ import annotations

import argparse
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import sqlite3
from zipfile import ZipFile

from . import a6_length_data as a6, a7_concise_data as a7, a11_addendum9_data as data
from .data_pool import normalized, ngrams
from .evaluation import last_boxed, prompt_text, score_answer, sha256_file
from .tinker_lora import COOKBOOK_COMMIT, RENDERER, load_renderer, rendered_datum, write_json

A6 = data.REPORT / "a6_2_9b_m512_v1"
A7 = data.REPORT / "a7_1_concise_data_v1/9b"
TEACHER = "Qwen/Qwen3.5-9B"
TARGET = 4096
PREFIX = 512
PRIOR_QUESTIONS = 570
STAGES = {"long": ("question_number", 4096, 17), "concise": ("row_number", 2048, 7000)}
PINS = {
    A6 / "MANIFEST.json": "e9fbd12b1c39faa60f9e6eaa3cde5e6f3a830e06e72ccd5952cbafd5a1f278d2",
    A7 / "MANIFEST.json": "0f03fafcf7b0c10fecc876e484fa85e84220f408a58d13d6aff1d2e0ee3274d5",
    A7 / "REQUEST.json": "b3cca0127d5e56b5531b8d5ecaa76e42035c9006d76d0ea4506aa6033fd49c3c",
    Path(a6.__file__): "2e38102f45a60cf65183302548834488df93315eca20b3ba918aa3d73d9ca51b",
    Path(a7.__file__): "ce3d1cff9f24fc430558e9d18bfabf63dcc8a717b1c8ad44b2c709bb4bf0051e",
}
TEMPLATE = Path(a7.__file__).with_name("a7_concise_prompt.txt")
TEST_SHA = "19019b07cca9bedc519149cef9fad8765cc40cb0fc1129b28485dab0d750848d"


def digest(blob):
    return sha256(blob).hexdigest()


def serialize(rows):
    return b"".join((json.dumps(r, ensure_ascii=False) + "\n").encode() for r in rows)


def verified_rows(path, expected):
    blob = data.checked(path, expected).read_bytes()
    return [json.loads(line) for line in blob.splitlines()]


def order_ids(index):
    eligible = data.check_order("math", index)
    train = index["training4096"]
    tail = eligible - set(train)
    order = train + [pid for pid in index["full_eligible_order"] if pid in tail]
    if len(order) != 6123 or len(set(order)) != len(order) or set(order) != eligible:
        raise ValueError("T0 candidate order incomplete")
    return order


def check_exclusion(rows, tests):
    keys = {normalized(t["problem"]) for t in tests}
    grams = set().union(*(ngrams(t["problem"]) for t in tests))
    if len(tests) != 5000:
        raise ValueError("Need the frozen 5000-question test exclusion")
    for r in rows:
        if normalized(r["raw_problem"]) in keys or ngrams(r["raw_problem"]) & grams:
            raise ValueError("Test overlap in T0 candidates")


def inventory(private):
    frozen = private / "c6_frozen_v1"
    c6 = data.read(data.checked(frozen / "MANIFEST.json", data.C6_SHA))
    math = c6["tasks"]["math"]
    ids = order_ids(data.read(data.checked(frozen / "math/PARENT_ORDER.json", math["parent_order_sha256"])))
    rows = verified_rows(frozen / "math/P.jsonl", math["files"]["P.jsonl"]["sha256"])
    if [r["parent_id"] for r in rows] != ids[:4096]:
        raise ValueError("C6 P changed")
    pool = data.checked(private / "c5_collect_v2/pool.sqlite", c6["collection_database_sha256"])
    lengths = data.checked(private / "c5_lengths_v1/lengths.sqlite", c6["length_database_sha256"])
    with closing(sqlite3.connect(pool.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS lens", (lengths.resolve().as_uri() + "?mode=ro",))
        db.execute("PRAGMA query_only=ON")
        for pid in ids[4096:]:
            parent, = db.execute("SELECT payload FROM parents WHERE task='math' AND id=?", (pid,)).fetchone()
            rows.append(data.choose(db, json.loads(parent))[0])
    if [r["parent_id"] for r in rows] != ids:
        raise ValueError("C5 tail changed")
    tests = verified_rows(private / "main_eval/inputs_v1/math5000.jsonl", TEST_SHA)
    check_exclusion(rows, tests)
    return rows, {"candidate_count": len(ids), "training4096_then_tail": len(ids) - 4096,
                  "order_sha256": math["parent_order_sha256"], "test_file_sha256": TEST_SHA,
                  "c6_sha256": data.C6_SHA, "pool_sha256": c6["collection_database_sha256"],
                  "lengths_sha256": c6["length_database_sha256"], "holdout_and_demo_overlap": 0,
                  "test_exact_and_13gram_overlap": 0, "ordered_ids_sha256": digest(json.dumps(ids).encode())}


def parameters(stage, n, attempt):
    key, limit, base = STAGES[stage]
    if not (1 <= n <= (6123 if stage == "long" else TARGET) and 1 <= attempt <= 4):
        raise ValueError("Invalid one-based position or attempt")
    return {key: n, "attempt": attempt, "sampling_seed": base + 4*n + attempt,
            "temperature": 0.0 if attempt == 1 else 0.7, "max_tokens": limit,
            "top_k": -1, "top_p": 1.0, "num_samples": 1}


def prompt(stage, n, source, tokenizer, renderer, long=None):
    if source["task"] != "math" or source["problem"] != prompt_text(source["raw_problem"], "omi2"):
        raise ValueError("Wrong task or double-wrapped source")
    text = source["problem"]
    extra = {}
    if stage == "concise":
        if any(long[k] != source[k] for k in ("parent_id", "problem", "raw_problem", "gold")):
            raise ValueError("Mismatched long and source solution")
        target = a7.target_words(source["solution"])
        text = a7.literal_prompt(data.checked(TEMPLATE, a7.TEMPLATE_SHA256).read_text(), target,
                                 source["raw_problem"], long["solution"])
        extra["target_words"] = target
    messages = [{"role": "user", "content": text}]
    ids = renderer.build_generation_prompt(messages).to_ints()
    hf = tokenizer.apply_chat_template(messages, add_generation_prompt=True,
                                       enable_thinking=False, return_dict=False)
    if ids != hf or len(ids) + STAGES[stage][1] > 8192:
        raise ValueError("Renderer or capacity mismatch")
    return {"id": source["parent_id"], **extra, "prompt_token_ids": ids,
            "attempts": [parameters(stage, n, a) for a in range(1, 5)]}


def chosen_row(stage, source, request, returned, tokenizer, renderer):
    """Run on a saved response. A6 checks length before the training renderer's 4096 guard."""
    from tinker_cookbook import renderers

    attempt = returned["attempt"]
    if not 1 <= attempt <= 4:
        raise ValueError("Unexpected attempt")
    cfg = request["attempts"][attempt - 1]
    expected = {k: v for k, v in request.items() if k != "attempts"}
    expected.update({k: cfg[k] for k in (STAGES[stage][0], "attempt", "sampling_seed", "temperature")})
    if any(returned[k] != v for k, v in expected.items()):
        raise ValueError("Saved response does not match the request")
    ids = returned["token_ids"]
    reason = returned["finish_reason"]
    if (len(ids) > cfg["max_tokens"] or reason not in ("stop", "length")
            or tokenizer.decode(ids, skip_special_tokens=False) != returned["text"]):
        raise ValueError("Invalid raw sequence")
    solution = tokenizer.decode(a6.strip_terminal_tokens(ids, renderer.get_stop_sequences()),
                                skip_special_tokens=False)
    if stage == "long":
        model_input, _ = renderer.build_supervised_example(
            [{"role": "user", "content": source["problem"]}, {"role": "assistant", "content": solution}],
            train_on_what=renderers.TrainOnWhat.LAST_ASSISTANT_MESSAGE)
        correct = score_answer(last_boxed(solution), source["gold"], "math")
        if reason != "stop" or not correct or model_input.length > 2300:
            return None
        if any(x in solution for x in ("<think>", "</think>", "<|im_end|>", "<|endoftext|>")):
            raise ValueError("A6 marker self-check failed")
        provenance = {"teacher": TEACHER, "sequence_id": returned["sequence_id"],
                      "question_number": cfg["question_number"], "attempt": attempt,
                      "sampling_seed": cfg["sampling_seed"]}
    else:
        check = a7.eligibility(solution, source["gold"], reason, tokenizer.all_special_tokens)
        if not check["eligible"]:
            return None
        provenance = {"teacher": TEACHER, "construction": "A7 same-teacher concise rewrite",
                      "source_long_solution_sha256": digest(source["solution"].encode()),
                      "row_number": cfg["row_number"], "attempt": attempt,
                      "sampling_seed": cfg["sampling_seed"], "sequence_id": returned["sequence_id"]}
    row = dict(source, solution=solution, solution_hash=digest(solution.encode()), provenance=provenance)
    row.pop("training_tokens", None)
    return row


def usage_cost(prefill, sampled, prices):
    if any(type(n) is not int or n < 0 for n in (prefill, sampled)):
        raise ValueError("Invalid token count")
    p, s = (Decimal(str(prices[k])) for k in ("prefill", "sample"))
    if not all(x.is_finite() and x > 0 for x in (p, s)):
        raise ValueError("Supply verified prices for both token types")
    return (p * prefill + s * sampled) / Decimal(1_000_000)


def admit(charged, reserved, forecast):
    terms = [Decimal(str(x)) for x in (charged, reserved, forecast)]
    if not all(v.is_finite() and v >= 0 for v in terms) or terms[2] <= 0:
        raise ValueError("Incomplete budget state")
    total = terms[0] + terms[1] + Decimal("1.5") * terms[2]
    if total > Decimal(240):
        raise ValueError("STOP: T0 + T1 + T2 exceeds the Addendum 9 cap")
    return total


def wave_cost(stage, requests, prices, charged, reserved, estimated_output_tokens):
    """Check the ledger and worst-case uncached charge before each wave."""
    if not 1 <= len(requests) <= 16 or len({r["id"] for r in requests}) != len(requests):
        raise ValueError("Expected a wave of up to sixteen distinct questions")
    prompts = sum(len(r["prompt_token_ids"]) for r in requests)
    expected = usage_cost(prompts, estimated_output_tokens, prices)
    maximum = usage_cost(prompts, len(requests) * STAGES[stage][1], prices)
    projected = admit(charged, reserved, expected)
    if Decimal(str(charged)) + Decimal(str(reserved)) + maximum > 240:
        raise ValueError("STOP: uncached wave maximum exceeds remaining budget")
    return {"ledger_plus_forecast_x1_5_usd": str(projected), "maximum_wave_usd": str(maximum)}


def usage(records, prices):
    prefill = sum(len(r["prompt_token_ids"]) for r in records)
    sampled = sum(len(r["token_ids"]) for r in records)
    return {"responses": len(records), "uncached_prefill": prefill, "sampled": sampled,
            "uncached_upper_usd": str(usage_cost(prefill, sampled, prices))}


def originals(stage):
    folder = A6 if stage == "long" else A7
    manifest = data.read(data.checked(folder / "MANIFEST.json", PINS[folder / "MANIFEST.json"]))
    with ZipFile(folder / "construction_evidence.zip") as archive:
        blob = archive.read("raw.jsonl")
        if digest(blob) != manifest["files"]["raw.jsonl"]:
            raise ValueError("Frozen attempts changed")
    return [json.loads(line) for line in blob.splitlines()], manifest


def consume(stage, requests, raw, sources, tokenizer, renderer, target):
    """Validate completed, saved responses in source order. Keep the first eligible attempt."""
    key = STAGES[stage][0]
    index = {(x[key], x["attempt"]): x for x in raw}
    if len(index) != len(raw):
        raise ValueError("Duplicate saved attempt")
    selected, fallback, positions = [], [], []
    for req, src in zip(requests, sources, strict=True):
        n = req["attempts"][0][key]
        for a in range(1, 5):
            record = index.pop((n, a), None)
            if record is None:
                raise ValueError("Missing response. Preserve partial results before any recovery")
            item = chosen_row(stage, src, req, record, tokenizer, renderer)
            if item is not None:
                break
        if item is None and stage == "concise":
            fallback.append(n)
            if a7.fallback_limit_exceeded(len(fallback)):
                raise ValueError("STOP: A7 fallback limit exceeded")
            item = dict(src)
        if item is not None:
            selected.append(item)
            positions.append(n)
        if len(selected) == target:
            break
    if len(selected) != target:
        raise ValueError("STOP: insufficient eligible rows. Preserve the original thresholds")
    if index:
        raise ValueError("Surplus attempt after selection or unexpected parent")
    return selected, positions, fallback


def teacher(private):
    for path, pinned in PINS.items():
        data.checked(path, pinned)
    request = data.read(A7 / "REQUEST.json")
    if (request["model"], request["cookbook_commit"]) != (TEACHER, COOKBOOK_COMMIT):
        raise ValueError("Unexpected T0 teacher")
    request["asset"]["path"] = str(private / "tinker_assets_v1/Qwen__Qwen3.5-9B")
    tokenizer, renderer = load_renderer(request)
    if renderer.get_stop_sequences() != [248046]:
        raise ValueError("Unexpected stop sequence")
    return tokenizer, renderer, request


def supervised(rows, tokenizer, renderer, is_long):
    lengths, full = [], []
    for row in rows:
        if not score_answer(last_boxed(row["solution"]), row["gold"], "math"):
            raise ValueError("Selected answer fails final self-check")
        _, ev = rendered_datum(row, tokenizer, renderer)
        full.append(len(ev["input_token_ids"]))
        lengths.append(ev["target_tokens"])
    if is_long and max(full) > 2300:
        raise ValueError("Long answer length self-check failed")
    return {"full_tokens": a6.distribution(full), "supervised_tokens": a6.distribution(lengths)}


def replay_prefix(candidates, tokenizer, renderer, prices):
    prefix, info, orig = {}, {}, []
    for stage in ("long", "concise"):
        raw, manifest = originals(stage)
        if stage == "long":
            src = candidates[:PRIOR_QUESTIONS]
            requests = [prompt(stage, i, r, tokenizer, renderer) for i, r in enumerate(src, 1)]
        else:
            src = prefix["long"]
            requests = [prompt(stage, i, s, tokenizer, renderer, l)
                        for i, (s, l) in enumerate(zip(orig, src, strict=True), 1)]
        rows, positions, fallback = consume(stage, requests, raw, src, tokenizer, renderer, PREFIX)
        if stage == "long":
            orig = [candidates[i-1] for i in positions]
            if (serialize(orig) != data.checked(A6 / "short.jsonl", manifest["files"]["short.jsonl"]).read_bytes()
                    or positions[-1] != PRIOR_QUESTIONS or manifest["processed_questions"] != PRIOR_QUESTIONS):
                raise ValueError("T0 must resume after all 570 fully processed M512 parents")
        name = stage + ".jsonl"
        frozen = data.checked((A6 if stage == "long" else A7) / name, manifest["files"][name])
        if serialize(rows) != frozen.read_bytes() or [r["parent_id"] for r in rows] != manifest["ordered_parent_ids"]:
            raise ValueError("Frozen 512-row byte replay mismatch")
        prefix[stage] = rows
        stats = supervised(rows, tokenizer, renderer, stage == "long")
        prior = manifest["tokens"]["long"] if stage == "long" else manifest["tokens_teacher_tokenizer"]
        if any(stats[k] != prior[k] for k in stats):
            raise ValueError("Teacher token counts changed")
        pf, sm = [sum(len(r[k]) for r in raw) for k in ("prompt_token_ids", "token_ids")]
        info[stage] = dict(rows=len(rows), byte_identical=True, sha256=sha256_file(frozen), tokens=stats,
                           attempts_replayed=len(raw), processed=len(src), original_fallbacks=len(fallback),
                           original_raw_sha256=manifest["files"]["raw.jsonl"], prefill=pf, sampled=sm,
                           historical_uncached_usd=str(usage_cost(pf, sm, prices)))
    return info


def complete_long(bank, receipt, raw, tokenizer, renderer, prices):
    """After generation, replay saved attempts and construct exactly the missing A7 requests."""
    if receipt["protocol"] != data.PROTOCOL:
        raise ValueError("Unexpected protocol")
    pins = receipt["private_sha256"]
    rows = verified_rows(bank / "sources.jsonl", pins["sources.jsonl"])
    reqs = verified_rows(bank / "long_requests.jsonl", pins["long_requests.jsonl"])
    prefix = verified_rows(bank / "long_512.jsonl", pins["long_512.jsonl"])
    selected, positions, _ = consume("long", reqs, raw, rows[PRIOR_QUESTIONS:], tokenizer, renderer, TARGET-PREFIX)
    long_rows = prefix + selected
    if (len({r["parent_id"] for r in long_rows}) != TARGET
            or serialize(prefix) != (A6 / "long.jsonl").read_bytes()):
        raise ValueError("Long dataset incomplete or prefix changed")
    requests = [prompt("concise", i, rows[q-1], tokenizer, renderer, r)
                for i, (q, r) in enumerate(zip(positions, selected, strict=True), PREFIX+1)]
    summary = {"processed": positions[-1], "eligible_rate": TARGET / positions[-1],
               "attempts_eligible_rate": TARGET / (receipt["prefix"]["long"]["attempts_replayed"] + len(raw)),
               "T0-a": positions[-1] < len(rows), "new_usage": usage(raw, prices),
               "long_sha256": digest(serialize(long_rows)), "requests_sha256": digest(serialize(requests)),
               "tokens": supervised(long_rows, tokenizer, renderer, True)}
    return long_rows, requests, summary


def complete_concise(long_rows, requests, summary, raw, tokenizer, renderer, prices):
    """Finish A7 replay. Student token checks and independent data review still precede training."""
    if (digest(serialize(long_rows)) != summary["long_sha256"]
            or digest(serialize(requests)) != summary["requests_sha256"]):
        raise ValueError("Long inputs changed after the request freeze")
    manifest = data.read(data.checked(A7 / "MANIFEST.json", PINS[A7 / "MANIFEST.json"]))
    prefix = verified_rows(A7 / "concise.jsonl", manifest["files"]["concise.jsonl"])
    rows, _, fallback = consume("concise", requests, raw, long_rows[PREFIX:], tokenizer, renderer, TARGET-PREFIX)
    concise = prefix + rows
    if (len(concise) != TARGET or serialize(prefix) != (A7 / "concise.jsonl").read_bytes()
            or any(c[k] != l[k] for c, l in zip(concise, long_rows, strict=True)
                   for k in ("parent_id", "problem", "raw_problem", "gold"))):
        raise ValueError("Concise dataset incomplete, reordered or prefix changed")
    return concise, {"concise_sha256": digest(serialize(concise)), "fallback_rows": len(fallback),
                     "tokens": supervised(concise, tokenizer, renderer, False), "new_usage": usage(raw, prices)}


def prepare(private, out, report):
    """Write a private ordered request bank. Replay prior responses offline, never resubmit them."""
    tokenizer, renderer, cfg = teacher(private)
    candidates, source = inventory(private)
    prices = {k: cfg["prices_per_million"][k] for k in ("prefill", "sample")}
    prior = replay_prefix(candidates, tokenizer, renderer, prices)
    out.mkdir(parents=True, exist_ok=False)
    for stage, folder in (("long", A6), ("concise", A7)):
        with (out / f"{stage}_512.jsonl").open("xb") as f:
            f.write((folder / (stage + ".jsonl")).read_bytes())
    with (out / "sources.jsonl").open("xb") as f:
        f.write(serialize(candidates))
    prompt_sizes = []
    with (out / "long_requests.jsonl").open("xb") as f:
        for i, row in enumerate(candidates[PRIOR_QUESTIONS:], PRIOR_QUESTIONS+1):
            req = prompt("long", i, row, tokenizer, renderer)
            f.write(serialize([req]))
            prompt_sizes.append(len(req["prompt_token_ids"]))
    estimate = sum(Decimal(v["historical_uncached_usd"]) for v in prior.values()) * (TARGET-PREFIX) / PREFIX
    receipt = {
        "protocol": data.PROTOCOL, "mode": "CPU preparation, no API dispatch", "teacher": TEACHER,
        "teacher_revision": cfg["asset"]["revision"], "cookbook_commit": COOKBOOK_COMMIT,
        "renderer": RENDERER, "stop_ids": renderer.get_stop_sequences(), "context": 8192,
        "versions": {k: version(k) for k in ("transformers", "tinker-cookbook", "tinker", "math-verify")},
        "sources": source, "prefix": prior, "target_rows": TARGET, "required_new_pairs": TARGET-PREFIX,
        "first_new_long": parameters("long", PRIOR_QUESTIONS+1, 1), "first_new_concise": parameters("concise", PREFIX+1, 1),
        "new_long_prompts": a6.distribution(prompt_sizes), "concise_template_sha256": a7.TEMPLATE_SHA256,
        "long_selection": "First normal stop with correct final boxed answer and full training length <=2300",
        "concise_selection": "A7 first eligible rewrite, otherwise original long after four failed attempts",
        "fallback_stop_above": 26, "max_wave": 16, "attempt_temperatures": [0.0, 0.7, 0.7, 0.7],
        "private_sha256": {p.name: sha256_file(p) for p in sorted(out.iterdir())},
        "cost": {"historical_prices_per_million": prices, "measured_projection_usd": str(estimate),
                 "projection_times_1_5_usd": str(estimate * Decimal("1.5")), "shared_limit_usd": 240,
                 "admission": "pending review, verified prices and live ledger", "new_calls": 0},
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    write_json(report, receipt)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "out", "report"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    prepare(args.private, args.out, args.report)
