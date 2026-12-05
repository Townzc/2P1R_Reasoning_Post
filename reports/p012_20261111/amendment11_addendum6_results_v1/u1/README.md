# Addendum 6 · U1

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

| Model | Arm | Seed | Learning rate | Evaluation | Correct / responses | Accuracy | Length caps | No boxed answer | Normally ended accuracy | Mean tokens | Last 64 steps mean loss |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.2-1B-Instruct | Untuned | 17 | — | greedy | 61 / 1,319 | 4.62% | 0 | 12 | 4.62% | 9.93 | — |
| Llama-3.2-1B-Instruct | Untuned | 17 | — | sampled | 460 / 10,552 | 4.36% | 0 | 349 | 4.36% | 15.86 | — |
| Qwen2.5-1.5B-Instruct | Untuned | 17 | — | greedy | 784 / 1,319 | 59.44% | 4 | 13 | 59.62% | 249.86 | — |
| Qwen2.5-1.5B-Instruct | Untuned | 17 | — | sampled | 5,817 / 10,552 | 55.13% | 10 | 322 | 55.18% | 224.75 | — |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k, U1-a | H3-b |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
