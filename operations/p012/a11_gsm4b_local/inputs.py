"""Materialize approved Tinker inputs offline. No service, optimizer or sampler is created."""

import os
from pathlib import Path
from unittest.mock import patch

from .core import (
    EOS,
    MODEL,
    ORDER,
    ORIGINAL,
    RATES,
    REVISION,
    STEPS,
    TEST,
    TRAIN,
    N,
    enc,
    need,
    sha,
    verify_input,
    write,
)


def blocked(*args, **kwargs):
    raise RuntimeError("Network disabled during rendering")


def render():
    from operations.p012 import a11_addendum18_plan as p
    from operations.p012 import a11_addendum18_transport as tp

    need("TINKER_API_KEY" not in os.environ, "Run the renderer without service credentials")
    with patch("socket.socket.connect", blocked):
        layouts = dict(zip(ORDER, (p.layout(n) for n in p.ORDER), strict=True))
        first = layouts["R"]
        for arm, layout in layouts.items():
            req = layout.req
            need(
                (req["cell"], req["seed"], req["model_revision"], req["model"], req["draw"])
                == (arm, 17, REVISION, MODEL, 20261204),
                "Identity drift",
            )
            need(
                req["dataset_sha256"] == TRAIN and req["evaluations"]["greedy"]["input_sha256"] == TEST,
                "Input drift",
            )
            need(layout.total == STEPS[arm] and req["learning_rate"] == RATES[arm], "Dose or rate drift")
            need(
                layout.batches == first.batches[: layout.total] and first.prompts == layout.prompts,
                "Not a nested order",
            )
        data = tp.Data(first)
        train = []
        for d in data.datums:
            ids = d.model_input.to_ints()
            targets = list(d.loss_fn_inputs["target_tokens"].data)
            w = list(d.loss_fn_inputs["weights"].data)
            need(
                ids[1:] == targets[:-1] and targets[-1] == EOS and len(w) == len(ids) == len(targets),
                "Shifted labels differ from original",
            )
            pos = w.index(1.0)
            need(w == [0.0] * pos + [1.0] * (len(w) - pos), "Non-contiguous supervised positions")
            train.append([ids + [targets[-1]], pos + 1])
        prompts = [v.to_ints() for v in data.prompts]
        need([len(v) for v in prompts] == first.prompts and len(prompts) == N, "Prompt lengths")
        for batch, width, n in first.batches:
            need(sum(len(train[j][0]) - 1 for j in batch) == width, "Input width")
            need(sum(len(train[j][0]) - train[j][1] for j in batch) == n, "Supervision width")
        x = {
            "training": train,
            "prompts": prompts,
            "batches": [b[0] for b in first.batches],
            "rates": {a: [layout.lr(i + 1) for i in range(layout.total)] for a, layout in layouts.items()},
        }
        verify_input(x, sha(enc(x)))
        return x, data


def manifest(x):
    return {
        "parent_release": ORIGINAL,
        "model": MODEL,
        "revision": REVISION,
        "source_training_sha256": TRAIN,
        "source_test_sha256": TEST,
        "draw": 20261204,
        "seed": 17,
        "inputs_sha256": sha(enc(x)),
        "fields_sha256": {k: sha(enc(v)) for k, v in x.items()},
        "training_rows": len(x["training"]),
        "prompts": len(x["prompts"]),
        "supervised_tokens_per_epoch": sum(len(t) - p for t, p in x["training"]),
        "prompt_tokens": sum(map(len, x["prompts"])),
        "shift_and_eos_verified": True,
        "effective_batch": 8,
        "passes": {"R": 16, "L": 2},
        "steps": STEPS,
        "peak_learning_rate": RATES,
    }


if __name__ == "__main__":
    import sys

    os.umask(0o077)
    dest = Path(sys.argv[1])
    need(
        Path(".local").resolve() in dest.resolve().parents and not dest.is_symlink(), "Use a private location"
    )
    obj, _ = render()
    write(dest / "local4_private.json", obj)
    write(dest / "local4_bound.json", manifest(obj))
    print("Bound offline input", sha(enc(obj)), manifest(obj)["supervised_tokens_per_epoch"])
