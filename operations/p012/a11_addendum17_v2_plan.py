"""Second-draw GSM8K only. The owner's narrower scope supersedes the three-run proposal."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal as D

from operations.p012 import a11_addendum17 as v1
from operations.p012.a11_addendum11_pilot_data import Stop as Stop
from operations.p012.a11_addendum11_pilot_data import encode, fingerprint
from operations.p012.a11_addendum17 import (
    a,
    c,
    check,
    g,
    r,
    rel,
    t8,
)
from operations.p012.a11_addendum17 import ledger as ledger
from operations.p012.a11_addendum17 import t6 as t6

BASE = "a391d3410faafde56c0b5f7810f307d813c65c2a"
SCOPE = "e49173d72b8b00334389beba7bedfb60e4baa5cd"
PROPOSAL = "70e0f6104e443f249bde9d6a98ba44a3006ad4ab"
PROTOCOL = "audit/claude/20261229a/P012_AMENDMENT_11_ADDENDUM_17_REVISION_2.md"
PACKET = c.ROOT / "amendment11_addendum17_review_v2"
OUT = c.ROOT / "amendment11_addendum17_results_v2"
HERE = g.HERE / "v2"
OLD = g.OUT / "diagnostics"
VERDICT = "VERDICT_ADDENDUM17_V2.json"
MATH = g.ORDER[0]
ORDER = (g.ORDER[1], g.ORDER[3])
CAP = D(288)
INTERRUPTED = D("2.186505068")
START = g.OPENING + INTERRUPTED
WAVE = 8
INTERVAL = 64
RETRIES = 4
MAX_TOKENS = 4096
STOP = 248046
N = 1319
BUFFER = D("0.05")
LIMIT = D("0.02")
PRICES = {"train": "0.737", "prefill": "0.10", "sample": "0.50"}
# The longest measured training batch is 3,258 input tokens. A wave can
# contain any eight outstanding questions, each with at most 223 prompt tokens.
MAX_WAVE = a.cost(dict(train=0, prefill=WAVE * 223, sample=WAVE * MAX_TOKENS), PRICES)
WIDTH_SHA = "d64f625a6cf4e588ed8fe3c981995cb80a3f1d6afd41e93842f8c1fc362be855"
ORDER_SHA = "8580030dfb8b36b429979f45b0c5f5d5f699fd09bc15803e9db9d531760d0a68"
STOP_SHA = "77df602a27e88bff812013acfcfb0b6f165bb55eac900a76e345b0c708145e95"
PREFIX_SHA = "72a2486c29443a94f4f323c926c0dac4e592cfbff798e9368b2d8209571d420c"
EVIDENCE = [
    OLD / k
    for k in (
        "MATH_R_STOP_20261229.json",
        "MATH_R_862.jsonl",
        "MATH_R_PASSES.json",
        "MATH_R_PREFIX.md",
    )
]


def request(n):
    check(
        n in ORDER and g.job(n)["task"] == "gsm8k", "Only the two approved GSM8K jobs"
    )
    req = g.template(n)
    check(
        req["model"] == a.M4
        and req["cell"] == ("R" if n == ORDER[0] else "L")
        and req["seed"] == 17
        and req["draw"] == 20261203
        and req["dataset_sha256"] == g.TRAIN["gsm8k"]
        and req["learning_rate"] == g.RATE[req["cell"]]
        and r.PRICES == PRICES
        and D(req["forecast_usd"]) == a.cost(req["forecast_tokens"], PRICES),
        "Unregistered recipe",
    )
    req["evaluations"]["greedy"]["concurrency"] = WAVE
    req.update(
        protocol=PROPOSAL,
        owner_scope=SCOPE,
        original_registration=BASE,
        reserve_usd=str(D(req["forecast_usd"]) + MAX_WAVE),
        inflight_usd=str(MAX_WAVE),
        recovery_interval=INTERVAL,
        recoveries=RETRIES,
    )
    return req


def forecast():
    return sum(D(request(n)["forecast_usd"]) for n in ORDER)


def owner_rules():
    return dict(
        authorized_scope=SCOPE,
        proposal=t8.v1.audit_source(PROPOSAL, PROTOCOL),
        original_registration=BASE,
        order=list(ORDER),
        excluded=["both MATH endpoints", "9B", "other models, rates, seeds and draws"],
        initial_settled_usd=str(g.OPENING),
        interrupted_math_usd=str(INTERRUPTED),
        after_interruption_usd=str(START),
        cap_usd=str(CAP),
        prices_per_million=PRICES,
        forecast_usd=str(forecast()),
        cumulative_forecast_usd=str(START + forecast()),
        inflight_usd=str(MAX_WAVE),
        concurrency=WAVE,
        max_prompt_tokens=223,
        max_batch_tokens=3258,
        reserve="Forecast plus one maximum wave. Cover any additional exposure before submission.",
        balance="Fresh portal reading before each job. Require both forecasts plus more than USD 0.05 before starting R. No future storage hold.",
        deadline_exclusive=a.DEADLINE.isoformat(),
        serial=True,
        published_R_before_L=True,
        checkpoint=dict(
            every_updates=64,
            keep=2,
            optimizer=True,
            recoveries=4,
            ttl_days=7,
            final_ttl_days=60,
            overlap_mae_stop_above=str(LIMIT),
        ),
        interruptions="Charge every attempted batch. Unanswered samples cost their prompt plus 4096 tokens. Retry only missing seeds.",
        trace="Remove only IN-FLIGHT markers with all annotations identical to a uniquely identified ordinary request. Verify the remaining trace.",
        inference=dict(
            test_questions=N,
            seed=17,
            draw=g.DRAW,
            validation=False,
            bootstrap=10000,
            bootstrap_seed=20261217,
            weights=[0.25, 0.25, 0.5],
            contrast="L minus R",
            threshold_pp=3,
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
        check(bool(commit), "Awaiting review of revision 2")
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


@dataclass
class Layout:
    req: dict
    batches: list
    prompts: list

    @property
    def total(self):
        return len(self.batches)

    def lr(self, step):
        check(1 <= step <= self.total, "Rate outside schedule")
        return a.old.cosine_lr(self.req["learning_rate"], step - 1, self.total)


def layout(n, raw=None, order_raw=None):
    req = request(n)
    raw = (PACKET / "WIDTHS.json").read_bytes() if raw is None else raw
    check(c.digest(raw) == WIDTH_SHA, "Unexpected row widths")
    data = json.loads(raw)
    widths, prompts = data["training"], data["prompts"]
    check(
        c.digest(rel.encode(widths)) == g.LENGTHS["gsm8k"]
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
        and max(z[1] for z in batches) <= 3258
        and sum(z[1] for z in batches) == req["forecast_tokens"]["train"]
        and a.cost(dict(train=3258, prefill=0, sample=0), PRICES) <= MAX_WAVE,
        "Unexpected training dose",
    )
    return Layout(req, batches, prompts)


def clean_trace(events):
    """Keep duplicate ordinary spans so normal trace checks can reject them."""
    normals = {}
    tag = " [IN-FLIGHT]"
    for event in events:
        if not event[2].endswith(tag):
            normals.setdefault(event[3]["request_id"], []).append(event)
    retained = []
    for event in events:
        if event[2].endswith(tag):
            same = [
                z
                for z in normals.get(event[3]["request_id"], [])
                if z[2] == event[2][: -len(tag)] and encode(z[3]) == encode(event[3])
            ]
            check(
                event[3]["request_id"] and len(same) == 1, "Unmatched IN-FLIGHT marker"
            )
        else:
            retained.append(event)
    return retained, len(events) - len(retained)


def math_source():
    """Replay the two immutable service exports. Return no private ids or URLs."""
    c.anchored(SCOPE, EVIDENCE)
    check(
        a.sha256_file(EVIDENCE[0]) == STOP_SHA
        and a.sha256_file(EVIDENCE[1]) == PREFIX_SHA,
        "Math prefix changed",
    )
    z = c.read(EVIDENCE[0])
    root = a.RUNS / MATH
    snap = t8.rec.local_snapshot(root)
    check(
        z["attempt_tree_sha256"] == snap["tree_sha256"]
        and z["run_id"] == MATH
        and z["estimated_training_usd"] == str(INTERRUPTED),
        "Different interrupted attempt",
    )
    req = g.template(MATH)
    first = g.baseline()
    q = g.HERE / "incident1"
    with v1.registered():
        req, gate = g.resolve(MATH, first, BASE)
        bound = g.binding(req)
        check(
            t8.v1.current(MATH) == 0 and not (g.OUT / MATH).exists(),
            "Unexpected MATH retry",
        )
        prev = t8.v2.plan_at(req, gate, 0)
        cfg = c.read(root / "training/REQUEST.json")
        check(
            cfg
            == dict(
                t8.old.base_request(bound, gate),
                mode="train",
                dataset=bound["dataset"],
                dose=req["dose"],
            ),
            "MATH request differs",
        )
        batches = t8.rec.input_batches(req, bound, root / "training")
        logs = a.t.jsonl(root / "training/train_loss.jsonl")
        t8.rec.check_rows(logs, batches, req["learning_rate"])
        for name in ("20261229T144852Z", "20261229T145038Z"):
            folder = q / name
            raw = (folder / "trace.bin").read_bytes()
            meta = c.read(folder / "proof.json")
            service = meta["provider"]
            model = service["model"]
            check(
                meta["source"] == snap
                and meta["phase"] == "training"
                and meta["trace_sha256"]
                == c.digest(raw)
                == z["provider"]["trace_sha256"]
                and model
                == c.read(root / "training/SERVER_MODEL_INFO.json")["model_id"]
                and meta["session_sha256"] == c.digest(model.rsplit(":", 2)[0].encode())
                and service["artifacts"] == {},
                "MATH provenance changed",
            )
            events, removed = clean_trace(t8.rec.trace_events(raw))
            result = t8.rec.compare_trace(
                events, model, batches, len(logs), False, False
            )
            check(
                removed == 1
                and result == z["provider"]["ordinary_spans_diagnostic_only"]
                and result["trace_tokens"] == 2966764
                and len(logs) == 862,
                "Unexpected MATH usage",
            )
    public = a.t.jsonl(EVIDENCE[1])
    check(
        len(public) == 862
        and all(
            row
            == dict(
                step=j + 1,
                loss=x["loss"],
                learning_rate=x["learning_rate"],
                input_tokens=batches[j][1],
                target_tokens=int(x["target_tokens"]),
            )
            for j, (row, x) in enumerate(zip(public, logs, strict=True))
        ),
        "Training prefix changed",
    )
    check(
        a.cost(dict(train=result["trace_tokens"], prefill=0, sample=0), PRICES)
        == INTERRUPTED,
        "Unexpected charge",
    )
    return prev


def math_record():
    return dict(
        run_id=MATH,
        input_tokens=2966764,
        updates=862,
        marker_count=1,
        training_usd=str(INTERRUPTED),
        settled_after_usd=str(START),
        incident_sha256=STOP_SHA,
        prefix_sha256=PREFIX_SHA,
        score=None,
        disposition="discontinued",
    )


def gate(req, rev, proof):
    check(req == request(req["run_id"]), "Request changed")
    return dict(
        run_id=req["run_id"],
        release=c.full(rev),
        review=proof,
        scope=SCOPE,
        request_sha256=fingerprint(req),
        interruption=math_record(),
        cap_usd=str(CAP),
    )
