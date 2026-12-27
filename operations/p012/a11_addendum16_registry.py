"""Adaptive R rates. Loss opens a rate. The seed 17 validation panel selects it."""

from __future__ import annotations

from decimal import Decimal as D
from fractions import Fraction

from operations.p012 import a11_addendum15_analysis as analysis
from operations.p012 import a11_addendum15_receipts as rec
from operations.p012 import a11_addendum15_recovery as v1
from operations.p012.a11_addendum15 import a, c, check, fingerprint, r

PROPOSAL = "88cfd5fd61b5e4712e58b85fd2dac722e6474aad"
TEXT = "audit/claude/20261227b/P012_AMENDMENT_11_ADDENDUM_16.md"
MID, FLOOR = 4.905e-6, 1.635e-6
EXTRA = (MID, FLOOR)
FIRST = rec.FIRST
CONFIRM = rec.ORDER[5:]
LONG = rec.ORDER[4]
CAP = D(288)
ORIGINAL = r.plan()
BASE_RATES = {k: r.candidates(k) for k in r.ARMS}


def extra(task, rate):
    check(task in r.TASKS and rate in EXTRA, "Unregistered R extension")
    tag = {MID: "4905em9", FLOOR: "1635em9"}[rate]
    return f"a11_16_t8_4b_{task}_r_lr{tag}_s17"


def plan():
    out = {n: ORIGINAL[n].copy() for n in FIRST}
    for rate in EXTRA:
        for task in r.TASKS:
            n = extra(task, rate)
            j = ORIGINAL[r.name(1, task, "R")]
            out[n] = dict(j, stage=4, run_id=n, learning_rate=rate)
    out.update({n: ORIGINAL[n].copy() for n in (*CONFIRM, LONG)})
    return out


def job(name):
    check(name in plan(), "Unknown T8 job")
    return plan()[name]


def parent_name(n):
    j = job(n)
    return r.name(1, j["task"], "R") if j["stage"] == 4 else n


def rates(arm):
    check(arm in BASE_RATES, "Unknown allocation")
    return tuple(sorted((*BASE_RATES[arm], *(EXTRA if arm == "R" else ()))))


def template(n):
    j = job(n)
    req = r.template(ORIGINAL[parent_name(n)])
    if j["stage"] == 4:
        req.update(j, allowed_rates=[j["learning_rate"]], protocol=PROPOSAL)
    if j["stage"] == 3 and j["cell"] == "R":
        req.update(allowed_rates=list(rates("R")), protocol=PROPOSAL)
    return req


def binding(req):
    """Start from an independently checked T4 binding. Only the job metadata changes."""
    n = req["run_id"]
    j = job(n)
    base = template(n)
    rate = req["learning_rate"]
    check(
        req == dict(base, learning_rate=rate) and rate in base["allowed_rates"],
        "Unregistered recipe",
    )
    parent = r.template(ORIGINAL[parent_name(n)])
    if parent["stage"] == 3:
        parent["learning_rate"] = rate if rate in parent["allowed_rates"] else r.LOW
    bound = r.private_binding(parent)
    allowed = {"run_id", "stage", "learning_rate", "allowed_rates", "protocol"}
    check(
        {k for k in req.keys() | parent.keys() if req.get(k) != parent.get(k)}
        <= allowed,
        "Change outside rate and registration",
    )
    bound["job"] = dict(j, learning_rate=rate)
    return bound


def memorizing(last, second):
    for loss in (last, second):
        check(
            (type(loss) is Fraction or (type(loss) is D and loss.is_finite()))
            and loss >= 0,
            "Invalid training loss",
        )
    return 2 * Fraction(last) < Fraction(second)


def pass_losses(rows):
    """Use the exact decimal representation of each published step, with a separate denominator per pass."""
    check(
        len(rows) == 1024 and all(row["step"] == i + 1 for i, row in enumerate(rows)),
        "R steps out of order",
    )

    def weighted(group):
        count = 0
        total = Fraction()
        for row in group:
            n = row["target_tokens"]
            check(
                type(n) in (int, float)
                and D(str(n)).is_finite()
                and int(n) == n > 0
                and type(row["loss"]) in (float, int),
                "Invalid training row",
            )
            loss = D(str(row["loss"]))
            check(loss.is_finite() and loss >= 0, "Invalid training loss")
            count += int(n)
            total += int(n) * Fraction(loss)
        return total / count, count

    return weighted(rows[64:128]), weighted(rows[960:1024])


def expand(task, rate, loss, second):
    check(task in r.TASKS and rate in (r.LOW, *EXTRA), "Unknown grid coordinate")
    still = memorizing(loss, second)
    if rate == r.LOW and task == "gsm8k":
        return MID
    if not still or rate == FLOOR:
        return None
    return MID if rate == r.LOW else FLOOR


def source(task, rate):
    return r.name(1, task, "R") if rate == r.LOW else extra(task, rate)


def training(task, rate, revision):
    """This decision reads no holdout or test rows and no accuracy field."""
    n = source(task, rate)
    root = r.OUT / n
    path = root / "TRAIN.jsonl"
    receipt = root / "RESULT.json"
    check(
        receipt.is_file() and path.is_file(), "Await the predecessor training evidence"
    )
    rev = c.published(receipt, [path, root / "REQUEST.json", root / "GATE.json"])
    expected = rec.BASE if rate == r.LOW else revision
    c.git("merge-base", "--is-ancestor", expected, rev)
    info = c.read(receipt)
    req = template(n)
    digest = a.sha256_file(path)
    check(
        info["run_id"] == n
        and info["files_sha256"]["TRAIN.jsonl"] == digest
        and c.read(root / "REQUEST.json") == req
        and c.read(root / "GATE.json")["release"] == expected,
        "Invalid training source",
    )
    rows = a.t.jsonl(path)
    (second, n2), (last, n16) = pass_losses(rows)
    loss = analysis.loss(rows)
    check(
        all(
            v["learning_rate"] == a.old.cosine_lr(rate, i, 1024)
            for i, v in enumerate(rows)
        ),
        "Changed rate schedule",
    )
    return dict(
        run_id=n,
        rate=rate,
        training_sha256=digest,
        release=rev,
        weighted_loss=str(loss),
        second_pass_loss=str(D(second.numerator) / D(second.denominator)),
        pass_2_tokens=n2,
        pass_16_tokens=n16,
        pass_2_exact=str(second),
        pass_16_exact=str(last),
        still_memorizing=memorizing(last, second),
        next_rate=expand(task, rate, last, second),
    )


def chain(task, revision, before=None):
    """Return the complete chain, or the prefix needed to authorize one additional fit."""
    check(task in r.TASKS and before in (None, *EXTRA), "Invalid stop point")
    trace = []
    rate = r.LOW
    while rate != before:
        check(rate is not None and len(trace) < 3, "No permission to extend this grid")
        row = training(task, rate, revision)
        trace.append(row)
        rate = row["next_rate"]
    return trace


def choose(arm, rows, included):
    check(
        arm in BASE_RATES
        and tuple(included) in ((), (MID,), EXTRA)
        and (arm == "R" or not included),
        "Invalid extension",
    )
    expected = set(BASE_RATES[arm]) | set(included)
    values = {p["rate"]: p["correct"] for p in rows}
    check(
        len(rows) == len(values)
        and set(values) == expected
        and all(type(v) is int and 0 <= v <= 500 for v in values.values()),
        "Incomplete holdout set",
    )
    return min(values, key=lambda lr: (-values[lr], lr))


def select(n, revision, *, original=False):
    j = job(n)
    check(n in CONFIRM, "Not a seed 29 job")
    task, arm = j["task"], j["cell"]
    base, rows = r.prior_counts(task, arm)
    trace = chain(task, revision) if arm == "R" and not original else []
    include = [v["rate"] for v in trace[1:]]
    if arm != "L":
        for key in [r.name(1, task, arm), *(extra(task, rate) for rate in include)]:
            root = r.OUT / key
            targets = [
                root / k for k in ("REQUEST.json", "holdout500.jsonl", "GATE.json")
            ]
            rev = c.published(root / "RESULT.json", targets)
            expected = rec.BASE if key in FIRST else revision
            c.git("merge-base", "--is-ancestor", expected, rev)
            check(
                c.read(targets[0]) == template(key)
                and c.read(targets[2])["release"] == expected,
                "Unregistered holdout source",
            )
            rows.append(dict(r.holdout(root, job(key), base), release=rev))
    rate = choose(arm, rows, include)
    req = r.template(ORIGINAL[n]) if original else template(n)
    req["learning_rate"] = rate
    return req, dict(
        task=task,
        cell=arm,
        seed=17,
        selected=rate,
        validation=sorted(rows, key=lambda row: row["rate"]),
        extension=trace,
        request_sha256=fingerprint(req),
    )


def resolve(name, first, revision, proof=None):
    if name in FIRST:
        return v1.resolve(name, first)
    req = template(name)
    choice = None
    if name in CONFIRM:
        req, choice = select(name, revision)
    elif name != LONG:
        choice = dict(
            extension=chain(req["task"], revision, before=req["learning_rate"])
        )
    verdict = rec.review(revision, proof)
    return req, dict(
        run_id=name,
        release=revision,
        review=verdict,
        previous_T6=first,
        request_sha256=fingerprint(req),
        selection=choice,
        cap_usd=int(CAP),
    )
