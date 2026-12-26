"""Render the public Addendum 10 block tables from the dispatcher's verified inputs."""
from __future__ import annotations

import math

from operations.p012 import a11_addendum10_analysis as analysis
from operations.p012.a11_addendum10_analysis import require


def _table(header, rows):
    def line(row):
        return "| " + " | ".join(map(str, row)) + " |"

    return "\n".join([line(header), line(["---"] * len(header)), *map(line, rows)])


def _at(mapping, key):
    """Support both analyze() and its JSON round trip."""
    return mapping[key] if key in mapping else mapping[str(key)]


def _hours(value):
    require(type(value) in (float, int) and math.isfinite(value) and value >= 0, "Invalid elapsed time")
    return f"{value:.4f}"


def timing(block, ledger, uptime=None):
    """The GPU budget covers accelerator subprocesses. Uptime includes CPU work and waits."""
    require(block in ("C1", "note1", "S1", "S2"), "Unknown timing block")
    if uptime is None:
        uptime = ledger.get("uptime")
    require(isinstance(uptime, dict) and {"instance_hours", "block_wall_hours"} <= uptime.keys(),
            "Block wall time and instance uptime are required")
    gpu = [_hours(ledger["by_block"][block]["hours"]), _hours(ledger["used_hours"])]
    values = [uptime["block_wall_hours"],uptime["instance_hours"]]
    absent = None in values
    require((not absent and "timing_missing" not in uptime) or
            (absent and uptime.get("timing_missing")=="restart_or_unavailable_clock"),
            "Missing clock without an explicit reason")
    wall = ["missing" if value is None else _hours(value) for value in values]
    table = _table(("Block", "Block GPU hours", "Cumulative GPU hours", "Block wall hours",
                    "Instance uptime (hours)"), [(block, *gpu, *wall)])
    if absent:
        table += "\n\nAn instance restart or unavailable clock prevented the indicated measurement. GPU hours remain recorded."
    return table


def _pct(value):
    return "—" if value is None else f"{value:.2f}"


def _scores(cell):
    return (f"{cell['correct']}/{cell['questions']}", _pct(cell["accuracy_pct"]),
            _pct(cell["boxed_pct"]), _pct(cell["accuracy_among_boxed_pct"]))


def _interval(stat):
    if stat["delta_pp"] is None:
        return "—"
    return f"{stat['delta_pp']:+.2f} [{_pct(stat['lower95_pp'])}, {_pct(stat['upper95_pp'])}]"


def _s1(result, rows):
    yield ("**† Every two-epoch control was trained before the deterministic settings were introduced.** "
           "The 12 new 16-epoch runs used those settings. Both 512-question runs per student are archival. "
           "The comparisons are exploratory, with one seed and one learning rate. "
           "**Do not interpret individual S1 differences below 3 percentage points in absolute value.**")
    yield ("N counts training questions. Boxed means that the scorer extracted a final boxed answer. "
           "Accuracy among boxed answers uses each run's own denominator. A dash indicates an undefined value.")
    new = {(row["model"], row["n"]): analysis.summary(row) for row in rows}
    require(len(rows) == len(new) == 12, "Expected twelve S1 fits")
    for model, name in (("llama_instruct", "Llama Instruct"), ("qwen_instruct", "Qwen Instruct"),
                        ("llama_base", "Llama base")):
        model_data = result["models"][model]
        yield f"### {name} on {analysis.TASKS[model].upper()}"
        scores, changes = [], []
        for n in (*analysis.SIZES, 256, 512):
            level = _at(model_data["levels"], n)
            scores.append((n, "2†", *_scores(_at(level, 2))))
            if n == 256:
                continue
            repeat = _at(level, 16)
            if n != 512:
                require(new[model, n] == repeat, "S1 scores differ from tested rows")
            scores.append((n, 16, *_scores(repeat)))
            comparison = _at(model_data["repeat_minus_two"], n)
            changes.append((f"{n} × 16 − {n} × 2†", comparison))
            if n <= 64:
                comparison = _at(model_data["more_questions_minus_repeat"], n)
                changes.append((f"{8*n} × 2† − {n} × 16", comparison))
        yield _table(("N", "Epochs", "Correct / tested", "Accuracy (%)", "Boxed (%)",
                      "Accuracy among boxed (%)"), scores)
        yield _table(("Contrast (N × epochs)", "Accuracy (pp)", "Boxed (pp)", "Accuracy among boxed (pp)"),
                     [(label, *(_interval(stats[k]) for k in ("accuracy", "boxed", "accuracy_among_boxed")))
                      for label, stats in changes])


def _s2(result, rows):
    yield ("Llama Instruct on MATH. The three rate columns show correct answers out of 500 on holdout500. "
           "Each draw and training schedule used the rate with the most correct answers, "
           "breaking ties in favor of the lower rate. "
           "Only the nine selected checkpoints were tested.")
    selected = {row["run_id"]: row for row in rows if row.get("greedy") is not None}
    require(len(rows) == 27 and len(selected) == len(result["selection"]) == 9, "Incomplete S2 selection")
    tests = []
    for cell in result["selection"]:
        row = selected.pop(cell["run_id"])
        require(all(cell[k] == value for k, value in analysis.summary(row).items())
                and cell["selected_lr"] == row["lr"], "S2 selection differs from tested rows")
        counts = [_at(cell["val_correct"], lr) for lr in analysis.RATES]
        tests.append((*cell["coordinates"], *counts, f"{cell['selected_lr']:.0e}", *_scores(cell)))
    yield _table(("Draw", "N", "Epochs", "1e-06", "3e-06", "1e-05", "Selected rate",
                  "Correct / tested", "Accuracy (%)", "Boxed (%)", "Accuracy among boxed (%)"), tests)
    yield _table(("Training schedule (N × epochs)", "Pooled accuracy (%)"),
                 [(f"{n} × {epochs}", _pct(result["pooled_accuracy_pct"][f"{n}x{epochs}"]))
                  for n, epochs in analysis.S2_CELLS])
    comparisons = []
    for key, label in (("repeat_minus_two", "32 × 16 − 32 × 2"),
                       ("more_questions_minus_repeat", "256 × 2 − 32 × 16"),
                       ("more_questions_minus_two", "256 × 2 − 32 × 2")):
        stats = result[key]
        pooled = stats["pooled"]
        comparisons.append((label, *(_interval(_at(stats["by_draw"], d)) for d in analysis.c1.DRAWS),
                            _interval(pooled), pooled["classification"]))
    yield ("The pooled comparison averages the three draws within each question before resampling. "
           "Classifications follow Addendum 9 §2.6.")
    yield _table(("Accuracy contrast (pp)", *analysis.c1.DRAWS, "Pooled", "Classification"), comparisons)


def render(block, report, rows, ledger, uptime=None) -> dict[str, bytes]:
    """Return a complete in-memory README for one block without publishing or changing any inputs."""
    require(block in ("S1", "S2") and report["review"] == "pending" and report["scope"] == "exploratory",
            "Expected pending exploratory S1 or S2 analysis")
    bootstrap = report["bootstrap"]
    parts = [f"# Addendum 10 · {block} exploratory results",
             "**Review pending.** All S1 and S2 analyses await independent review of each run. "
             "They do not change the main C1 figure or conclusions.",
             "## Time at block completion", timing(block, ledger, uptime),
             "GPU hours count accelerator processes including failed attempts. Cumulative GPU hours start "
             "at C1. Block wall time includes scoring and waiting between block boundaries. "
             "Instance uptime runs from boot to this block's completion.",
             "## Greedy test results",
             f"Paired changes are in percentage points (pp) with 95% bootstrap intervals in brackets. "
             f"The bootstrap resamples test questions {bootstrap['replicates']:,} times "
             f"with seed {bootstrap['seed']}."]
    table = _s1 if block == "S1" else _s2
    parts.extend(table(report["blocks"][block], [row for row in rows if row["block"] == block]))
    parts.append("Full precision estimates and registered prediction checks are in [ANALYSIS.json](ANALYSIS.json). "
                 "Timing records are in [LEDGER.json](LEDGER.json).")
    return {"README.md": ("\n\n".join(parts) + "\n").encode("utf-8")}
