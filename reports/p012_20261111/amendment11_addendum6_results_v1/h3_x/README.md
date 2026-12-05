# Addendum 6 · H3-X

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.2-1B-Instruct | P | 17 | 3e-07 | greedy | 681 / 1,319 | 51.63% | 14 | 28 | 52.18% | 196.07 | 0.34066 |
| Llama-3.2-1B-Instruct | P | 17 | 3e-07 | sampled | 4,716 / 10,552 | 44.69% | 28 | 227 | 44.81% | 165.38 | 0.34066 |
| Llama-3.2-1B-Instruct | P | 29 | 3e-07 | greedy | 686 / 1,319 | 52.01% | 14 | 27 | 52.57% | 196.84 | 0.34761 |
| Llama-3.2-1B-Instruct | P | 29 | 3e-07 | sampled | 4,736 / 10,552 | 44.88% | 29 | 247 | 45.01% | 165.66 | 0.34761 |

## Boundary decisions

| Shape (parents, solutions, epochs) | Seed 17 correct by learning rate | Boundary rate |
|---|---|---:|
| (512, 1, 2) | 1e-06 = 583/1319, 3e-06 = 653/1319 | Closed |
| (4096, 1, 2) | 1e-06 = 715/1319, 3e-06 = 711/1319 | 3e-07 |
| (512, 8, 2) | 1e-06 = 713/1319, 3e-06 = 727/1319 | Closed |
| (512, 1, 16) | 1e-06 = 567/1319, 3e-06 = 628/1319 | Closed |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-h, H3-i, H3-j, H3-k | H3-b |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
