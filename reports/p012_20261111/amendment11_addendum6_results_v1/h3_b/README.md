# Addendum 6 · H3-B

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.2-1B-Instruct | L | 29 | 3e-06 | greedy | 658 / 1,319 | 49.89% | 11 | 19 | 50.31% | 183.87 | 0.24511 |
| Llama-3.2-1B-Instruct | L | 29 | 3e-06 | sampled | 5,060 / 10,552 | 47.95% | 52 | 188 | 48.19% | 169.80 | 0.24511 |
| Llama-3.2-1B-Instruct | P | 29 | 3e-06 | greedy | 724 / 1,319 | 54.89% | 19 | 19 | 55.69% | 209.37 | 0.21684 |
| Llama-3.2-1B-Instruct | P | 29 | 3e-06 | sampled | 5,592 / 10,552 | 52.99% | 47 | 67 | 53.23% | 171.64 | 0.21684 |
| Llama-3.2-1B-Instruct | K8 | 29 | 3e-06 | greedy | 705 / 1,319 | 53.45% | 25 | 26 | 54.48% | 226.16 | 0.22404 |
| Llama-3.2-1B-Instruct | K8 | 29 | 3e-06 | sampled | 5,455 / 10,552 | 51.70% | 40 | 57 | 51.89% | 168.56 | 0.22404 |
| Llama-3.2-1B-Instruct | R | 29 | 3e-06 | greedy | 618 / 1,319 | 46.85% | 15 | 38 | 47.39% | 194.49 | 0.00018 |
| Llama-3.2-1B-Instruct | R | 29 | 3e-06 | sampled | 4,873 / 10,552 | 46.18% | 66 | 216 | 46.47% | 176.98 | 0.00018 |
| Llama-3.2-1B-Instruct | L | 29 | 1e-06 | greedy | 574 / 1,319 | 43.52% | 30 | 62 | 44.53% | 240.88 | 0.35168 |
| Llama-3.2-1B-Instruct | L | 29 | 1e-06 | sampled | 4,038 / 10,552 | 38.27% | 45 | 589 | 38.43% | 167.74 | 0.35168 |
| Llama-3.2-1B-Instruct | P | 29 | 1e-06 | greedy | 711 / 1,319 | 53.90% | 15 | 17 | 54.52% | 196.62 | 0.29776 |
| Llama-3.2-1B-Instruct | P | 29 | 1e-06 | sampled | 5,424 / 10,552 | 51.40% | 35 | 100 | 51.57% | 165.47 | 0.29776 |
| Llama-3.2-1B-Instruct | K8 | 29 | 1e-06 | greedy | 702 / 1,319 | 53.22% | 15 | 18 | 53.83% | 192.86 | 0.28540 |
| Llama-3.2-1B-Instruct | K8 | 29 | 1e-06 | sampled | 5,260 / 10,552 | 49.85% | 42 | 93 | 50.05% | 168.08 | 0.28540 |
| Llama-3.2-1B-Instruct | R | 29 | 1e-06 | greedy | 536 / 1,319 | 40.64% | 22 | 51 | 41.33% | 227.07 | 0.00082 |
| Llama-3.2-1B-Instruct | R | 29 | 1e-06 | sampled | 4,313 / 10,552 | 40.87% | 85 | 364 | 41.21% | 194.74 | 0.00082 |
| Llama-3.2-1B-Instruct | L | 29 | 1e-05 | greedy | 623 / 1,319 | 47.23% | 7 | 14 | 47.48% | 165.78 | 0.15384 |
| Llama-3.2-1B-Instruct | L | 29 | 1e-05 | sampled | 4,746 / 10,552 | 44.98% | 28 | 95 | 45.09% | 156.14 | 0.15384 |
| Llama-3.2-1B-Instruct | P | 29 | 1e-05 | greedy | 699 / 1,319 | 52.99% | 8 | 8 | 53.32% | 169.86 | 0.16720 |
| Llama-3.2-1B-Instruct | P | 29 | 1e-05 | sampled | 5,289 / 10,552 | 50.12% | 27 | 35 | 50.25% | 158.74 | 0.16720 |
| Llama-3.2-1B-Instruct | K8 | 29 | 1e-05 | greedy | 604 / 1,319 | 45.79% | 14 | 14 | 46.28% | 191.02 | 0.19639 |
| Llama-3.2-1B-Instruct | K8 | 29 | 1e-05 | sampled | 4,618 / 10,552 | 43.76% | 23 | 29 | 43.86% | 156.75 | 0.19639 |
| Llama-3.2-1B-Instruct | R | 29 | 1e-05 | greedy | 482 / 1,319 | 36.54% | 2 | 4 | 36.60% | 145.68 | 0.00011 |
| Llama-3.2-1B-Instruct | R | 29 | 1e-05 | sampled | 3,773 / 10,552 | 35.76% | 7 | 24 | 35.78% | 143.20 | 0.00011 |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-k | H3-b |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
