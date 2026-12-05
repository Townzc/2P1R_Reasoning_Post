# Addendum 6 · T1

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.2-1B-Instruct | (2048, 2, 2) | 17 | 3e-06 | greedy | 725 / 1,319 | 54.97% | 15 | 15 | 55.60% | 198.06 | 0.20708 |
| Llama-3.2-1B-Instruct | (2048, 2, 2) | 17 | 3e-06 | sampled | 5,506 / 10,552 | 52.18% | 31 | 48 | 52.33% | 165.78 | 0.20708 |
| Llama-3.2-1B-Instruct | (1024, 4, 2) | 17 | 3e-06 | greedy | 725 / 1,319 | 54.97% | 23 | 24 | 55.94% | 220.15 | 0.21083 |
| Llama-3.2-1B-Instruct | (1024, 4, 2) | 17 | 3e-06 | sampled | 5,514 / 10,552 | 52.26% | 71 | 92 | 52.61% | 181.97 | 0.21083 |
| Llama-3.2-1B-Instruct | (2048, 1, 4) | 17 | 3e-06 | greedy | 662 / 1,319 | 50.19% | 21 | 25 | 51.00% | 218.78 | 0.05580 |
| Llama-3.2-1B-Instruct | (2048, 1, 4) | 17 | 3e-06 | sampled | 5,232 / 10,552 | 49.58% | 71 | 113 | 49.92% | 188.03 | 0.05580 |
| Llama-3.2-1B-Instruct | (1024, 1, 8) | 17 | 3e-06 | greedy | 596 / 1,319 | 45.19% | 11 | 19 | 45.57% | 188.05 | 0.00098 |
| Llama-3.2-1B-Instruct | (1024, 1, 8) | 17 | 3e-06 | sampled | 4,865 / 10,552 | 46.11% | 63 | 146 | 46.38% | 180.70 | 0.00098 |
| Llama-3.2-1B-Instruct | (2048, 2, 2) | 17 | 1e-05 | greedy | 689 / 1,319 | 52.24% | 4 | 4 | 52.40% | 159.97 | 0.17341 |
| Llama-3.2-1B-Instruct | (1024, 4, 2) | 17 | 1e-05 | greedy | 692 / 1,319 | 52.46% | 16 | 17 | 53.11% | 199.43 | 0.18283 |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k, U1-a, T1-a, T1-b | H3-b, T1-c |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
