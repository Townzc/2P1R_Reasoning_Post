# B · Two and four solutions per training question

Qwen2.5-1.5B-Instruct answered the same 1,572 LogiQA test questions greedily. The primary metric uses the strict boxed-letter rule. The owner authorized this block after observing the seed-17 L, P and R results.

| Arm / training seed | Strict correct | Tolerant correct | Length limit | Finished unboxed | Finished | Strict accuracy among finished | Tolerant accuracy among finished | Mean output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [L / 17](../amendment11_b3_corrected_qwen_s17_v1/L.zip) | 675 (42.94%) | 675 (42.94%) | 132 | 0 | 1440 | 46.88% | 46.88% | 1,062.74 |
| [P / 17](../amendment11_b3_corrected_qwen_s17_v1/P.zip) | 761 (48.41%) | 761 (48.41%) | 51 | 0 | 1521 | 50.03% | 50.03% | 951.10 |
| [S2 / 17](seed17/S2.zip) | 773 (49.17%) | 773 (49.17%) | 69 | 0 | 1503 | 51.43% | 51.43% | 1,013.31 |
| [S4 / 17](seed17/S4.zip) | 765 (48.66%) | 765 (48.66%) | 84 | 0 | 1488 | 51.41% | 51.41% | 1,064.39 |

## Paired differences

| Contrast | Training seed | All, strict (pp) | All, tolerant (pp) | Both finished | Both finished, strict (pp) | Both finished, tolerant (pp) |
|---|---|---:|---:|---:|---:|---:|
| S2 − P | 17 | +0.76 [-1.78, +3.31] | +0.76 [-1.78, +3.31] | 1464 | +1.37 [-1.23, +4.03] | +1.37 [-1.23, +4.03] |
| S4 − P | 17 | +0.25 [-2.29, +2.80] | +0.25 [-2.29, +2.80] | 1451 | +1.31 [-1.24, +3.93] | +1.31 [-1.24, +3.93] |
| S4 − L | 17 | +5.73 [+3.12, +8.46] | +5.73 [+3.12, +8.46] | 1381 | +4.92 [+2.03, +7.82] | +4.92 [+2.03, +7.82] |
| S2 − S4 | 17 | +0.51 [-1.91, +2.93] | +0.51 [-1.91, +2.93] | 1435 | +0.00 [-2.58, +2.51] | +0.00 [-2.58, +2.51] |

The intervals use the registered question-level paired bootstrap.

P, S2 and S4 each received 8,192 sample presentations across 1,024 updates. Comparisons within 3 percentage points fall below the registered magnitude threshold.

## Registered decisions

| Prediction | Result |
|---|---|
| B-1 · S2 − P falls short of the registered difference criterion | Met |
| B-2 · S4 − P falls short of the registered difference criterion | Met |
| B-3 · S4 − L is at least 3 points with an interval excluding zero | Met |
| B-4 · S2 accuracy is at least S4 accuracy | Met |

[Full calculations](B_ANALYSIS.json) · [Frozen predictions and interpretation](https://github.com/Townzc/2P1R_Reasoning_Post/blob/faf95e07/audit/claude/20261203i/P012_AMENDMENT_11_ADDENDUM_5.md).
