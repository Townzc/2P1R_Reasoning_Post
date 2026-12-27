"""Recheck the original C1 holdout decisions after publication of outer rates.

Read-only entry point. Only the historical decision input is filtered. The full
set of endpoints and every boundary digest still enter the existing closeout.
"""

from __future__ import annotations

import argparse
import json
from contextlib import contextmanager
from pathlib import Path

from operations.p012 import a11_addendum9_closeout as co
from operations.p012 import a11_addendum10_e as e

BASE = Path("reports/p012_20261111/amendment11_addendum9_results_v1")
original = e.verify_decision


def verify_decision(base, name, info):
    """Use the twelve original final validation counts for both halves of E."""
    if info["task"] != "math":
        return original(base, name, info)
    task, model, arm = info["task"], info["model"], info["cell"]
    co.check(model in co.MODELS and arm in co.EPOCHS, "Unexpected decision")
    co.check(
        name == f"{task}_{model}_{arm}.json" and info["draw"] == e.FIRST,
        "Decision identity mismatch",
    )
    rows = [
        json.loads(co.read(p))
        for p in (base / "rows").glob(f"*_{model}_math_{e.FIRST}_*/*/row.json")
    ]
    counts = e.initial(task, model, rows)
    finals = [
        dict(
            task=task,
            model=model,
            draw=e.FIRST,
            arm=k,
            lr=rate,
            epoch=co.EPOCHS[k][-1],
            val_correct=count,
        )
        for (k, rate), count in counts.items()
    ]
    initial = e.q.boundary(task, model, arm, finals)
    expected = e.amend(initial, e.rule(counts, e._baseline(base, model)))
    co.check(
        info == expected, "E decision not bound to the first twelve validation results"
    )


def grid(base, observed):
    """The outer rows remain mandatory and still have to match their signed decisions."""
    with e.replace(e, "verify_decision", verify_decision):
        return e.expected_grid(base, observed)


@contextmanager
def closeout():
    """Apply only inside a single-process CPU replay."""
    with e.replace(co, "expected_grid", grid):
        yield


def decisions(base):
    out = {}
    for task in co.RATES:
        for model in co.MODELS:
            for arm in co.EPOCHS:
                name = f"{task}_{model}_{arm}.json"
                raw = co.read(base / "decisions" / name)
                info = json.loads(raw)
                verify_decision(base, name, info)
                out[name] = dict(
                    sha256=co.digest(raw),
                    extra_lr=info["extra_lr"],
                    suppressed=info.get("rule_e", {}).get("suppressed", False),
                )
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["decisions", "full"])
    parser.add_argument("base", nargs="?", type=Path, default=BASE)
    args = parser.parse_args()
    if args.action == "decisions":
        result = decisions(args.base)
    else:
        with closeout():
            result = co.verify_results(args.base)
    print(json.dumps(result, sort_keys=True, indent=2))
