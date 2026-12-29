"""Third GSM8K draw. Only the two authorized seed-17 requests can be admitted."""

from __future__ import annotations

import datetime as dt
import json
import re
from decimal import Decimal as D

from operations.p012 import a11_addendum17_v2 as previous
from operations.p012.a11_addendum17_v2_plan import BUFFER as BUFFER
from operations.p012.a11_addendum17_v2_plan import CAP as CAP
from operations.p012.a11_addendum17_v2_plan import INTERVAL as INTERVAL
from operations.p012.a11_addendum17_v2_plan import MAX_TOKENS as MAX_TOKENS
from operations.p012.a11_addendum17_v2_plan import MAX_WAVE as MAX_WAVE
from operations.p012.a11_addendum17_v2_plan import (
    ORDER_SHA,
    PRICES,
    Layout,
    N,
    a,
    c,
    check,
    fingerprint,
    g,
    ledger,
    rel,
    t8,
)
from operations.p012.a11_addendum17_v2_plan import RETRIES as RETRIES
from operations.p012.a11_addendum17_v2_plan import STOP as STOP
from operations.p012.a11_addendum17_v2_plan import WAVE as WAVE
from operations.p012.a11_addendum17_v2_plan import Stop as Stop
from operations.p012.a11_addendum17_v2_plan import clean_trace as clean_trace
from operations.p012.a11_addendum17_v2_plan import encode as encode
from operations.p012.a11_addendum17_v2_plan import t6 as t6

BASE = "ce9657f8c3f2ddad0c5d09c36b06a9e37c0be0d2"
SECOND = "6ff4887bc2405b3765ee17abc9ba64cfd5afe222"
PROPOSAL = "33c3a43cd639504b09eed56998895601bebee087"
PROTOCOL = "audit/claude/20261229g/P012_AMENDMENT_11_ADDENDUM_18.md"
ACCEPT_FILE = "audit/claude/20261229g/VERDICT_A17_V2_RESULTS.json"
VERDICT = "VERDICT_ADDENDUM18.json"
PACKET = c.ROOT / "amendment11_addendum18_review_v1"
OUT = c.ROOT / "amendment11_addendum18_results_v1"
HERE = ledger.ROOT / "a18"
DRAW = 20261204
ORDER = tuple(f"a11_18_t8_4b_gsm8k_{arm}_d{DRAW}_s17" for arm in "rl")
START = D("285.482324823")
R_START_LIMIT = dt.datetime(2027, 1, 3, 12, tzinfo=ledger.PST)
TRAIN = "baf09b74d05cd0db68c2eca5691ae47e9ac4d19b16ca460f5bd91907bfe57e9e"
INPUTS = 128004
LENGTHS = "5858bbd7431f4d324d0c7905aa705f2d6a643522ae8bb4c9148b9746b1c2586a"
WIDTH_SHA = "f269e09768226311028f78d9bbe573691b2467e4faeb9e94c905b75f1bd37a1d"
PEAK = 2653
old = previous.p
EVIDENCE = [old.OUT / "analysis/ANALYSIS.json"] + [
    old.OUT / n / key
    for n in old.ORDER
    for key in (
        "REQUEST.json",
        "RESULT.json",
        "GATE.json",
        "TRAIN.jsonl",
        "greedy.jsonl",
        "RECOVERY.json",
    )
]


def data():
    check(a.sha256_file(a.c1.DATA) == a.c1.DATA_SHA, "Changed C1 registration")
    source = c.read(a.c1.DATA)["tasks"]["gsm8k"]["draws"][str(DRAW)]["files"][
        "p512_k1.jsonl"
    ]
    check(
        source["sha256"] == TRAIN and source["rows"] == source["parents"] == 512,
        "Wrong draw",
    )
    return dict(
        g.data()["gsm8k"],
        draw=DRAW,
        relative_to_c1_data=f"gsm8k/{DRAW}/p512_k1.jsonl",
        train_sha256=TRAIN,
        train_bytes=source["bytes"],
        input_tokens_per_pass=INPUTS,
        lengths_sha256=LENGTHS,
        parents_shared_with_first_draw=45,
        parents_shared_with_second_draw=30,
    )


def request(n):
    check(n in ORDER, "Only R then L on GSM8K draw 20261204")
    idx = ORDER.index(n)
    req = old.request(old.ORDER[idx])
    tokens = dict(req["forecast_tokens"], train=INPUTS * req["dose"]["epochs"])
    cost = a.cost(tokens, PRICES)
    req.update(
        run_id=n,
        draw=DRAW,
        dataset_sha256=TRAIN,
        protocol=PROPOSAL,
        owner_scope=PROPOSAL,
        original_registration=BASE,
        forecast_tokens=tokens,
        forecast_usd=str(cost),
        reserve_usd=str(cost + MAX_WAVE),
    )
    return req


def binding(req):
    """Keep the prior renderer, asset and prompts. Verify the new C1 draw and its overlap."""
    n = req["run_id"]
    check(req == request(n), "Changed request")
    ref = old.ORDER[ORDER.index(n)]
    bound = g.binding(g.template(ref))
    old_rows = a.old.read_rows(bound["dataset"])
    first_rows = a.old.read_rows(a.binding(old.r.parent(g.job(ref)))["dataset"])
    manifest = data()
    path = a.t.PRIVATE / "a11/addendum9/data" / manifest["relative_to_c1_data"]
    spec = dict(path=str(path), sha256=TRAIN)
    rows = a.old.read_rows(spec)
    parents = {x["parent_id"] for x in rows}
    check(
        not path.is_symlink()
        and len(rows) == len(parents) == 512
        and all(x["task"] == "gsm8k" for x in rows)
        and len(parents & {x["parent_id"] for x in old_rows})
        == manifest["parents_shared_with_second_draw"]
        and len(parents & {x["parent_id"] for x in first_rows})
        == manifest["parents_shared_with_first_draw"]
        and bound["evaluations"]["greedy"]["sha256"] == manifest["test_sha256"],
        "Changed parents or test inputs",
    )
    bound.update(
        job=dict(bound["job"], run_id=n),
        dataset=spec,
        forecast_tokens=req["forecast_tokens"].copy(),
    )
    return bound


def opening():
    results = {n: c.read(old.OUT / n / "RESULT.json") for n in old.ORDER}
    costs = {n: result["total_with_interruptions_usd"] for n, result in results.items()}
    check(
        old.START + sum(map(D, costs.values())) == START
        and D(results[old.ORDER[1]]["accounting"]["settled_after_usd"]) == START
        and all(
            results[n]["gate"]["release"] == BASE
            and results[n]["run_id"] == n
            and results[n]["accounting"]["upper_usd"] == costs[n]
            for n in old.ORDER
        ),
        "Wrong prior costs",
    )
    return dict(
        interrupted_math=old.math_record(),
        second_draw=SECOND,
        second_draw_acceptance=dict(
            revision=PROPOSAL,
            audit_file=ACCEPT_FILE,
            sha256="a842e5a594916293e2602c5d304e95715849e6c0cb804fa0c3e0fd710574b88c",
        ),
        charges_usd=costs,
        prior_results={n: fingerprint(x) for n, x in results.items()},
        settled_usd=str(START),
        held_usd="0",
    )


def verify_previous():
    previous.verify(BASE)
    check(
        t8.v1.audit_source(PROPOSAL, ACCEPT_FILE)
        == opening()["second_draw_acceptance"],
        "Wrong prior verdict",
    )
    c.anchored(SECOND, EVIDENCE)
    c.check_verdict(
        json.loads(c.git("cat-file", "blob", PROPOSAL + ":" + ACCEPT_FILE)), SECOND
    )
    receipts = {n: c.read(old.OUT / n / "RESULT.json") for n in old.ORDER}
    for n, result in receipts.items():
        check(
            c.read(old.OUT / n / "REQUEST.json") == old.request(n)
            and all(
                a.sha256_file(old.OUT / n / k) == sha
                for k, sha in result["files_sha256"].items()
            ),
            "Changed second draw",
        )
    check(
        previous.analysis.compare(old.OUT, receipts) == c.read(EVIDENCE[0]),
        "Second draw replay differs",
    )
    return opening()


def forecast():
    return sum(D(request(n)["forecast_usd"]) for n in ORDER)


def owner_rules():
    inherited = old.owner_rules()
    return dict(
        **{
            k: inherited[k]
            for k in (
                "cap_usd",
                "prices_per_million",
                "inflight_usd",
                "concurrency",
                "max_prompt_tokens",
                "reserve",
                "deadline_exclusive",
                "serial",
                "published_R_before_L",
                "checkpoint",
                "interruptions",
                "trace",
            )
        },
        proposal=t8.v1.audit_source(PROPOSAL, PROTOCOL),
        approved_prior_runner=BASE,
        order=list(ORDER),
        excluded="All other jobs. No more draws, seeds or rates for this comparison.",
        initial_settled_usd=str(START),
        forecast_usd=str(forecast()),
        cumulative_forecast_usd=str(START + forecast()),
        max_batch_tokens=PEAK,
        first_R_start_no_later_than=R_START_LIMIT.isoformat(),
        balance=inherited["balance"],
        resume="Keep the original credit and cumulative ceilings. Fresh credit must cover the outstanding part of this run's hold plus the full L hold while running R. Count journaled exposure once.",
        inference=dict(
            inherited["inference"],
            draw=DRAW,
            weights=[1 / 6, 1 / 6, 1 / 3, 1 / 3],
            weight_numerators=[1, 1, 2, 2],
            weight_denominator=6,
            primary="Equal mean of three paired draws",
            added_after_second_draw=True,
            equivalence="95% interval strictly inside +/-3 pp",
            clear="Absolute gap at least 3 pp, interval excludes zero, same nonzero sign across draws.",
        ),
    )


def review(rev, record=None):
    c.full(rev)
    if record is None:
        commit = (
            c.git(
                "log", "-1", "--format=%H", c.AUDIT, "--", "audit/claude/*/" + VERDICT
            )
            .decode()
            .strip()
        )
        check(bool(commit), "Awaiting review of Addendum 18")
        names = (
            c.git(
                "diff-tree",
                "--root",
                "--no-commit-id",
                "--no-renames",
                "--name-only",
                "-r",
                c.full(commit),
            )
            .decode()
            .splitlines()
        )
        matches = [p for p in names if p.endswith("/" + VERDICT)]
        check(len(matches) == 1, "Ambiguous latest verdict")
        path = matches[0]
        check(
            c.git("cat-file", "blob", c.AUDIT + ":" + path)
            == c.git("cat-file", "blob", commit + ":" + path),
            "Verdict withdrawn",
        )
    else:
        commit, path = record["revision"], record["audit_file"]
    check(
        re.fullmatch("audit/claude/[0-9a-z]+/" + re.escape(VERDICT), path),
        "Wrong review file",
    )
    proof = c.source(commit, path)
    proof["audit_file"] = proof.pop("path")
    check(record is None or record == proof, "Review changed")
    validate_verdict(json.loads(c.git("cat-file", "blob", commit + ":" + path)), rev)
    return proof


def validate_verdict(obj, rev):
    c.check_verdict(obj, rev)
    check(
        obj.get("packet", PACKET.name) == PACKET.name
        and not any(
            obj.get(k)
            for k in (
                "blocking_issues",
                "required_changes",
                "must_fix",
                "requires_owner_approval",
                "hold",
                "test_only",
                "conditional",
                "preconditions",
            )
        ),
        "Additional approval required",
    )


def layout(n, raw=None, order_raw=None):
    req = request(n)
    raw = (PACKET / "WIDTHS.json").read_bytes() if raw is None else raw
    check(c.digest(raw) == WIDTH_SHA, "Unexpected row widths")
    data = json.loads(raw)
    widths, prompts = data["training"], data["prompts"]
    check(
        c.digest(rel.encode(widths)) == LENGTHS
        and len(widths) == 512
        and len(prompts) == N
        and max(prompts) == 223
        and min(prompts) > 0
        and sum(prompts) == req["forecast_tokens"]["prefill"] == 126917,
        "Wrong inputs",
    )
    order_raw = (PACKET / "ORDER.json").read_bytes() if order_raw is None else order_raw
    order = json.loads(order_raw)
    check(
        c.digest(order_raw) == ORDER_SHA
        and len(order) == 16
        and all(sorted(row) == list(range(512)) for row in order),
        "Shuffle changed",
    )
    batches = []
    for epoch in order[: req["dose"]["epochs"]]:
        for i in range(0, 512, 8):
            ids = epoch[i : i + 8]
            batches.append(
                (ids, sum(widths[j][0] for j in ids), sum(widths[j][2] for j in ids))
            )
    check(
        len(batches) == req["dose"]["expected_updates"]
        and max(z[1] for z in batches) <= PEAK
        and sum(z[1] for z in batches) == req["forecast_tokens"]["train"]
        and a.cost(dict(train=PEAK, prefill=0, sample=0), PRICES) <= MAX_WAVE,
        "Unexpected training dose",
    )
    return Layout(req, batches, prompts)


def gate(req, rev, proof):
    check(req == request(req["run_id"]), "Request changed")
    return dict(
        run_id=req["run_id"],
        release=c.full(rev),
        review=proof,
        scope=PROPOSAL,
        request_sha256=fingerprint(req),
        prior_results=SECOND,
        opening_usd=str(START),
        cap_usd=str(CAP),
    )
