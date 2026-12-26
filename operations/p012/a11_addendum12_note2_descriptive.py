"""Note 2 T3 descriptions. Keep the definition, use the new public receipt reader."""

from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
from contextlib import closing

from operations.p012 import a11_addendum11_t3_descriptive as desc
from operations.p012 import a11_addendum12_note2_plan as plan
from operations.p012 import a11_addendum12_note2_runtime as rt
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, sha256


def inputs(name, jobset, release):
    check(name.startswith("t3_") and name in plan.ORDER, "Descriptions are for registered T3 cells")
    reference, rev = rt.cell(name, jobset, release)
    if name != "t3_untuned":
        desc.original.data.teacher.t0.git("merge-base", "--is-ancestor", desc.DEFINITION, rev)
    desc.original.at_release(desc.DEFINITION, [desc.BASE / "README.md"])
    return reference, rt.public.rows(rt.destination(name) / "OBSERVATIONS.jsonl"), rev


def derive(name, jobset, release):
    """Read the last verified journal locally. One digest match per answer, no model calls."""
    from tml_renderers import renderers

    reference, primary, rev = inputs(name, jobset, release)
    source = rt.d.source
    labels = {x["id"]: x["gold"] for x in source.jsonl(source.checked(*source.MATH[5000]))}
    tk = renderers.Inkling2().tokenizer
    journals = rt.backend.lineage(name)[1]
    check(journals, "Missing private journal")
    flags = []
    hist = Counter()
    with closing(rt.backend.readonly(journals[-1])) as db:
        db.execute("BEGIN")
        for i, row in enumerate(primary):
            raw, digest = db.execute(
                "SELECT response,response_sha FROM jobs WHERE id=?", (f"eval_{i:04d}",)
            ).fetchone()
            check(sha256(raw).hexdigest() == digest == row["response_sha256"], "Stored response differs")
            reply = json.loads(raw)
            ids = reply["tokens"]
            check(
                fingerprint(ids) == row["completion_sha256"]
                and len(ids) == row["completion_tokens"]
                and row["terminal"] == (ids[-1:] == [200006])
                and row["sdk_stop"] == (reply["stop_reason"] == "stop")
                and row["finished"] == (row["terminal"] and row["sdk_stop"]),
                "Termination mismatch",
            )
            if row["sdk_stop"]:
                hist[str(ids[-1]) if ids else "empty"] += 1
            first = desc.first_boxed(tk.decode(ids))
            first_ok = desc.score_answer(first, labels[row["uid"]], "math")
            flags.append(
                dict(
                    uid=row["uid"],
                    seed=row["seed"],
                    completion_sha256=row["completion_sha256"],
                    sdk_stop=row["sdk_stop"],
                    finished=row["finished"],
                    correct=row["correct"],
                    first_boxed=first is not None,
                    first_correct=first_ok,
                )
            )
    stats = desc.aggregate(flags)
    check(
        stats["registered"]["stopped"] == reference["finished"]
        and stats["registered"]["correct"] == reference["finished_correct"]
        and stats["correct"] == reference["correct"]
        and sum(hist.values()) == stats["natural"]["stopped"],
        "Primary labels changed",
    )
    report = dict(
        id=name,
        definition=desc.DEFINITION,
        primary_commit=rev,
        summary=stats,
        observation_sha256=fingerprint(flags),
        additional_service_requests=0,
    )
    if name == "t3_untuned":
        report["sdk_stop_final_token_counts"] = dict(hist)
    return {"SUMMARY.json": encode(report), "FLAGS.jsonl": desc.original.data.lines(flags)}


def verify(name, jobset, release, *, published=False):
    reference, primary, rev = inputs(name, jobset, release)
    folder = desc.BASE / name
    if published:
        git = desc.original.data.teacher.t0.git
        stamp = (
            git("log", "-1", "--format=%H", desc.original.ORIGIN, "--", str(folder / "SUMMARY.json"))
            .decode()
            .strip()
        )
        desc.original.at_release(stamp, [folder / p for p in ("SUMMARY.json", "FLAGS.jsonl")])
        git("merge-base", "--is-ancestor", rev, stamp)
    data = rt.public.read(folder / "SUMMARY.json")
    rows = rt.public.rows(folder / "FLAGS.jsonl")
    check(
        data["id"] == name
        and data["definition"] == desc.DEFINITION
        and data["primary_commit"] == rev
        and data["additional_service_requests"] == 0
        and fingerprint(rows) == data["observation_sha256"]
        and data["summary"] == desc.aggregate(rows)
        and all(
            all(
                r[k] == p[k]
                for k in ("uid", "seed", "completion_sha256", "sdk_stop", "finished", "correct")
            )
            for r, p in zip(rows, primary, strict=True)
        ),
        "Inconsistent descriptive records",
    )
    if name == "t3_untuned":
        hist = data["sdk_stop_final_token_counts"]
        check(
            sum(hist.values()) == data["summary"]["natural"]["stopped"]
            and hist.get("200006", 0) == reference["finished"],
            "Wrong terminal-token histogram",
        )
    return data


if __name__ == "__main__":
    from operations.p012.a11_addendum12_note2_plan import verify_release

    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("derive", "verify", "replay"))
    parser.add_argument("--cell", required=True)
    parser.add_argument("--release", required=True)
    args = parser.parse_args()
    jobs = verify_release(args.release)
    folder = desc.BASE / args.cell
    if args.action == "derive":
        desc.original.publishable(folder, derive(args.cell, jobs, args.release))
    if args.action == "replay":
        desc.original.data.check_files(folder, derive(args.cell, jobs, args.release))
    print(json.dumps(verify(args.cell, jobs, args.release)))
