"""Certify the short intervals before a first training call, sampler or evaluation.

A submitted call without a reply is still covered. Empty provider exports are
allowed only in a positively identified pre-call window with no returned work.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal as D

from operations.p012 import a11_addendum15 as old
from operations.p012 import a11_addendum15_receipts as rec
from operations.p012.a11_addendum15 import a, c, check, fingerprint, r

PATCH1 = "227f0f9cd306d8eafa024e358b6e371f90a6ea8d"
APPROVAL1 = dict(
    audit_file="audit/claude/20261227a/VERDICT_ADDENDUM15.json",
    revision="73f855583f3a668203de90290b5014517f5eee9e",
    sha256="89f0667c3658cd005d16ef75fe9ec32b19931ac9f6dfd8b233c848c26eb34126",
)


def approved(plan, revision):
    """Use the execution revision of each individual attempt, including earlier ones."""
    older = plan["patch"] == PATCH1
    if older:
        check(
            plan["run_id"] in rec.FIRST and plan["attempt"] in (1, 2) and plan["approval"] == APPROVAL1,
            "V1 is restricted to three stage 1 recoveries",
        )
    check(
        (older or plan["patch"] == revision)
        and plan["approval"] == rec.review(plan["patch"], plan["approval"]),
        "Unapproved execution",
    )
    return True


def next_sources(prev, i, action, phase, keys):
    if action == "restore" and prev and prev["action"] == "restore":
        rec.validate_number(i)
        check(
            i == prev["attempt"] + 1
            and prev["sampler"] == i - 1
            and phase == "training"
            and 0 <= prev["fit"] < i - 1
            and keys
            and len(set(keys)) == len(keys),
            "Invalid second restore",
        )
        return dict(fit=prev["fit"], sampler=i, sources={k: i for k in keys})
    return rec.next_sources(prev, i, action, phase, keys)


def nonempty(p):
    return p.is_file() and p.stat().st_size > 0


def interval(req, prev, root):
    """Return (operation, panel or training, unique display name), or use Note 2."""
    n = req["run_id"]
    if prev["action"] == "original":
        return None
    check(
        not (root / "RESULT.json").exists() and not (root / "COMPLETE.json").exists(),
        "Terminal result exists",
    )
    tr = root / "training"
    if prev["action"] == "restore" and not (root / "RESTORED.json").exists():
        check(
            not tr.exists()
            and not any(
                (root / k).exists() or (root / (k + ".calls.jsonl")).exists() for k in req["evaluations"]
            ),
            "Work after interrupted load",
        )
        return "load", "training", f"{n}_restore_{prev['attempt']}"
    if prev["action"] in ("new", "retrain") and not (tr / "COMPLETE.json").exists():
        if (tr / "train_loss.jsonl").exists():
            return None
        check(
            not any((tr / k).exists() for k in ("STATE.json", "SAMPLER.json", "USAGE.json"))
            and not any(
                (root / k).exists() or (root / (k + ".calls.jsonl")).exists() for k in req["evaluations"]
            ),
            "Not an empty fit",
        )
        return "fit", "training", n
    keys = list(req["evaluations"])
    for j, key in enumerate(keys):
        src = rec.folder(n, prev["sources"][key]) / key
        if (src / "COMPLETE.json").exists():
            check(
                (src / "scores/MANIFEST.json").is_file(),
                "Cannot repeat a completed panel",
            )
            continue
        check(
            prev["sources"][key] == prev["attempt"]
            and not (src / "scores").exists()
            and not any((root / k).exists() or (root / (k + ".calls.jsonl")).exists() for k in keys[j + 1 :]),
            "Nonsequential panel",
        )
        calls = root / (key + ".calls.jsonl")
        if nonempty(calls) and any("sample" in json.loads(row) for row in calls.read_bytes().splitlines()):
            return None
        check(
            not nonempty(src / "generation/raw.jsonl") and not (src / "USAGE.json").exists(),
            "Lost local sampling log",
        )
        return "panel", key, n + "_" + key
    raise ValueError("All panels completed. Inspect settlement instead.")


def search(api, root, label):
    from tinker.types import SessionSearchRequest

    start = (root / "ATTEMPT.json").stat().st_mtime
    hits = api.search_sessions(SessionSearchRequest(display_name=label, limit=25)).result(timeout=45)
    candidates = [
        s.session_id
        for s in hits.sessions
        if s.display_name == label and s.created_at.timestamp() >= start - 10
    ]
    check(len(hits.sessions) < 25 or candidates, "Truncated session search")
    check(len(candidates) <= 1, "Ambiguous early session")
    return candidates[0] if candidates else None


def export(api, sid):
    """Same TLS allowlist as Note 2. An empty protobuf is valid before the first call."""
    import urllib.parse
    import urllib.request

    url = api.export_session_trace(sid).result(timeout=120)
    u = urllib.parse.urlparse(url)
    check(
        u.scheme == "https"
        and not u.username
        and not u.password
        and u.port in (None, 443)
        and u.hostname
        and u.hostname.endswith(
            (
                ".googleapis.com",
                ".amazonaws.com",
                ".thinkingmachines.ai",
                ".blob.core.windows.net",
                ".r2.cloudflarestorage.com",
            )
        ),
        "Unexpected trace origin",
    )

    class Direct(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    with urllib.request.build_opener(Direct).open(url, timeout=50) as resp:
        data = resp.read(64 * 1024 * 1024 + 1)
    check(len(data) <= 64 * 1024 * 1024, "Oversize session export")
    return data


def early_events(raw):
    from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace

    trace = Trace.FromString(raw)
    check(not any(p.previous_packet_dropped for p in trace.packet), "Incomplete trace")
    if not any(p.HasField("track_event") and p.track_event.type in (1, 2) for p in trace.packet):
        return []
    return rec.trace_events(raw)


def fetch(api, req, prev):
    n = req["run_id"]
    i = prev["attempt"]
    rec.validate_number(i + 1)
    root = rec.folder(n, i)
    snap = rec.local_snapshot(root)
    now = old.ledger.now()
    rec.quiet(snap["last_write_ns"], int(now.timestamp() * 1e9))
    check(not old.exclusion(n).exists() and not (r.OUT / n).exists(), "Existing public outcome")
    mode = interval(req, prev, root)
    if mode is None:
        return rec.fetch(api, req, prev)
    operation, phase, label = mode
    sid = search(api, root, label)
    if sid:
        session = api.get_session(sid).result(timeout=45)
        models = list(session.training_run_ids)
        raw = export(api, sid)
    else:
        models = []
        raw = b""
    origin = None
    if operation == "load":
        saved = c.read(root / "PROOF.json")["provider"]
        origin = rec.checkpoint(api, saved["model"])
        check(origin["artifacts"] == saved["artifacts"], "Training state changed")
    check(snap == rec.local_snapshot(root), "Old attempt progressed")
    return dict(
        early=operation,
        phase=phase,
        observed=now.isoformat(),
        source=snap,
        provider=origin,
        label_sha256=c.digest(label.encode()),
        session_sha256=c.digest(sid.encode()) if sid else None,
        trace_sha256=c.digest(raw),
        models=models,
    ), raw


def verify_early(req, bound, prev, meta, raw, base):
    root = rec.folder(req["run_id"], prev["attempt"])
    op, key, label = interval(req, prev, root)
    snap = rec.local_snapshot(root)
    check(
        meta["early"] == op
        and meta["phase"] == key
        and meta["label_sha256"] == c.digest(label.encode())
        and meta["source"] == snap
        and meta["trace_sha256"] == c.digest(raw),
        "Different pre-call evidence",
    )
    rec.quiet(
        snap["last_write_ns"],
        int(dt.datetime.fromisoformat(meta["observed"]).timestamp() * 1e9),
    )
    ev = early_events(raw)
    models = meta["models"]
    session = meta["session_sha256"]
    check(
        (session is not None or (not raw and not models))
        and len(models) <= 1
        and all(c.digest(m.rsplit(":", 2)[0].encode()) == session for m in models),
        "Wrong pre-call session",
    )
    if op == "panel":
        check(not models and meta["provider"] is None, "Training in a sampling session")
        sampler = rec.sampler_path(req["run_id"], prev)
        folder = root / key
        cfg = folder / "REQUEST.json"
        calls = root / (key + ".calls.jsonl")
        if cfg.exists():
            check(
                c.read(cfg)
                == dict(
                    base,
                    mode="generate",
                    n=1,
                    run_id=label,
                    evaluation=bound["evaluations"][key],
                    sampler_path=sampler,
                ),
                "Wrong pre-call sampler",
            )
        else:
            check(not nonempty(calls) and not ev, "Sampling without request")
        if not nonempty(calls):
            check(not ev, "Provider has unjournaled sampling calls")
            summary = dict(
                submitted=0,
                received=0,
                provider_requests=0,
                missing_charged_at_4096=0,
                tokens=dict(train=0, prefill=0, sample=0),
            )
        else:
            # A request logged before a lost reply retains the full 4,096-token charge.
            check(session is not None, "Unverified sampling session")
            summary = rec.eval_failure(req, root, key, ev)
            check(summary["received"] == 0, "Replies already available")
        return "resample", summary, a.cost(summary["tokens"], r.PRICES)
    kinds = [x[2] for x in ev]
    check(
        all(z[3].get("model_id") in models and z[3].get("base_model") == a.M4 for z in ev),
        "Foreign model request",
    )
    if op == "fit":
        cfg = root / "training/REQUEST.json"
        info = root / "training/SERVER_MODEL_INFO.json"
        check(
            meta["provider"] is None and kinds in ([], ["CreateModelRequest"]),
            "Training contact already billable",
        )
        check(not models or kinds == ["CreateModelRequest"], "Missing training export")
        if info.exists():
            check(models == [c.read(info)["model_id"]], "Pre-call training identity")
        if cfg.exists():
            check(
                c.read(cfg) == dict(base, mode="train", dataset=bound["dataset"], dose=req["dose"]),
                "Wrong fit",
            )
        else:
            check(not ev and not models, "Training without request")
        return (
            "retrain",
            dict(
                forward=0,
                optimizer=0,
                returned=0,
                trace_tokens=0,
                state=False,
                sampler=False,
            ),
            D(0),
        )
    check(
        op == "load"
        and prev["action"] == "restore"
        and kinds
        in (
            [],
            ["CreateModelRequest"],
            ["LoadWeightsRequest"],
            ["CreateModelRequest", "LoadWeightsRequest"],
            ["LoadWeightsRequest", "SaveWeightsForSamplerRequest"],
            [
                "CreateModelRequest",
                "LoadWeightsRequest",
                "SaveWeightsForSamplerRequest",
            ],
        ),
        "A failed load has billable work",
    )
    prior = c.read(root / "PROOF.json")["provider"]
    check(
        meta["provider"]["artifacts"] == prior["artifacts"] and meta["provider"]["model"] == prior["model"],
        "Invalid saved state",
    )
    if (root / "LOADED.json").exists():
        loaded = c.read(root / "LOADED.json")
        check(
            loaded["state"] == prior["artifacts"]["training"]["uri"]
            and models == [loaded["model"]["model_id"]]
            and "LoadWeightsRequest" in kinds,
            "Incorrect previous state load",
        )
    check(not models or kinds, "Missing restore timeline")
    summary = prev["fault"]["summary"]
    check(
        summary["checkpoint_sha256"]["training"] == c.digest(prior["artifacts"]["training"]["uri"].encode()),
        "Incorrect optimizer checkpoint",
    )
    return "restore", summary, D(0)


def audit_fault(req, bound, prev, meta, raw, base):
    if "early" not in meta:
        return rec.audit_fault(req, bound, prev, meta, raw, base)
    action, summary, waste = verify_early(req, bound, prev, meta, raw, base)
    return dict(
        action=action,
        failed_attempt=prev["attempt"],
        phase=meta["phase"],
        discarded_usd=str(waste),
        observed=meta["observed"],
        trace_sha256=c.digest(raw),
        source=meta["source"],
        proof_sha256=fingerprint(meta),
        summary=summary,
        window=meta["early"],
    ), b""
