"""Replayable operations for the two serial jobs. No network or database access."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from decimal import Decimal as D
from fractions import Fraction

from operations.p012 import a11_addendum17_v2_plan as p

check = p.check
HEX = re.compile(r"[a-f0-9]{64}")
ERROR_TYPES = (
    "RequestFailedError",
    "timeout",
    "connection",
    "sdk",
    "local-validation",
    "interrupted",
)
REASONS = (
    "session expired",
    "connection lost",
    "timeout",
    "service unavailable",
    "rate limit",
    "model unavailable",
    "request rejected",
    "optimizer state missing",
    "local validation",
    "unspecified",
)


def safe_error(exc):
    """Publish only a controlled category and description, never a server string."""
    cls = type(exc).__name__
    category = getattr(exc, "category", None)
    category = str(getattr(category, "value", category)).lower()
    category = category if category in ("server", "user", "unknown") else "unknown"
    if cls == "RequestFailedError":
        error = cls
    elif isinstance(exc, p.Stop):
        error = "local-validation"
    elif "timeout" in cls.lower():
        error = "timeout"
    elif isinstance(exc, ConnectionError) or "connection" in cls.lower():
        error = "connection"
    elif isinstance(exc, KeyboardInterrupt):
        error = "interrupted"
    else:
        error = "sdk"
    msg = str(getattr(exc, "message", exc)).lower()
    reason = "unspecified"
    for pattern, desc in (
        (
            "session.*(expir|inactive|not found|closed|ended|timed out)",
            "session expired",
        ),
        ("(network|connection|disconnect|socket|broken pipe)", "connection lost"),
        ("(timed out|timeout|deadline exceeded)", "timeout"),
        (
            "(overload|unavailable|unreachable|internal server|capacity)",
            "service unavailable",
        ),
        ("rate limit|too many requests", "rate limit"),
        ("model.*(not found|unload|expir|closed|inactive)", "model unavailable"),
        ("optimizer", "optimizer state missing"),
        ("(invalid|denied|reject|bad request)", "request rejected"),
    ):
        if re.search(pattern, msg):
            reason = desc
            break
    if error == "local-validation" and reason == "unspecified":
        reason = "local validation"
    return dict(kind="error", error=error, category=category, reason=reason)


def sha(value):
    return p.c.digest(value.encode())


def train_name(step, total):
    return "final" if step == total else f"step_{step:04d}"


def train_path(model, step, total):
    return f"tinker://{model}/weights/{train_name(step, total)}"


def sampler_path(model):
    return f"tinker://{model}/sampler_weights/final"


def usage():
    return dict(train=0, prefill=0, sample=0)


def price(tokens):
    return p.a.cost(tokens, p.PRICES)


class State:
    """One deterministic transition per append. Unknown responses stay billed at their upper bound."""

    def __init__(self, layout):
        self.layout = layout
        self.train = []
        self.pending = None
        self.kept = []
        self.saves = []
        self.sampler = None
        self.answers = {}
        self.waiting = set()
        self.tries = []
        self.spent = usage()
        self.errors = []
        self.repeated = defaultdict(list)
        self.audit = []
        self.intent = None
        self.blocked = False

    @property
    def active(self):
        check(self.tries, "No execution session")
        return self.tries[-1]

    @property
    def step(self):
        return len(self.train)

    @property
    def last(self):
        return self.kept[-1] if self.kept else (0, None)

    @property
    def save_due(self):
        return self.step > self.last[0] and self.step % p.INTERVAL == 0

    @property
    def complete(self):
        return bool(self.sampler) and len(self.answers) == p.N and not self.waiting

    def wave(self):
        check(
            self.sampler and not self.waiting and not self.complete,
            "Cannot issue a sampling wave",
        )
        return [i for i in range(p.N) if i not in self.answers][: p.WAVE]

    def cost(self):
        return price(self.spent)

    def overlap(self, final=False):
        result = []
        for (old, new), rows in sorted(self.repeated.items()):
            mae = sum(
                abs(
                    Fraction(D(str(x["after_loss"])))
                    - Fraction(D(str(x["before_loss"])))
                )
                for x in rows
            ) / len(rows)
            done = (
                final
                or new < len(self.tries) - 1
                or rows[-1]["step"] >= self.tries[old]["end"]
            )
            result.append(
                dict(
                    from_attempt=old,
                    to_attempt=new,
                    count=len(rows),
                    complete_overlap=done,
                    mae=float(mae),
                    mae_exact=str(mae),
                    stop=done and mae > Fraction(p.LIMIT),
                    pairs=rows,
                )
            )
        return result

    def ready(self):
        check(
            not self.complete and not self.blocked and len(self.tries) <= p.RETRIES,
            "Finished, blocked or four recoveries already used",
        )
        check(
            not any(x["stop"] for x in self.overlap(True)),
            "Repeated loss MAE exceeded 0.02",
        )
        if self.tries:
            check(
                self.active.get("error", {}).get("error") != "local-validation",
                "Investigation required after validation failure",
            )

    def _connect(self, e):
        self.ready()
        step, path = self.last
        sid = e["session"]
        model = e["model"]
        check(
            e["attempt"] == len(self.tries)
            and e["resume_step"] == step
            and e["source"] == path
            and isinstance(sid, str)
            and sid
            and not any(t["session"] == sid for t in self.tries),
            "Unexpected resume origin",
        )
        if self.sampler:
            check(
                model is None
                and not e["optimizer_loaded"]
                and step == self.layout.total,
                "Training after sampler",
            )
        else:
            check(
                isinstance(model, str)
                and re.fullmatch(re.escape(sid) + r":train:[0-9]+", model)
                and e["optimizer_loaded"] is bool(path),
                "Missing optimizer state or wrong model",
            )
        if self.tries:
            proof = e["proof"]
            check(
                HEX.fullmatch(proof["trace_sha256"])
                and type(proof["markers"]) is int
                and proof["markers"] >= 0
                and proof["attempt"] == len(self.tries) - 1,
                "Missing interruption evidence",
            )
            self.audit.append(proof)
        else:
            check(e["proof"] is None, "Unexpected prior session")
        self.train = self.train[:step]
        self.pending = self.intent = None
        self.waiting.clear()
        self.tries.append(
            dict(
                session=sid,
                model=model,
                start=step,
                end=step,
                source=path,
                sent=[],
                received=[],
                calls={},
                replies={},
                saves=[],
                sampler=False,
            )
        )

    def _train(self, e):
        check(
            not self.sampler
            and not self.save_due
            and self.step < self.layout.total
            and not self.intent,
            "Training crossed a checkpoint",
        )
        step = self.step + 1
        ids, width, target = self.layout.batches[step - 1]
        check(e["step"] == step, "Training step changed")
        if e["kind"] == "send_update":
            check(self.pending is None, "Parallel optimizer requests")
            self.pending = step
            self.spent["train"] += width
            self.active["sent"].append(step)
            return
        check(
            self.pending == step
            and type(e["loss"]) in (int, float)
            and math.isfinite(e["loss"])
            and e["loss"] >= 0,
            "Unexpected training reply",
        )
        self.pending = None
        row = dict(
            step=step,
            learning_rate=self.layout.lr(step),
            input_tokens=width,
            target_tokens=target,
            row_indices=ids,
            loss=e["loss"],
        )
        self.train.append(row)
        cur = self.active
        cur["received"].append(row)
        cur["end"] = step
        for i, prev in enumerate(self.tries[:-1]):
            if prev["start"] < step <= prev["end"]:
                before = prev["received"][step - prev["start"] - 1]
                self.repeated[i, len(self.tries) - 1].append(
                    dict(
                        step=step,
                        before_loss=before["loss"],
                        after_loss=row["loss"],
                        abs_delta=abs(row["loss"] - before["loss"]),
                    )
                )
        if self.repeated and any(x["stop"] for x in self.overlap()):
            self.blocked = True

    def _checkpoint(self, e):
        k = e["kind"]
        check(
            not self.pending and not self.waiting and not self.sampler,
            "Save during a request",
        )
        model = self.active["model"]
        if k == "pruned":
            check(
                len(self.kept) == 3
                and e["uri"] == self.kept[0][1]
                and self.kept[0][0] < self.layout.total,
                "Invalid retention request",
            )
            self.kept.pop(0)
            return
        if self.save_due:
            expected = train_path(model, self.step, self.layout.total)
        else:
            check(self.last[0] == self.layout.total, "Premature sampler")
            expected = sampler_path(model)
        check(
            expected == e["uri"] and e["step"] == self.step, "Wrong checkpoint identity"
        )
        if k == "saving":
            check(not self.intent, "Overlapping saves")
            self.intent = expected
            return
        check(self.intent == expected, "Unrequested checkpoint")
        self.intent = None
        if self.save_due:
            check(e["optimizer"] is True, "State has no optimizer")
            self.kept.append((self.step, expected))
            self.saves.append((self.step, expected))
            self.active["saves"].append(self.step)
        else:
            check(e["optimizer"] is False, "Sampler type changed")
            self.sampler = expected
            self.active["sampler"] = True

    def _sample(self, e):
        check(
            self.sampler and not self.intent and not self.pending,
            "Sampling before final save",
        )
        if e["kind"] == "send_wave":
            check(e["indices"] == self.wave(), "Repeated or out-of-order sampling")
            for i in e["indices"]:
                self.waiting.add(i)
                width = self.layout.prompts[i]
                self.active["calls"][i] = width
                self.spent["prefill"] += width
                self.spent["sample"] += p.MAX_TOKENS
            return
        i = e["index"]
        ids = e["tokens"]
        check(
            type(i) is int
            and i in self.waiting
            and e["seed"] == 17 + i
            and e["reason"] in ("stop", "length")
            and type(ids) is list
            and len(ids) <= p.MAX_TOKENS
            and all(type(j) is int and j >= 0 for j in ids),
            "Invalid sample reply",
        )
        self.waiting.remove(i)
        self.answers[i] = e
        self.active["replies"][i] = len(ids)
        self.spent["sample"] -= p.MAX_TOKENS - len(ids)

    def apply(self, e):
        k = e["kind"]
        check(not self.complete, "Journal already complete")
        if k == "error":
            check(
                self.tries
                and e["error"] in ERROR_TYPES
                and e["category"] in ("user", "server", "unknown")
                and e["reason"] in REASONS,
                "Unredacted failure",
            )
            self.errors.append(
                dict(
                    attempt=len(self.tries) - 1,
                    step=self.step,
                    answers=len(self.answers),
                    **{x: e[x] for x in ("error", "category", "reason")},
                )
            )
            self.active["error"] = self.errors[-1]
            return
        check(not self.blocked, "Repeated loss MAE exceeded 0.02")
        if k == "connect":
            self._connect(e)
            return
        check(
            self.tries and (not self.active.get("error") or k in ("saved", "pruned")),
            "Session not active",
        )
        check(
            len(self.kept) < 3 or k == "pruned",
            "Remove only the oldest of three checkpoints",
        )
        if k in ("send_update", "trained"):
            self._train(e)
        elif k in ("saving", "saved", "pruned"):
            self._checkpoint(e)
        elif k in ("send_wave", "answer"):
            self._sample(e)
        else:
            raise p.Stop("Unknown operation")

    def report(self):
        attempts = []
        for i, t in enumerate(self.tries):
            calls = t["calls"]
            lost = sorted(set(calls) - set(t["replies"]))
            attempts.append(
                dict(
                    attempt=i,
                    from_step=t["start"],
                    last_returned=t["end"],
                    optimizer_source_sha256=sha(t["source"])
                    if t["source"] and t["model"]
                    else None,
                    submitted_updates=len(t["sent"]),
                    returned_updates=len(t["received"]),
                    unreturned_steps=t["sent"][len(t["received"]) :],
                    submitted_samples=len(calls),
                    returned_samples=len(t["replies"]),
                    missing_seeds=[j + 17 for j in lost],
                    unreturned_sample_limit=p.MAX_TOKENS,
                    charged_train_tokens=sum(
                        self.layout.batches[j - 1][1] for j in t["sent"]
                    ),
                    charged_prefill_tokens=sum(calls.values()),
                    charged_sample_tokens=sum(t["replies"].values())
                    + p.MAX_TOKENS * len(lost),
                )
            )
        return dict(
            attempts=attempts,
            trace_checks=self.audit,
            errors=self.errors,
            comparisons=self.overlap(True),
            costs_usd=str(self.cost()),
            tokens=self.spent.copy(),
            states=[
                dict(step=s, sha256=sha(path), retained=(s, path) in self.kept)
                for s, path in self.saves
            ],
            sampler_sha256=sha(self.sampler) if self.sampler else None,
        )
