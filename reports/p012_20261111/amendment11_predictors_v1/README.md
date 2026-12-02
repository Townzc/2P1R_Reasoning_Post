# A11 predictor reconciliation

The 26 held-out A8 endpoints include 49,018 greedy responses.
The registered outcome reader checks unique IDs and Boolean verdicts. The analysis binds raw generations and labels to their original packets and reconstructs the four calibration points from seeds 17 and 29. Each endpoint has equal weight. The hit bands are 4 pp for GSM8K and 2.5 pp for MATH.

| Group | Predictor | Hits | MAE (pp) | RMSE (pp) | Errors >5 pp |
|---|---|---:|---:|---:|---:|
| All | formula | 20/26 | 2.10 | 2.67 | 1 |
| All | c=b | 22/26 | 1.74 | 2.34 | 1 |
| All | c=s | 7/26 | 4.96 | 5.89 | 10 |
| All | constant_L | 8/26 | 8.08 | 10.97 | 14 |
| All | constant_P | 17/26 | 3.92 | 5.43 | 7 |
| All | nearest | 20/26 | 3.37 | 5.03 | 5 |
| A | formula | 7/10 | 2.50 | 2.94 | 0 |
| A | c=b | 9/10 | 1.87 | 2.29 | 0 |
| A | c=s | 3/10 | 6.04 | 7.34 | 5 |
| A | constant_L | 1/10 | 14.38 | 16.53 | 9 |
| A | constant_P | 3/10 | 7.01 | 8.19 | 6 |
| A | nearest | 5/10 | 5.42 | 7.06 | 4 |
| B | formula | 6/7 | 2.16 | 2.49 | 0 |
| B | c=b | 6/7 | 1.85 | 2.30 | 0 |
| B | c=s | 2/7 | 4.57 | 5.23 | 3 |
| B | constant_L | 4/7 | 3.48 | 4.18 | 2 |
| B | constant_P | 6/7 | 2.17 | 2.68 | 0 |
| B | nearest | 7/7 | 1.73 | 2.08 | 0 |
| C | formula | 4/5 | 1.67 | 2.20 | 0 |
| C | c=b | 4/5 | 1.36 | 2.02 | 0 |
| C | c=s | 2/5 | 3.66 | 4.17 | 1 |
| C | constant_L | 3/5 | 2.58 | 2.96 | 0 |
| C | constant_P | 5/5 | 1.61 | 1.82 | 0 |
| C | nearest | 5/5 | 1.43 | 1.63 | 0 |
| T | formula | 3/4 | 1.50 | 2.81 | 1 |
| T | c=b | 3/4 | 1.71 | 2.83 | 1 |
| T | c=s | 0/4 | 4.56 | 4.60 | 1 |
| T | constant_L | 0/4 | 7.22 | 7.54 | 3 |
| T | constant_P | 3/4 | 2.12 | 2.77 | 1 |
| T | nearest | 3/4 | 3.50 | 5.40 | 1 |

The original endpoints give c=b RMSE 2.335090544 pp. Using the 26 residuals as printed in Claude’s four audit tables gives 2.333870176 pp. Every printed residual matches its full-precision counterpart within 0.005 pp. Rounding at the reporting stage therefore gives 2.34 pp from original endpoints and 2.33 pp from the tables. All other quoted hit counts, MAEs and RMSEs agree at the published precision. The c=b predictor has the smallest pooled MAE and RMSE among the six predictors.

Each cell, nearest-anchor tie, calibration endpoint, table digest and full-precision statistic is in `RESULTS.json`. Reproduce with `python -m analysis.p012_a11_predictors NEW_OUTPUT.json`.
