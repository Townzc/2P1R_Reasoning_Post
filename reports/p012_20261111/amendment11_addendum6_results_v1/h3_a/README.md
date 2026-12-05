# Addendum 6 · H3-A

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.2-1B-Instruct | L | 17 | 1e-06 | greedy | 583 / 1,319 | 44.20% | 28 | 59 | 45.16% | 238.05 | 0.35257 |
| Llama-3.2-1B-Instruct | L | 17 | 1e-06 | sampled | 4,081 / 10,552 | 38.68% | 58 | 487 | 38.89% | 175.89 | 0.35257 |
| Llama-3.2-1B-Instruct | P | 17 | 1e-06 | greedy | 715 / 1,319 | 54.21% | 13 | 15 | 54.75% | 190.97 | 0.29043 |
| Llama-3.2-1B-Instruct | P | 17 | 1e-06 | sampled | 5,316 / 10,552 | 50.38% | 35 | 101 | 50.55% | 168.80 | 0.29043 |
| Llama-3.2-1B-Instruct | K8 | 17 | 1e-06 | greedy | 713 / 1,319 | 54.06% | 17 | 19 | 54.76% | 200.86 | 0.27977 |
| Llama-3.2-1B-Instruct | K8 | 17 | 1e-06 | sampled | 5,280 / 10,552 | 50.04% | 54 | 110 | 50.30% | 175.23 | 0.27977 |
| Llama-3.2-1B-Instruct | R | 17 | 1e-06 | greedy | 567 / 1,319 | 42.99% | 9 | 36 | 43.28% | 184.93 | 0.00081 |
| Llama-3.2-1B-Instruct | R | 17 | 1e-06 | sampled | 4,285 / 10,552 | 40.61% | 64 | 301 | 40.86% | 185.45 | 0.00081 |

## First-step smoke check

| Arm | Expected loss | Observed loss | Absolute difference |
|---|---:|---:|---:|
| L | 0.5956 | 0.5956 | 0.0000 |
| P | 0.4926 | 0.4926 | 0.0000 |
| K8 | 0.6894 | 0.6894 | 0.0000 |
| R | 0.5956 | 0.5956 | 0.0000 |

The registered tolerance is 0.0002.

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c | H3-b |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
