"""The same request loop drives real execution and offline fault injection."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from operations.p012 import a11_addendum17_v2_plan as p
from operations.p012.a11_addendum17_v2_state import safe_error, sampler_path, train_path

check = p.check


def prune(j, service):
    s = j.state
    if len(s.kept) > 2:
        uri = s.kept[0][1]
        service.prune(uri, s)
        j.append("pruned", uri=uri)


def save(j, service, training):
    s = j.state
    model = s.active["model"]
    uri = train_path(model, s.step, s.layout.total) if training else sampler_path(model)
    j.append("saving", uri=uri, step=s.step)
    check(service.save(s.step, training) == uri, "Provider returned different weights")
    j.append("saved", uri=uri, step=s.step, optimizer=training)
    prune(j, service)


def sample(j, service, pool):
    s = j.state
    indices = s.wave()
    # One durable intent accounts for every member of this wave, even on process death.
    j.append("send_wave", indices=indices)
    futures = {pool.submit(service.sample, i): i for i in indices}
    error = None
    for f in as_completed(futures):
        try:
            answer = f.result()
        except Exception as exc:
            if error is None:
                error = exc
            continue
        check(answer["index"] == futures[f], "Wrong question")
        j.append("answer", **answer)
    if error is not None:
        raise error


def execute(j, service, progress=lambda **kw: None):
    s = j.state
    s.ready()
    check(j.valid and j.ceiling is not None and not j.sealed, "Admission required")
    connected = ok = False
    try:
        proof = service.interrupted(j) if s.tries else None
        prune(j, service)
        step, source = s.last
        sid, model, loaded = service.connect(s)
        j.append(
            "connect",
            attempt=len(s.tries),
            session=sid,
            model=model,
            optimizer_loaded=loaded,
            source=source,
            resume_step=step,
            proof=proof,
        )
        connected = True
        progress(
            phase="connected",
            attempt=len(s.tries) - 1,
            from_step=step,
            answers=len(s.answers),
        )
        while s.step < s.layout.total:
            i = s.step + 1
            j.append("send_update", step=i)
            loss = service.update(i)
            j.append("trained", step=i, loss=loss)
            check(not s.blocked, "Repeated loss MAE exceeded 0.02")
            if s.save_due:
                save(j, service, True)
            if i == 1 or i % 8 == 0:
                progress(
                    phase="training",
                    step=i,
                    checkpoint=s.last[0],
                    loss=loss,
                    upper_usd=str(s.cost()),
                )
        if not s.sampler:
            save(j, service, False)
        service.start_sampling(s.sampler)
        with ThreadPoolExecutor(max_workers=p.WAVE) as pool:
            while not s.complete:
                sample(j, service, pool)
                if len(s.answers) % 32 < p.WAVE or s.complete:
                    progress(
                        phase="evaluation",
                        answers=len(s.answers),
                        upper_usd=str(s.cost()),
                    )
        ok = True
    except BaseException as exc:
        if connected and j.valid and not s.complete:
            j.record(safe_error(exc))
        raise
    finally:
        # Preserve the original error if even closing the transport fails.
        try:
            service.close(ok)
        except Exception:
            if ok:
                progress(phase="close_error_after_complete_receipts")


def release(j, data, closed):
    """Only complete journals can produce a score. All questions are replayed in file order."""
    s = j.state
    req = j.layout.req
    check(
        s.complete
        and not s.blocked
        and s.step == j.layout.total == s.last[0]
        and [i for i, _ in s.saves] == list(range(p.INTERVAL, s.step + 1, p.INTERVAL))
        and len(s.kept) == 2
        and not s.intent
        and not s.pending
        and not any(x["stop"] for x in s.overlap(True)),
        "Cannot release partial or divergent fit",
    )
    check(
        sum(x["input_tokens"] for x in s.train) == req["forecast_tokens"]["train"],
        "Registered training width changed",
    )
    trace = []
    for i in range(p.N):
        item = s.answers[i]
        label = data.score(i, item["tokens"])
        row = dict(
            position=i + 1,
            seed=i + 17,
            correct=label["correct"],
            boxed=label["answer"] is not None,
            normal=item["reason"] == "stop",
            output_tokens=len(item["tokens"]),
            prompt_tokens=j.layout.prompts[i],
            response_sha256=p.fingerprint(item),
            label_sha256=p.fingerprint(label),
        )
        trace.append(row)
    hits = sum(x["correct"] for x in trace)
    sampled = sum(x["output_tokens"] for x in trace)
    prefill = sum(x["prompt_tokens"] for x in trace)
    summary = dict(
        questions=p.N,
        correct=hits,
        accuracy=hits / p.N,
        normal=sum(x["normal"] for x in trace),
        boxed=sum(x["boxed"] for x in trace),
        normal_correct=sum(x["normal"] and x["correct"] for x in trace),
        prefill=prefill,
        sample=sampled,
    )
    rec = s.report()
    for key in ("train", "prefill", "sample"):
        check(
            rec["tokens"][key]
            == sum(t["charged_" + key + "_tokens"] for t in rec["attempts"]),
            "Incorrect interrupted usage",
        )
    use = dict(train=req["forecast_tokens"]["train"], prefill=prefill, sample=sampled)
    extra = {k: rec["tokens"][k] - v for k, v in use.items()}
    check(
        min(extra.values()) >= 0
        and prefill == req["forecast_tokens"]["prefill"]
        and p.a.cost(use, p.PRICES) + p.a.cost(extra, p.PRICES) == s.cost(),
        "Wrong effective dosage or cost",
    )
    rec.update(
        effective_tokens=use,
        extra_tokens=extra,
        extra_usd=str(p.a.cost(extra, p.PRICES)),
    )
    files = {
        "REQUEST.json": p.rel.encode(req),
        "GATE.json": p.rel.encode(j.header["gate"]),
        "TRAIN.jsonl": b"".join(p.encode(x) for x in s.train),
        "greedy.jsonl": b"".join(p.encode(x) for x in trace),
        "RECOVERY.json": p.rel.encode(rec),
    }
    result = dict(
        run_id=j.name,
        gate=j.header["gate"],
        accounting=j.receipt(closed),
        evaluations=dict(greedy=summary),
        usage=rec["tokens"],
        total_with_interruptions_usd=str(s.cost()),
        files_sha256={k: p.c.digest(v) for k, v in files.items()},
    )
    files["RESULT.json"] = p.rel.encode(result)
    check(
        all(
            not p.rel.PRIVATE.search(b) and not p.rel.SENSITIVE.search(b)
            for b in files.values()
        ),
        "Sensitive release material",
    )
    return files, result
