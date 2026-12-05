# Addendum 6 · H1/H2 retained checkpoints

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.2-1B-Instruct | L | 17 | 3e-06 | greedy (released reference) | 653 / 1,319 | 49.51% | 12 | 18 | 49.96% | 187.98 | 0.24449 |
| Llama-3.2-1B-Instruct | L | 17 | 3e-06 | sampled | 4,939 / 10,552 | 46.81% | 36 | 133 | 46.97% | 165.60 | 0.24449 |
| Llama-3.2-1B-Instruct | P | 17 | 3e-06 | greedy (released reference) | 711 / 1,319 | 53.90% | 21 | 22 | 54.78% | 212.66 | 0.20858 |
| Llama-3.2-1B-Instruct | P | 17 | 3e-06 | sampled | 5,554 / 10,552 | 52.63% | 60 | 83 | 52.94% | 178.21 | 0.20858 |
| Llama-3.2-1B-Instruct | K8 | 17 | 3e-06 | greedy (released reference) | 727 / 1,319 | 55.12% | 20 | 20 | 55.97% | 210.30 | 0.21916 |
| Llama-3.2-1B-Instruct | K8 | 17 | 3e-06 | sampled | 5,428 / 10,552 | 51.44% | 38 | 51 | 51.63% | 167.72 | 0.21916 |
| Llama-3.2-1B-Instruct | R | 17 | 3e-06 | greedy (released reference) | 628 / 1,319 | 47.61% | 8 | 13 | 47.90% | 175.88 | 0.00017 |
| Llama-3.2-1B-Instruct | R | 17 | 3e-06 | sampled | 4,943 / 10,552 | 46.84% | 43 | 113 | 47.04% | 168.97 | 0.00017 |
| Llama-3.2-1B-Instruct | L | 17 | 1e-05 | greedy (released reference) | 605 / 1,319 | 45.87% | 7 | 9 | 46.11% | 171.91 | 0.15036 |
| Llama-3.2-1B-Instruct | L | 17 | 1e-05 | sampled | 4,680 / 10,552 | 44.35% | 12 | 62 | 44.40% | 155.19 | 0.15036 |
| Llama-3.2-1B-Instruct | P | 17 | 1e-05 | greedy (released reference) | 678 / 1,319 | 51.40% | 4 | 4 | 51.56% | 159.16 | 0.16185 |
| Llama-3.2-1B-Instruct | P | 17 | 1e-05 | sampled | 5,334 / 10,552 | 50.55% | 14 | 16 | 50.62% | 153.85 | 0.16185 |
| Llama-3.2-1B-Instruct | K8 | 17 | 1e-05 | greedy (released reference) | 602 / 1,319 | 45.64% | 13 | 12 | 46.09% | 187.20 | 0.19387 |
| Llama-3.2-1B-Instruct | K8 | 17 | 1e-05 | sampled | 4,586 / 10,552 | 43.46% | 52 | 54 | 43.68% | 170.32 | 0.19387 |
| Llama-3.2-1B-Instruct | R | 17 | 1e-05 | greedy (released reference) | 444 / 1,319 | 33.66% | 3 | 8 | 33.74% | 147.54 | 0.00011 |
| Llama-3.2-1B-Instruct | R | 17 | 1e-05 | sampled | 3,712 / 10,552 | 35.18% | 15 | 48 | 35.23% | 143.22 | 0.00011 |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k | H3-b |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
