"""Reproduce the E1 seed-17 contrasts and per-target-token NLL from the public packets."""
import argparse
import json
import math
from pathlib import Path
import re
import zipfile

from analysis.p012_registered import bootstrap_delta, differences
from reports.p012_20261111.amendment11_minimum_review_v1.compute_d import outcomes


def summary(labels):
    correct = sum(labels.values())
    return {"correct": correct, "total": len(labels), "accuracy_pct": 100 * correct / len(labels)}


def verify_curve(path):
    with zipfile.ZipFile(path) as packet:
        curve = json.loads(packet.read("training/NLL.json"))
        buckets = json.loads(packet.read("training/NLL_BUCKETS.json"))
        state = json.loads(packet.read("training/checkpoint/trainer_state.json"))
    sizes = {"train": 0, "held": 0}
    tokens = {"train": {}, "held": {}}
    for name, bucket in buckets.items():
        group = bucket["group"]
        length = int(re.fullmatch(group + r"_t(\d+)", name)[1])
        assert length * bucket["rows"] == bucket["target_tokens"]
        sizes[group] += bucket["rows"]
        tokens[group][name] = bucket["target_tokens"]
    assert sizes == {"train": 512, "held": 500}
    losses = {}
    for event in state["log_history"]:
        for key, value in event.items():
            if key.startswith("eval_") and key.endswith("_loss"):
                bucket = key[5:-5]
                assert bucket in buckets
                slot = (event["step"], bucket)
                assert losses.setdefault(slot, value) == value
    expected = list(range(0, 1025, 64))
    assert state["global_step"] == state["max_steps"] == 1024
    assert [row["step"] for row in curve] == expected
    assert [row["epoch"] for row in curve] == list(range(17))
    assert set(losses) == {(step, name) for step in expected for name in buckets}
    for row in curve:
        for group, weights in tokens.items():
            weighted = math.fsum(losses[row["step"], name] * count for name, count in weights.items())
            assert math.isclose(weighted / sum(weights.values()), row[group + "_nll_per_target_token"],
                                rel_tol=1e-12, abs_tol=1e-14)
    return curve


def paired(high, low):
    return bootstrap_delta(differences(high, low))


def setting(reports, model, task, *, main_packets=None):
    original = reports / f"tier1_{model}_{task}_s17_v1"
    if main_packets is None:
        main_packets = {arm: original / f"{arm}_evidence.zip" for arm in ("L", "P", "R")}
    if set(main_packets) != {"L", "P", "R"}:
        raise ValueError("E1 requires the L, P and R reference endpoints")
    main = {arm: outcomes(path) for arm, path in main_packets.items()}
    group = reports / "amendment11_e1_s17_v1"

    def packet(problems, epochs):
        return group / f"a11_e1_{model}_{task}_p{problems}_k1_e{epochs}_s17_v1_greedy_v1.zip"

    labels = {e: outcomes(packet(512, e)) for e in (1, 4, 8)}
    labels.update({2: main["L"], 16: main["R"]})
    n = 1319 if task == "gsm8k" else 5000
    assert len(main["L"]) == n and all(scores.keys() == main["L"].keys() for scores in labels.values())
    pct = {e: summary(scores)["accuracy_pct"] for e, scores in sorted(labels.items())}
    best = [e for e, score in pct.items() if score == max(pct.values())]

    budget = [main["P"], outcomes(packet(2048, 4)), outcomes(packet(1024, 8)), main["R"]]
    changes = [paired(high, low) for high, low in zip(budget[1:], budget)]
    repeat = packet(512, 16)
    repeated = outcomes(repeat)
    curve = verify_curve(repeat)
    held = [row["held_nll_per_target_token"] for row in curve]
    minimum = held.index(min(held))

    return {
        "fixed_512_epochs": pct, "best_epochs": best,
        "E1-a": bool(set(best) & {2, 4}) and pct[8] < pct[2] and pct[16] < pct[2],
        "R_prime": summary(repeated), "original_R": summary(main["R"]),
        "R_prime_minus_R": paired(repeated, main["R"]), "loss_curve": curve,
        "held_minimum_epoch": minimum,
        "held_epoch16_increase_from_minimum_pct": 100 * (held[16] / held[minimum] - 1),
        "E1-b": minimum <= 4 and held[16] >= 1.1 * held[minimum],
        "equal_budget_accuracy_pct": [summary(scores)["accuracy_pct"] for scores in budget],
        "consecutive_equal_budget_changes": changes, "E1-c": all(c["delta_pp"] <= 1 for c in changes),
        "additional_paired_contrasts": {
            "epoch1_minus_epoch2": paired(labels[1], main["L"]),
            "epoch4_minus_epoch2": paired(labels[4], main["L"]),
            "p2048_k1_e4_minus_L": paired(budget[1], main["L"]),
        },
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reports", type=Path, default=Path("reports/p012_20261111"))
    root = cli.parse_args().reports
    settings = (("llama_instruct", "gsm8k"), ("qwen_instruct", "math"))
    results = {f"{m}_{t}": setting(root, m, t) for m, t in settings}
    print(json.dumps({"group": "e1", "seed": 17, "results": results}, indent=2))
