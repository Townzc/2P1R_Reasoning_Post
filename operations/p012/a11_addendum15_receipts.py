"""Read-only traces for T8. The private originals never enter the review tree."""

from __future__ import annotations

import datetime as dt
import math
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from decimal import Decimal as D

from operations.p012 import a11_addendum15 as old
from operations.p012.a11_addendum15 import a, c, check, fingerprint, r, rel

QUIET = 20 * 60
MAX_RECOVERIES = 2
HERE = old.ledger.ROOT / "a15"
BASE = "dae1966348eded0da90ebbe424825b29b53349a9"
INCIDENT = "c25acfd6b71768770d5641767c517dd42c94135e"
NOTE = "ac3f7163fb0c813bd08819df817bbe4e142ffed9"
NOTE_FILE = "audit/claude/20261226n/ADDENDUM_15_NOTE_2.md"
DIAG = r.OUT / "diagnostics"
PLAN_COST = "audit/claude/20261226i/PLAN_COST.json"
ORDER = tuple(r.plan())
FIRST = ORDER[:4]
PUBLIC_TRAIN_KEYS = ("step", "row_indices", "target_tokens", "learning_rate", "loss")


def validate_number(attempt):
    check(type(attempt) is int and 0 <= attempt <= MAX_RECOVERIES, "Stop after two recoveries")


def folder(name, attempt):
    r.job(name)
    validate_number(attempt)
    return a.RUNS / (name if attempt == 0 else f"{name}_recovery{attempt}")


def save(path, obj):
    check(not any(p.is_symlink() for p in (path, *path.parents)), "Linked private evidence")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("xb") as f:
        f.write(rel.encode(obj))


def files(root):
    check(root.is_dir() and not any(p.is_symlink() for p in (root, *root.parents)), "Invalid evidence root")
    paths = sorted(root.rglob("*"))
    check(not any(p.is_symlink() for p in paths), "Linked private evidence")
    return {str(p.relative_to(root)): p for p in paths if p.is_file()}


def local_snapshot(root):
    paths = files(root)
    check(paths and "COMPLETE.json" not in paths and "RESULT.json" not in paths, "Job ended or absent")
    return dict(
        tree_sha256=fingerprint({k: a.sha256_file(v) for k, v in paths.items()}),
        last_write_ns=max(f.stat().st_mtime_ns for f in paths.values()),
    )


def quiet(last_ns, observed_ns):
    check(observed_ns - last_ns >= QUIET * 10**9, "Less than 20 minutes without progress")


def trace_events(raw):
    from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace

    active = defaultdict(list)
    records = []
    for pkt in Trace.FromString(raw).packet:
        check(not pkt.previous_packet_dropped, "Lost trace packets")
        if not pkt.HasField("track_event"):
            continue
        ev = pkt.track_event
        if ev.type == 1:
            active[ev.track_uuid].append(pkt)
        elif ev.type == 2:
            check(active[ev.track_uuid], "Unmatched request end")
            start = active[ev.track_uuid].pop()
            check(start.timestamp <= pkt.timestamp, "Inverted request span")
            ev = start.track_event
            args = {
                x.name: getattr(x, x.WhichOneof("value"))
                for x in ev.debug_annotations
                if x.WhichOneof("value")
            }
            if "request_id" in args:
                records.append((start.timestamp, pkt.timestamp, ev.name, args))
    check(records and not any(active.values()), "Request still active or no closed requests")
    return sorted(records, key=lambda row: row[0])


def input_batches(req, bound, folder):
    """Re-render every input with the locked T4 loader. No service client is created."""
    config = c.read(folder / "REQUEST.json")
    check(
        config["dataset"] == bound["dataset"]
        and config["mode"] == "train"
        and all(
            config[k] == req[k]
            for k in ("run_id", "model", "rank", "cell", "seed", "learning_rate", "dose")
        ),
        "Wrong source training",
    )
    check(c.read(folder / "VERSIONS.json") == a.t.VERSIONS, "Version mismatch")
    tokenizer, renderer = a.old.load_renderer(dict(config, learning_rate=a.ORIGINAL[a.M4]))
    rows = a.old.read_rows(config["dataset"])
    render = []
    lengths = []
    for row in rows:
        datum, detail = a.old.rendered_datum(row, tokenizer, renderer)
        render.append(detail)
        lengths.append(datum.model_input.length)
        check(lengths[-1] == detail["prompt_tokens"] + detail["target_tokens"] - 1, "Shifted width changed")
    check(
        a.old.render_samples(rows, render, False) == c.read(folder / "RENDER_SAMPLES.json"),
        "Rendering differs",
    )
    dose = req["dose"]
    order = [
        idx for epoch in range(dose["epochs"]) for idx in a.old.epoch_order(len(rows), req["seed"], epoch)
    ]
    check(
        len(rows) == dose["distinct_rows"]
        and len(order) == dose["expected_updates"] * 8
        and c.read(folder / "ROW_ORDER.json") == order,
        "Training order differs",
    )
    batches = []
    for i in range(0, len(order), 8):
        group = order[i : i + 8]
        batches.append(
            (group, sum(lengths[x] for x in group), sum(render[x]["target_tokens"] for x in group))
        )
    check(sum(v for _, v, _ in batches) == req["forecast_tokens"]["train"], "Training width differs")
    return batches


def check_rows(rows, batches, rate):
    check(len(rows) <= len(batches), "Excess local steps")
    for i, z in enumerate(rows):
        group, _, count = batches[i]
        check(
            z["step"] == i + 1
            and z["row_indices"] == group
            and z["target_tokens"] == count
            and count > 0
            and z["learning_rate"] == a.old.cosine_lr(rate, i, len(batches))
            and math.isfinite(z["loss"])
            and z["loss"] >= 0,
            "Unregistered training row",
        )


def encode_rows(rows):
    return b"".join(rel.pub.ev.encode({k: row[k] for k in PUBLIC_TRAIN_KEYS}) for row in rows)


def compare_trace(events, model, batches, returned, has_state, has_sampler=False):
    """One forward/backward plus one optimizer per step, then a single final save."""
    kinds = [z[2] for z in events]
    ids = [z[3]["request_id"] for z in events]
    check(
        len(set(ids)) == len(ids)
        and all(ids)
        and all(row[3]["model_id"] == model and row[3]["base_model"] == a.M4 for row in events),
        "Trace identity mismatch",
    )
    check(kinds[0] == "CreateModelRequest", "Missing model creation")
    total = len(batches)
    fw = kinds.count("FwdBwdRequest")
    opt = kinds.count("OptimStepRequest")
    check(
        0 <= returned <= opt <= fw <= min(total, returned + 1) and fw - opt <= 1,
        "Missing or excess requests",
    )
    expected = ["CreateModelRequest"] + ["FwdBwdRequest", "OptimStepRequest"] * opt
    if fw > opt:
        expected.append("FwdBwdRequest")
    if has_state:
        expected.append("SaveWeightsRequest")
    if has_sampler:
        expected.append("SaveWeightsForSamplerRequest")
    check(kinds == expected, "Unexpected request sequence")
    # Model creation can overlap the queued first pair. Later steps wait for both prior replies.
    ends = events[0][0]
    for i in range(fw):
        start, end, _, args = events[1 + i * 2]
        check(start >= ends and args["token_count"] == batches[i][1], "Forward order or width differs")
        ends = end
        if i < opt:
            _, finish, _, _ = events[2 + i * 2]
            ends = max(end, finish)
    if has_state:
        check(
            returned == opt == fw == total and events[2 * opt + 1][0] >= ends,
            "Save before last optimizer or missing rows",
        )
    if has_sampler:
        check(has_state and events[-1][0] >= events[-2][1], "Sampler before state")
    check(has_state or not has_sampler, "No final state")
    return dict(
        forward=fw,
        optimizer=opt,
        returned=returned,
        trace_tokens=sum(z[1] for z in batches[:fw]),
        save_after_optimizer=bool(has_state),
        state=has_state,
        sampler=has_sampler,
        widths_sha256=fingerprint([z[1] for z in batches[:fw]]),
    )


def session_bytes(api, session):
    """Use the SDK's temporary URL in memory only."""
    url = api.export_session_trace(session).result(timeout=120)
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

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    with urllib.request.build_opener(NoRedirect).open(url, timeout=50) as resp:
        raw = resp.read(64 * 1024 * 1024 + 1)
    check(0 < len(raw) <= 64 * 1024 * 1024, "Trace length invalid")
    return raw


def checkpoint(api, model):
    run = api.get_training_run(model).result(timeout=45)
    check(
        run.training_run_id == model
        and not run.corrupted
        and run.base_model == a.M4
        and run.is_lora
        and run.lora_rank == 32,
        "Wrong or corrupted training run",
    )
    out = {}
    for cp in api.list_checkpoints(model).result(timeout=45).checkpoints:
        kind = cp.checkpoint_type
        check(
            kind in ("training", "sampler") and kind not in out and not cp.public and cp.size_bytes > 0,
            "Ambiguous checkpoint",
        )
        key = "weights" if kind == "training" else "sampler_weights"
        check(cp.tinker_path == f"tinker://{model}/{key}/final", "Final state identity mismatch")
        info = api.get_weights_info_by_tinker_path(cp.tinker_path).result(timeout=45)
        check(
            info.base_model == a.M4
            and info.is_lora
            and info.lora_rank == 32
            and info.train_attn
            and info.train_mlp
            and info.train_unembed,
            "Unexpected checkpoint configuration",
        )
        if kind == "training":
            check(type(info.optimizer_config).__name__ == "AdamOptimizerConfig", "Expected Adam state")
        out[kind] = dict(uri=cp.tinker_path, size=cp.size_bytes, created=cp.time.isoformat())
    return dict(artifacts=out, model=model, last_request=run.last_request_time.isoformat())


def check_sampling(events, calls, returned):
    """Some provider requests have multiple trace spans. A local submission counts once."""
    ids = {}
    for _, _, label, args in events:
        check(label.startswith("sample ") and args["max_tokens"] == 4096, "Wrong sampling trace")
        key = args["request_id"]
        check(key and 0 < args["prompt_length"] <= 4096, "Bad sampling request")
        ids.setdefault(key, args["prompt_length"])
    check(0 <= len(returned) <= len(ids) <= len(calls) and len(calls) > 0, "Sample request count differs")
    check(Counter(ids.values()) <= Counter(calls.values()), "Provider prompt counts differ")
    check(
        set(returned) <= set(calls) and all(0 <= n <= 4096 for n in returned.values()),
        "Invalid sample receipts",
    )
    amount = dict(
        train=0,
        prefill=sum(calls.values()),
        sample=sum(returned.values()) + 4096 * (len(calls) - len(returned)),
    )
    return dict(
        tokens=amount,
        submitted=len(calls),
        provider_requests=len(ids),
        received=len(returned),
        missing_charged_at_4096=len(calls) - len(returned),
    )


def eval_failure(req, root, key, events):
    folder = root / key
    events_file = root / (key + ".calls.jsonl")
    check(
        not (folder / "scores").exists() and not (folder / "COMPLETE.json").exists(),
        "Completed or scored evaluation must not be repeated",
    )
    max_rows = r.N[req["task"]] if key == "greedy" else 500
    calls = {}
    returned = {}
    if not events_file.is_file():
        # An original stage 1 client can resume on its own and only then lose its evaluation.
        check(
            not (root / "ATTEMPT.json").exists() and req["run_id"] in FIRST,
            "Patched attempt missing its submission journal",
        )
        by_id = {}
        for _, _, _, attrs in events:
            by_id.setdefault(attrs["request_id"], attrs["prompt_length"])
        check(len(by_id) <= max_rows, "Too many provider calls")
        pending = Counter(by_id.values())
        raw = folder / "generation/raw.jsonl"
        if raw.exists():
            for i, line in enumerate(a.t.jsonl(raw)):
                length = len(line["prompt_token_ids"])
                check(
                    pending[length] > 0 and line["sampling_seed"] == req["seed"] + i,
                    "Missing provider request for a retained response",
                )
                calls[i] = length
                returned[i] = len(line["token_ids"])
                pending[length] -= 1
        for length in pending.elements():
            calls[len(calls)] = length
        return check_sampling(events, calls, returned)
    for x in a.t.jsonl(events_file):
        seed = x["seed"]
        check(req["seed"] <= seed < req["seed"] + max_rows, "Out-of-range evaluation seed")
        if "prefill" in x:
            check(seed not in calls and 0 < x["prefill"] <= 4096, "Invalid submitted call")
            calls[seed] = x["prefill"]
        else:
            check(seed in calls and seed not in returned, "Unmatched response")
            returned[seed] = x["sample"]
    raw = folder / "generation/raw.jsonl"
    if raw.exists():
        for i, x in enumerate(a.t.jsonl(raw)):
            seed = req["seed"] + i
            check(
                x["sampling_seed"] == seed
                and len(x["token_ids"]) == returned[seed]
                and len(x["prompt_token_ids"]) == calls[seed],
                "Partial evaluation journal differs",
            )
    return check_sampling(events, calls, returned)


def step_source(name, plan):
    return folder(name, plan["fit"]) / "training"


def sampler_path(name, plan):
    if plan["sampler"] == plan["fit"]:
        return c.read(step_source(name, plan) / "SAMPLER.json")["path"]
    return c.read(folder(name, plan["sampler"]) / "RESTORED.json")["sampler"]


def next_sources(previous, i, action, phase, keys):
    validate_number(i)
    check(keys and len(keys) == len(set(keys)), "Empty or duplicate evaluations")
    if i == 0:
        check(action == "new" and previous is None, "Invalid initial action")
        return dict(fit=0, sampler=0, sources={k: 0 for k in keys})
    check(previous["attempt"] + 1 == i, "Attempt sequence changed")
    if action == "resample":
        check(phase in keys and previous["sources"][phase] == i - 1, "Wrong interrupted endpoint")
        return dict(
            fit=previous["fit"],
            sampler=previous["sampler"],
            sources={k: previous["sources"][k] if keys.index(k) < keys.index(phase) else i for k in keys},
        )
    check(
        action in ("restore", "retrain") and phase == "training" and previous["fit"] == i - 1,
        "Cannot restart an earlier fit",
    )
    return dict(fit=previous["fit"] if action == "restore" else i, sampler=i, sources={k: i for k in keys})


def phase_at(root, plan, req):
    """A completed panel preceding a failed one must already have its score manifest."""
    check(
        not (root / "RESULT.json").exists() and not (root / "COMPLETE.json").exists(),
        "Completed run. Use replay",
    )
    check(
        not old.exclusion(req["run_id"]).exists() and not (r.OUT / req["run_id"]).exists(),
        "Cell already has an outcome",
    )
    waiting = []
    for key in req["evaluations"]:
        src = folder(req["run_id"], plan["sources"][key]) / key
        if (src / "COMPLETE.json").exists():
            check(not waiting and (src / "scores/MANIFEST.json").is_file(), "Unscored completed panel")
            continue
        waiting.append(key)
    if waiting and (root / waiting[0]).is_dir():
        check(not any((root / k).exists() for k in waiting[1:]), "Nonsequential evaluations")
        return waiting[0]
    check(
        len(waiting) == len(req["evaluations"])
        and (root / "training").is_dir()
        and not (root / "training/COMPLETE.json").exists(),
        "No incomplete billable phase",
    )
    return "training"


def session_for_eval(api, root, n, key):
    from tinker.types import SessionSearchRequest

    label = n + "_" + key
    started = (root / key / "REQUEST.json").stat().st_mtime
    sessions = api.search_sessions(SessionSearchRequest(display_name=label, limit=25)).result(timeout=45)
    matching = [
        s.session_id
        for s in sessions.sessions
        if s.display_name == label and s.created_at.timestamp() >= started - 10
    ]
    check(len(matching) == 1, "Ambiguous interrupted evaluation session")
    return matching[0]


def fetch(api, req, plan):
    """Collect evidence without cancelling, acknowledging, changing or replaying requests."""
    n = req["run_id"]
    root = folder(n, plan["attempt"])
    validate_number(plan["attempt"] + 1)
    phase = phase_at(root, plan, req)
    snap = local_snapshot(root)
    now = old.ledger.now()
    quiet(snap["last_write_ns"], int(now.timestamp() * 1e9))
    if phase == "training":
        model = c.read(root / "training/SERVER_MODEL_INFO.json")["model_id"]
        sid, kind, seq = model.rsplit(":", 2)
        check(
            kind == "train"
            and seq.isdigit()
            and model in api.get_session(sid).result(timeout=45).training_run_ids,
            "Incorrect provider run",
        )
        state = checkpoint(api, model)
        quiet(
            int(dt.datetime.fromisoformat(state["last_request"]).timestamp() * 1e9),
            int(now.timestamp() * 1e9),
        )
    else:
        sid = session_for_eval(api, root, n, phase)
        state = None
    raw = session_bytes(api, sid)
    check(local_snapshot(root) == snap, "Progress resumed during inspection")
    return dict(
        phase=phase,
        observed=now.isoformat(),
        source=snap,
        provider=state,
        session_sha256=c.digest(sid.encode()),
        trace_sha256=c.digest(raw),
    ), raw


def audit_fault(req, bound, prev, meta, raw, base):
    """Regenerate each fault receipt from the original directory and provider export."""
    n = req["run_id"]
    i = prev["attempt"]
    validate_number(i + 1)
    root = folder(n, i)
    snap = local_snapshot(root)
    check(snap == meta["source"] and c.digest(raw) == meta["trace_sha256"], "Interrupted attempt changed")
    quiet(snap["last_write_ns"], int(dt.datetime.fromisoformat(meta["observed"]).timestamp() * 1e9))
    phase = meta["phase"]
    events = trace_events(raw)
    discarded = b""
    if phase == "training":
        src = root / phase
        check(
            c.read(src / "REQUEST.json")
            == dict(base, mode="train", dataset=bound["dataset"], dose=req["dose"])
            and not any((root / k).exists() for k in req["evaluations"])
            and not (src / "COMPLETE.json").exists(),
            "Not an interrupted fit",
        )
        batches = input_batches(req, bound, src)
        logs = a.t.jsonl(src / "train_loss.jsonl")
        check_rows(logs, batches, req["learning_rate"])
        service = meta["provider"]
        quiet(
            int(dt.datetime.fromisoformat(service["last_request"]).timestamp() * 1e9),
            int(dt.datetime.fromisoformat(meta["observed"]).timestamp() * 1e9),
        )
        model = service["model"]
        saved = service["artifacts"]
        check(
            c.read(src / "SERVER_MODEL_INFO.json")["model_id"] == model
            and c.digest(model.rsplit(":", 2)[0].encode()) == meta["session_sha256"],
            "Wrong saved model",
        )
        for key, item in saved.items():
            prefix = {"training": "weights", "sampler": "sampler_weights"}[key]
            check(
                item["uri"] == f"tinker://{model}/{prefix}/final" and item["size"] > 0, "Wrong checkpoint"
            )
        summary = compare_trace(events, model, batches, len(logs), "training" in saved, "sampler" in saved)
        if "training" in saved:
            action = "restore"
            waste = D(0)
        else:
            check(
                len(logs) < len(batches)
                and not (src / "STATE.json").exists()
                and not (src / "SAMPLER.json").exists(),
                "No usable recovery rule for this complete fit",
            )
            action = "retrain"
            discarded = encode_rows(logs)
            waste = a.cost(dict(train=summary["trace_tokens"], prefill=0, sample=0), r.PRICES)
        summary.update(
            local_train_sha256=a.sha256_file(src / "train_loss.jsonl"),
            checkpoint_sha256={k: c.digest(v["uri"].encode()) for k, v in saved.items()},
        )
        if i == 0 and n in FIRST and n != ORDER[2]:
            (row,) = [x for x in c.read(DIAG / "T8_STAGE1_20261226.json")["details"] if x["run_id"] == n]
            check(
                len(logs) >= row["local_updates"]
                and c.digest(
                    b"".join(
                        (src / "train_loss.jsonl").read_bytes().splitlines(True)[: row["local_updates"]]
                    )
                )
                == row["local_train_sha256"],
                "Published prefix changed",
            )
            if n == FIRST[0]:
                expected = c.read(DIAG / "RECOVERY_COST_CASES.json")["gsm8k_r_checkpoint"]
                check(
                    action == "restore"
                    and summary["checkpoint_sha256"]["training"] == expected["path_digest"]
                    and saved["training"]["size"] == expected["size"],
                    "Wrong GSM8K R checkpoint",
                )
    else:
        check(
            phase in bound["evaluations"]
            and c.read(root / phase / "REQUEST.json")
            == dict(
                base,
                mode="generate",
                n=1,
                run_id=n + "_" + phase,
                evaluation=bound["evaluations"][phase],
                sampler_path=sampler_path(n, prev),
            ),
            "Interrupted evaluation uses the wrong weights",
        )
        action = "resample"
        summary = eval_failure(req, root, phase, events)
        waste = a.cost(summary["tokens"], r.PRICES)
    return dict(
        action=action,
        failed_attempt=i,
        phase=phase,
        discarded_usd=str(waste),
        observed=meta["observed"],
        trace_sha256=c.digest(raw),
        source=snap,
        proof_sha256=fingerprint(meta),
        summary=summary,
    ), discarded


def review(revision, record=None):
    previous = (
        None
        if record is None
        else dict(path=record["audit_file"], revision=record["revision"], sha256=record["sha256"])
    )
    proof = c.approval(15, revision, record=previous)
    proof["audit_file"] = proof.pop("path")
    return proof
