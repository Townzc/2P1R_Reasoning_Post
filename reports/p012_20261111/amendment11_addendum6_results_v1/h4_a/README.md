# Addendum 6 · H4-A

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.2-1B | L | 17 | 1e-06 | greedy | 136 / 1,319 | 10.31% | 302 | 175 | 11.21% | 1064.20 | 0.61662 |
| Llama-3.2-1B | P | 17 | 1e-06 | greedy | 300 / 1,319 | 22.74% | 21 | 21 | 23.11% | 209.53 | 0.43835 |
| Llama-3.2-1B | K8 | 17 | 1e-06 | greedy | 271 / 1,319 | 20.55% | 16 | 16 | 20.80% | 191.96 | 0.41351 |
| Llama-3.2-1B | R | 17 | 1e-06 | greedy | 146 / 1,319 | 11.07% | 5 | 27 | 11.11% | 168.74 | 0.02146 |
| Llama-3.2-1B | L | 17 | 3e-06 | greedy | 198 / 1,319 | 15.01% | 39 | 43 | 15.47% | 265.69 | 0.45302 |
| Llama-3.2-1B | P | 17 | 3e-06 | greedy | 380 / 1,319 | 28.81% | 6 | 7 | 28.94% | 159.29 | 0.32266 |
| Llama-3.2-1B | K8 | 17 | 3e-06 | greedy | 341 / 1,319 | 25.85% | 9 | 9 | 26.03% | 171.49 | 0.29394 |
| Llama-3.2-1B | R | 17 | 3e-06 | greedy | 186 / 1,319 | 14.10% | 4 | 18 | 14.14% | 152.71 | 0.00060 |
| Llama-3.2-1B | L | 17 | 1e-05 | greedy | 204 / 1,319 | 15.47% | 20 | 30 | 15.70% | 209.26 | 0.29208 |
| Llama-3.2-1B | P | 17 | 1e-05 | greedy | 404 / 1,319 | 30.63% | 7 | 7 | 30.79% | 163.04 | 0.24462 |
| Llama-3.2-1B | K8 | 17 | 1e-05 | greedy | 324 / 1,319 | 24.56% | 7 | 7 | 24.70% | 162.69 | 0.24280 |
| Llama-3.2-1B | R | 17 | 1e-05 | greedy | 178 / 1,319 | 13.50% | 4 | 12 | 13.54% | 145.49 | 0.00020 |
| Llama-3.2-1B | L | 17 | 3e-05 | greedy | 160 / 1,319 | 12.13% | 22 | 22 | 12.34% | 203.75 | 0.28816 |
| Llama-3.2-1B | P | 17 | 3e-05 | greedy | 360 / 1,319 | 27.29% | 8 | 8 | 27.46% | 165.49 | 0.24832 |
| Llama-3.2-1B | K8 | 17 | 3e-05 | greedy | 237 / 1,319 | 17.97% | 9 | 9 | 18.09% | 167.14 | 0.25048 |
| Llama-3.2-1B | R | 17 | 3e-05 | greedy | 119 / 1,319 | 9.02% | 4 | 4 | 9.05% | 139.54 | 0.00019 |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k, U1-a, T1-a, T1-b, H4-b, H4-c, H4-d | H3-b, T1-c, H4-a |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
