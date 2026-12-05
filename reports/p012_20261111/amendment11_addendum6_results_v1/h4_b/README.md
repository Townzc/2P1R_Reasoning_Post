# Addendum 6 · H4-B

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen2.5-1.5B-Instruct | L | 17 | 1e-06 | greedy | 861 / 1,319 | 65.28% | 20 | 22 | 66.28% | 225.97 | 0.33883 |
| Qwen2.5-1.5B-Instruct | P | 17 | 1e-06 | greedy | 952 / 1,319 | 72.18% | 7 | 9 | 72.56% | 187.30 | 0.27315 |
| Qwen2.5-1.5B-Instruct | K8 | 17 | 1e-06 | greedy | 932 / 1,319 | 70.66% | 5 | 8 | 70.93% | 179.52 | 0.26875 |
| Qwen2.5-1.5B-Instruct | R | 17 | 1e-06 | greedy | 806 / 1,319 | 61.11% | 5 | 13 | 61.34% | 181.98 | 0.01892 |
| Qwen2.5-1.5B-Instruct | L | 17 | 3e-06 | greedy | 884 / 1,319 | 67.02% | 2 | 4 | 67.12% | 169.99 | 0.26724 |
| Qwen2.5-1.5B-Instruct | P | 17 | 3e-06 | greedy | 969 / 1,319 | 73.46% | 13 | 13 | 74.20% | 204.41 | 0.21371 |
| Qwen2.5-1.5B-Instruct | K8 | 17 | 3e-06 | greedy | 935 / 1,319 | 70.89% | 1 | 4 | 70.94% | 167.74 | 0.21705 |
| Qwen2.5-1.5B-Instruct | R | 17 | 3e-06 | greedy | 866 / 1,319 | 65.66% | 3 | 11 | 65.81% | 174.04 | 0.00012 |
| Qwen2.5-1.5B-Instruct | L | 17 | 1e-05 | greedy (released reference) | 866 / 1,319 | 65.66% | 1 | 10 | 65.71% | 168.77 | 0.15889 |
| Qwen2.5-1.5B-Instruct | P | 17 | 1e-05 | greedy (released reference) | 927 / 1,319 | 70.28% | 8 | 8 | 70.71% | 187.88 | 0.15235 |
| Qwen2.5-1.5B-Instruct | K8 | 17 | 1e-05 | greedy | 871 / 1,319 | 66.03% | 6 | 6 | 66.34% | 183.81 | 0.17988 |
| Qwen2.5-1.5B-Instruct | R | 17 | 1e-05 | greedy | 780 / 1,319 | 59.14% | 7 | 13 | 59.45% | 179.29 | 0.00009 |
| Qwen2.5-1.5B-Instruct | L | 17 | 3e-05 | greedy | 673 / 1,319 | 51.02% | 15 | 15 | 51.61% | 210.33 | 0.14954 |
| Qwen2.5-1.5B-Instruct | P | 17 | 3e-05 | greedy | 761 / 1,319 | 57.70% | 1 | 2 | 57.74% | 165.59 | 0.14948 |
| Qwen2.5-1.5B-Instruct | K8 | 17 | 3e-05 | greedy | 661 / 1,319 | 50.11% | 13 | 13 | 50.61% | 204.36 | 0.17640 |
| Qwen2.5-1.5B-Instruct | R | 17 | 3e-05 | greedy | 447 / 1,319 | 33.89% | 7 | 7 | 34.07% | 168.32 | 0.00010 |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k, U1-a, U1-b, T1-a, T1-b, H4-b, H4-c, H4-d, H4-e, H4-g, H4-h | H3-b, T1-c, H4-a, H4-f |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
