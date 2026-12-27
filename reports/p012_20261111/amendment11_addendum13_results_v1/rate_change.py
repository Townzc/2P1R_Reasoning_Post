"""Recompute the six descriptive changes across rates without reopening any experiment."""
from pathlib import Path
import hashlib
import json
import numpy as np


def read_cell(folder):
    raw = (folder / "OBSERVATIONS.jsonl").read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    order = [(v["uid"], v["seed"], v["prefix_sha256"]) for v in rows]
    if len(order) != 1000 or len({q[0] for q in order}) != 1000:
        raise ValueError("Expected 1,000 paired questions")
    if not all(type(v["correct"]) is bool for v in rows):
        raise ValueError("Non-boolean outcome")
    return order, np.array([v["correct"] for v in rows], dtype=np.int32), hashlib.sha256(raw).hexdigest()


def calculate(root):
    previous = root.parent
    high = previous / "amendment11_addendum11_t3_results_v1"
    controls = previous / "amendment11_addendum12_results_v1"
    ids = None
    values, receipts = {}, {}
    for block in ("t3", "t6"):
        for arm in "LPR":
            base = high if block == "t3" else (root if arm == "P" else controls)
            for seed in (17, 29):
                name = f"{block}_concise_{arm.lower()}_s{seed}"
                order, bits, digest = read_cell(base / name)
                if ids is None:
                    ids = order
                if order != ids:
                    raise ValueError("Mismatched question, seed or prompt")
                values[block, arm, seed] = bits
                receipts[name] = digest

    # Positive values in the first three columns mean gains at the lower rate.
    # Positive values in the final three columns mean a larger gap at the default rate.
    changes = {}
    for arm in "LPR":
        changes[arm] = sum(values["t6", arm, s] - values["t3", arm, s] for s in (17, 29))
    for first, second in (("P", "R"), ("P", "L"), ("R", "L")):
        changes[first + "_minus_" + second] = changes[second] - changes[first]
    matrix = np.stack(list(changes.values()), axis=1).astype(np.float64)
    rng = np.random.Generator(np.random.PCG64(20261217))
    boot = []
    for _ in range(100):
        choices = rng.integers(0, 1000, size=(100, 1000)) + np.arange(100)[:, None] * 1000
        counts = np.bincount(choices.ravel(), minlength=100000).reshape(100, 1000)
        boot.append((counts @ matrix) / 20.0)
    samples = np.concatenate(boot, axis=0)
    limits = np.quantile(samples, [0.025, 0.975], axis=0, method="linear")
    stats = {}
    for i, key in enumerate(changes):
        stats[key] = dict(
            delta_pp=float(matrix[:, i].sum()) / 20.0,
            lower95_pp=float(limits[0, i]),
            upper95_pp=float(limits[1, i]),
            draws_sha256=hashlib.sha256(samples[:, i].astype("<f8").tobytes()).hexdigest(),
        )
    return dict(
        status="post hoc, descriptive",
        registered_decisions_changed=False,
        unit="question after averaging paired changes over seeds 17 and 29",
        questions=1000,
        bootstrap=dict(seed=20261217, replicates=10000, generator="PCG64", interval="linear percentile"),
        original_observations_sha256=receipts,
        lower_rate_minus_default={k: stats[k] for k in "LPR"},
        default_gap_minus_lower_rate_gap={k: v for k, v in stats.items() if "_minus_" in k},
    )


if __name__ == "__main__":
    print(json.dumps(calculate(Path(__file__).resolve().parent), indent=2, sort_keys=True))
