# Addendum 6 · H4-B boundary

All endpoints use the frozen GSM8K test order of 1,319 questions. Sampled accuracy averages eight correctness indicators per question.

## Boundary decisions

| Shape (parents, solutions, epochs) | Seed 17 correct by learning rate | Boundary rate |
|---|---|---:|
| (512, 1, 2) | 1e-06 = 861/1319, 3e-06 = 884/1319, 1e-05 = 866/1319, 3e-05 = 673/1319 | Closed |
| (4096, 1, 2) | 1e-06 = 952/1319, 3e-06 = 969/1319, 1e-05 = 927/1319, 3e-05 = 761/1319 | Closed |
| (512, 8, 2) | 1e-06 = 932/1319, 3e-06 = 935/1319, 1e-05 = 871/1319, 3e-05 = 661/1319 | Closed |
| (512, 1, 16) | 1e-06 = 806/1319, 3e-06 = 866/1319, 1e-05 = 780/1319, 3e-05 = 447/1319 | Closed |

## Predictions with complete inputs

| Supported | Unsupported |
|---|---|
| H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k, U1-a, U1-b, T1-a, T1-b, H4-b, H4-c, H4-d, H4-e, H4-g, H4-h | H3-b, T1-c, H4-a, H4-f |

[Frozen analysis](ANALYSIS.json) includes paired confidence intervals and full-test selection bounds where inputs are complete. [Prediction decisions](PREDICTIONS.json) apply the direction recorded before training. [Block inventory](BLOCK.json) identifies the released endpoints and any boundary decisions.
