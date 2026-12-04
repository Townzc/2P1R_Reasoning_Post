# A · Second training seed

Qwen2.5-1.5B-Instruct answered the same 1,572 LogiQA test questions greedily. The primary metric uses the strict boxed-letter rule. The owner authorized this block after observing the seed-17 L, P and R results.

| Arm / training seed | Strict correct | Tolerant correct | Length limit | Finished unboxed | Finished | Strict accuracy among finished | Tolerant accuracy among finished | Mean output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [L / 17](../amendment11_b3_corrected_qwen_s17_v1/L.zip) | 675 (42.94%) | 675 (42.94%) | 132 | 0 | 1440 | 46.88% | 46.88% | 1,062.74 |
| [P / 17](../amendment11_b3_corrected_qwen_s17_v1/P.zip) | 761 (48.41%) | 761 (48.41%) | 51 | 0 | 1521 | 50.03% | 50.03% | 951.10 |
| [R / 17](../amendment11_b3_corrected_qwen_s17_v1/R.zip) | 729 (46.37%) | 730 (46.44%) | 70 | 3 | 1502 | 48.54% | 48.60% | 1,328.15 |
| [L / 29](seed29/L.zip) | 666 (42.37%) | 666 (42.37%) | 169 | 0 | 1403 | 47.47% | 47.47% | 1,138.93 |
| [P / 29](seed29/P.zip) | 789 (50.19%) | 789 (50.19%) | 47 | 0 | 1525 | 51.74% | 51.74% | 955.43 |
| [R / 29](seed29/R.zip) | 683 (43.45%) | 683 (43.45%) | 94 | 2 | 1478 | 46.21% | 46.21% | 1,384.78 |

## Paired differences

| Contrast | Training seed | All, strict (pp) | All, tolerant (pp) | Both finished | Both finished, strict (pp) | Both finished, tolerant (pp) |
|---|---|---:|---:|---:|---:|---:|
| P − L | 17 | +5.47 [+2.74, +8.21] | +5.47 [+2.74, +8.21] | 1406 | +2.92 [+0.07, +5.76] | +2.92 [+0.07, +5.76] |
| P − L | 29 | +7.82 [+5.15, +10.50] | +7.82 [+5.15, +10.50] | 1374 | +5.39 [+2.55, +8.30] | +5.39 [+2.55, +8.30] |
| P − L | 17 and 29 mean | +6.65 [+4.61, +8.72] | +6.65 [+4.61, +8.72] | 1273 | +4.60 [+2.32, +6.83] | +4.60 [+2.32, +6.83] |
| R − L | 17 | +3.44 [+0.64, +6.30] | +3.50 [+0.70, +6.36] | 1390 | +2.23 [-0.65, +5.18] | +2.23 [-0.65, +5.18] |
| R − L | 29 | +1.08 [-1.65, +3.88] | +1.08 [-1.65, +3.88] | 1347 | -0.59 [-3.56, +2.38] | -0.59 [-3.56, +2.38] |
| R − L | 17 and 29 mean | +2.26 [+0.22, +4.36] | +2.29 [+0.25, +4.39] | 1245 | +0.60 [-1.73, +2.97] | +0.60 [-1.73, +2.97] |
| P − R | 17 | +2.04 [-0.76, +4.83] | +1.97 [-0.83, +4.77] | 1465 | +1.91 [-1.02, +4.85] | +1.84 [-1.09, +4.78] |
| P − R | 29 | +6.74 [+4.01, +9.54] | +6.74 [+4.01, +9.54] | 1447 | +6.29 [+3.46, +9.12] | +6.29 [+3.46, +9.12] |
| P − R | 17 and 29 mean | +4.39 [+2.32, +6.42] | +4.36 [+2.29, +6.39] | 1376 | +4.14 [+2.03, +6.29] | +4.11 [+2.00, +6.25] |

The intervals use the registered question-level paired bootstrap.

For the two-seed comparison, we averaged the seed-specific differences on each question before resampling. The secondary subset requires both arms to have finished at each of the two seeds. A registered significant difference requires matching signs at both seeds, an absolute mean difference of at least 3 points, and a 95% interval excluding zero.

## Registered decisions

| Prediction | Result |
|---|---|
| A-1 · P exceeds L at seed 29 | Met |
| A-2 · P − L clears the two-seed magnitude, interval and sign criteria | Met |
| A-3 · R exceeds L at seed 29 | Met |
| A-4 · R − L is positive and clears all three two-seed criteria | Unmet |
| A-5 · P − R clears all three two-seed criteria | Met |
| A-6 · At least 5% of L responses at seed 29 reach the length limit | Met |

[Full calculations](A_ANALYSIS.json) · [Frozen predictions and interpretation](https://github.com/Townzc/2P1R_Reasoning_Post/blob/faf95e07/audit/claude/20261203i/P012_AMENDMENT_11_ADDENDUM_5.md).
