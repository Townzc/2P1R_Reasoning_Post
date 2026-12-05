# Addendum 6 · H4-A boundary

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

## Boundary decisions

| Shape (parents, solutions, epochs) | Seed 17 correct by learning rate | Boundary rate |
|---|---|---:|
| (512, 1, 2) | 1e-06 = 136/1319, 3e-06 = 198/1319, 1e-05 = 204/1319, 3e-05 = 160/1319 | Closed |
| (4096, 1, 2) | 1e-06 = 300/1319, 3e-06 = 380/1319, 1e-05 = 404/1319, 3e-05 = 360/1319 | Closed |
| (512, 8, 2) | 1e-06 = 271/1319, 3e-06 = 341/1319, 1e-05 = 324/1319, 3e-05 = 237/1319 | Closed |
| (512, 1, 16) | 1e-06 = 146/1319, 3e-06 = 186/1319, 1e-05 = 178/1319, 3e-05 = 119/1319 | Closed |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k, U1-a, T1-a, T1-b, H4-b, H4-c, H4-d | H3-b, T1-c, H4-a |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
