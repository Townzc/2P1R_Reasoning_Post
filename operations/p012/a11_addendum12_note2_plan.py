"""Addendum 12, Note 2. Immutable schedule with a new hold only at positions 18–21."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from operations.p012 import a11_addendum12 as v2
from operations.p012 import a11_addendum12_note2_bill as bill
from operations.p012 import a11_addendum12_plan as old
from operations.p012.a11_addendum11_pilot_data import (
    check,
    cost,
    encode,
    fingerprint,
    sha256_file,
)

V2 = "d17cb6e6f1c52b5e0cf2208ede6ee065145a0fe7"
NOTE = "0f7dac4fbd0c04f1b6424769ba9cf744970ee411"
NOTE_PATH = "audit/claude/20261225n/P012_AMENDMENT_11_ADDENDUM_12_NOTE_2.md"
NOTE_SHA = "ef2bf45d411816b6c17319e6af393a10604bc66405ad49d077ab21e90f3eb12b"
ACCEPTED_OLD = (*old.ACCEPTED_OLD, V2)
PACKET = old.ROOT / "amendment11_addendum12_review_v3"
RESULTS, EXCLUSIONS = old.RESULTS, old.EXCLUSIONS
APPROVAL = bill.HERE / "approval.json"
ORDER, T6_IF, N = old.ORDER, old.T6_IF, old.N
TAIL = ORDER[17:]
SOURCES = [
    Path("operations/p012") / ("a11_addendum12_note2" + tail + ".py")
    for tail in ("", "_plan", "_bill", "_ledger", "_io", "_runtime", "_descriptive", "_probe")
]
SOURCES.append(Path("tests/test_p012_a11_addendum12_note2.py"))


def previous_allowed(name, revision, release):
    return name in ORDER and (
        revision == release or revision == V2 or (name in old.old.FIRST and revision in old.ACCEPTED_OLD)
    )


def ceiling(req):
    training = cost("student", train=req["training"]["sequence_tokens"]) if req["training"] else D(0)
    generation = cost("student", req["prefill_upper"], N * 16384)
    check(
        D(req["sampling_upper_usd"]) == generation and D(req["forecast_usd"]) == training + generation,
        "Changed maximum dose",
    )
    return training, generation


def bounds(req):
    name = req["id"]
    check(
        name in ORDER
        and req["questions"] == N
        and req["samples_per_question"] == 1
        and req["sampling"]["max_tokens"] == 16384,
        "Unregistered request",
    )
    train, sampling = ceiling(req)
    maximum = train + sampling
    hold = train + D(3) if name in TAIL else maximum * (D("1.5") if name in ORDER[:6] else D(1))
    check(D(req["reservation_usd"]) == hold, "Incorrect Note 2 reservation")
    return "a11_11_" + name, maximum, hold


def inventory(initial):
    jobs = old.inventory(initial)
    for name, req in jobs.items():
        if name in TAIL:
            req["reservation_usd"] = str(ceiling(req)[0] + 3)
        bounds(req)
    return jobs


def before(requests):
    """Recover the byte-equivalent v2 inventory to check earlier executions at their own release."""
    jobs = deepcopy(requests)
    for name in TAIL:
        jobs[name]["reservation_usd"] = jobs[name]["forecast_usd"]
    return jobs


def schedule(requests):
    prior = before(requests)
    doc = old.schedule(prior)
    doc.update(
        prior_release=V2,
        prior_accepted=list(ACCEPTED_OLD),
        note2=NOTE,
        note2_path=NOTE_PATH,
        note2_sha256=NOTE_SHA,
        cap=288,
        effective_limit="288 if D <= 1, otherwise floor(289 - D). D = bill minus settled ledger.",
        reconciliation=str(bill.PUBLIC),
        review_required_before="First Note 2 admission, by position 16",
        review_scope=["Note 2", "Reconciliation before admission", "All v2 prerequisites"],
        reserve_multiplier={"first_six": "1.5", "positions_7_to_17": "1", "interruptions": "1.5"},
        final_four="Training plus 3 USD. Protect every additional wave and settle actual usage.",
        earlier_work="Retain existing admissions under their original rules.",
    )
    for row in doc["admission_order"]:
        name = row["id"]
        req = requests[name]
        row.update(
            v2_request_sha256=fingerprint(prior[name]),
            request_sha256=fingerprint(req),
            reserved_usd=req["reservation_usd"],
        )
    return doc


def files():
    base, _, _ = v2.rt.public.manifests()
    requests = inventory(base)
    docs = {
        "REQUESTS.json": encode(requests),
        "ORDER.json": encode(schedule(requests)),
        "PREDICTIONS.json": encode(old.predictions()),
    }
    docs["BINDINGS.json"] = encode(
        dict(
            files={k: sha256(v).hexdigest() for k, v in docs.items()},
            sources={str(p): sha256_file(p) for p in SOURCES},
            prior=V2,
            prior_binding_sha256=sha256_file(old.PACKET / "BINDINGS.json"),
            note2=NOTE,
            note2_sha256=NOTE_SHA,
        )
    )
    return docs


def verify_release(release):
    check(release not in ACCEPTED_OLD and re.fullmatch("[0-9a-f]{40}", release), "New release required")
    v2.verify_release(V2)
    v2.GIT("merge-base", "--is-ancestor", V2, release)
    v2.GIT("merge-base", "--is-ancestor", NOTE, v2.REVIEW)
    check(
        sha256(v2.GIT("show", NOTE + ":" + NOTE_PATH)).hexdigest() == NOTE_SHA, "Budget amendment changed"
    )
    expected = files()
    v2.original.data.check_files(PACKET, expected)
    v2.original.at_release(release, [*SOURCES, *(PACKET / n for n in expected)])
    base, roster, cards = v2.rt.public.manifests()
    return inventory(base), roster, cards


def review(release):
    check(APPROVAL.is_file() and not APPROVAL.is_symlink(), "Note 2 review missing")
    entry = json.loads(APPROVAL.read_bytes())
    v2.review_item(entry, release, "patch")
    v2.GIT("merge-base", "--is-ancestor", NOTE, entry["revision"])
    return entry


def policy(release, *, private=False):
    """Bind the same three aggregates on public replay and at the live admission boundary."""
    totals = bill.checked()
    digest = fingerprint(totals)
    commit = v2.GIT("log", "-1", "--format=%H", v2.ORIGIN, "--", str(bill.PUBLIC)).decode().strip()
    v2.original.at_release(commit, [bill.PUBLIC])
    v2.GIT("merge-base", "--is-ancestor", release, commit)
    if private:
        check(bill.PRIVATE.is_file() and not bill.PRIVATE.is_symlink(), "No local reconciliation")
        local = json.loads(bill.PRIVATE.read_bytes())
        check(
            local["release"] == release and local["totals_sha256"] == digest and local["totals"] == totals,
            "Another reconciliation was activated",
        )
    return dict(limit_usd=str(bill.limit(totals)), totals_sha256=digest, reconciliation_commit=commit)


def validate_decline(name, item, requests, cap):
    _, _, reserve = bounds(requests[name])
    paid, outstanding = map(bill.money, (item["settled_usd"], item["outstanding_usd"]))
    check(
        name not in ORDER[:6]
        and item["id"] == name
        and item["request_sha256"] == fingerprint(requests[name])
        and D(item["limit_usd"]) == cap
        and 0 <= cap <= 288
        and D(item["reserve_usd"]) == reserve
        and paid + outstanding <= cap
        and paid + reserve > cap
        and item["reason"] == "insufficient remaining budget",
        "Invalid Note 2 exclusion",
    )
    return item
