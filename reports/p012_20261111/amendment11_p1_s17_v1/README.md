# P1 small-problem ladders

All new runs use the reviewed A800 checkout at `7351c9bb`. Each prefix has one solution per question, two epochs and eight examples per update. The 512 and 4,096 anchors come from the original main grid. The Qwen × MATH analysis also uses the existing A800 B0 anchor.

## Qwen2.5-1.5B-Instruct × MATH

| Training questions | Updates | Correct / test questions | Accuracy | At the limit | Correct among normally ended | Mean output tokens |
|---|---|---|---|---|---|---|
| [0](a11_p1_qwen_instruct_math_base_s17_v1_greedy_v1.zip) | 0 | 2,596/5,000 | 51.92% | 260 (5.20%) | 2,596/4,740 (54.77%) | 675.3 |
| [16](a11_p1_qwen_instruct_math_p16_k1_e2_s17_v1_greedy_v1.zip) | 4 | 2,125/5,000 | 42.50% | 481 (9.62%) | 2,125/4,519 (47.02%) | 711.0 |
| [32](a11_p1_qwen_instruct_math_p32_k1_e2_s17_v1_greedy_v1.zip) | 8 | 1,454/5,000 | 29.08% | 580 (11.60%) | 1,454/4,420 (32.90%) | 762.5 |
| [64](a11_p1_qwen_instruct_math_p64_k1_e2_s17_v1_greedy_v1.zip) | 16 | 2,072/5,000 | 41.44% | 774 (15.48%) | 2,072/4,226 (49.03%) | 886.7 |
| [128](a11_p1_qwen_instruct_math_p128_k1_e2_s17_v1_greedy_v1.zip) | 32 | 2,168/5,000 | 43.36% | 535 (10.70%) | 2,168/4,465 (48.56%) | 698.3 |
| [256](a11_p1_qwen_instruct_math_p256_k1_e2_s17_v1_greedy_v1.zip) | 64 | 2,156/5,000 | 43.12% | 469 (9.38%) | 2,156/4,531 (47.58%) | 669.2 |
| [512](../tier1_qwen_instruct_math_s17_v1/L_evidence.zip) | 128 | 2,144/5,000 | 42.88% | 446 (8.92%) | 2,144/4,554 (47.08%) | 656.2 |
| [4,096](../tier1_qwen_instruct_math_s17_v1/P_evidence.zip) | 1024 | 2,147/5,000 | 42.94% | 497 (9.94%) | 2,147/4,503 (47.68%) | 695.0 |

| Paired contrast | Difference and 95% interval (pp) |
|---|---|
| 512 − 128 | -0.48 [-1.78, +0.76] |
| 512 − 64 | +1.44 [+0.08, +2.78] |
| 0 − 512 | +9.04 [+7.64, +10.46] |

The A800 B0 run supplies an independent 512-question anchor for this setting.

| Paired contrast using the A800 512 run | Difference and 95% interval (pp) |
|---|---|
| 512 − 64 | +1.72 [+0.34, +3.04] |
| 0 − 512 | +8.76 [+7.34, +10.22] |
| new − old 512 | +0.28 [-0.52, +1.08] |

## Llama-3.2-1B-Instruct × MATH

| Training questions | Updates | Correct / test questions | Accuracy | At the limit | Correct among normally ended | Mean output tokens |
|---|---|---|---|---|---|---|
| [0](a11_p1_llama_instruct_math_base_s17_v1_greedy_v1.zip) | 0 | 916/5,000 | 18.32% | 600 (12.00%) | 916/4,400 (20.82%) | 714.8 |
| [16](a11_p1_llama_instruct_math_p16_k1_e2_s17_v1_greedy_v1.zip) | 4 | 690/5,000 | 13.80% | 663 (13.26%) | 690/4,337 (15.91%) | 808.3 |
| [32](a11_p1_llama_instruct_math_p32_k1_e2_s17_v1_greedy_v1.zip) | 8 | 533/5,000 | 10.66% | 1,002 (20.04%) | 532/3,998 (13.31%) | 1061.6 |
| [64](a11_p1_llama_instruct_math_p64_k1_e2_s17_v1_greedy_v1.zip) | 16 | 1,064/5,000 | 21.28% | 777 (15.54%) | 1,064/4,223 (25.20%) | 870.8 |
| [128](a11_p1_llama_instruct_math_p128_k1_e2_s17_v1_greedy_v1.zip) | 32 | 1,362/5,000 | 27.24% | 631 (12.62%) | 1,361/4,369 (31.15%) | 778.4 |
| [256](a11_p1_llama_instruct_math_p256_k1_e2_s17_v1_greedy_v1.zip) | 64 | 1,354/5,000 | 27.08% | 523 (10.46%) | 1,354/4,477 (30.24%) | 722.7 |
| [512](../tier1_llama_instruct_math_s17_v1/L_evidence.zip) | 128 | 1,324/5,000 | 26.48% | 663 (13.26%) | 1,324/4,337 (30.53%) | 813.5 |
| [4,096](../tier1_llama_instruct_math_s17_v1/P_evidence.zip) | 1024 | 1,423/5,000 | 28.46% | 517 (10.34%) | 1,422/4,483 (31.72%) | 701.8 |

| Paired contrast | Difference and 95% interval (pp) |
|---|---|
| 512 − 128 | -0.76 [-1.96, +0.42] |
| 128 − 512 | +0.76 [-0.42, +1.96] |

## Llama-3.2-1B base × GSM8K

| Training questions | Updates | Correct / test questions | Accuracy | At the limit | Correct among normally ended | Mean output tokens |
|---|---|---|---|---|---|---|
| [0](a11_p1_llama_base_gsm8k_base_s17_v1_greedy_v1.zip) | 0 | 0/1,319 | 0.00% | 1,193 (90.45%) | 0/126 (0.00%) | 3717.5 |
| [16](a11_p1_llama_base_gsm8k_p16_k1_e2_s17_v1_greedy_v1.zip) | 4 | 18/1,319 | 1.36% | 1,277 (96.82%) | 3/42 (7.14%) | 3973.0 |
| [32](a11_p1_llama_base_gsm8k_p32_k1_e2_s17_v1_greedy_v1.zip) | 8 | 80/1,319 | 6.07% | 543 (41.17%) | 67/776 (8.63%) | 1792.4 |
| [64](a11_p1_llama_base_gsm8k_p64_k1_e2_s17_v1_greedy_v1.zip) | 16 | 109/1,319 | 8.26% | 155 (11.75%) | 102/1,164 (8.76%) | 606.4 |
| [128](a11_p1_llama_base_gsm8k_p128_k1_e2_s17_v1_greedy_v1.zip) | 32 | 143/1,319 | 10.84% | 1,017 (77.10%) | 29/302 (9.60%) | 3196.3 |
| [256](a11_p1_llama_base_gsm8k_p256_k1_e2_s17_v1_greedy_v1.zip) | 64 | 146/1,319 | 11.07% | 26 (1.97%) | 145/1,293 (11.21%) | 232.3 |
| [512](../tier1_llama_base_gsm8k_s17_v1/L_evidence.zip) | 128 | 214/1,319 | 16.22% | 11 (0.83%) | 214/1,308 (16.36%) | 183.1 |
| [4,096](../tier1_llama_base_gsm8k_s17_v1/P_evidence.zip) | 1024 | 405/1,319 | 30.71% | 2 (0.15%) | 405/1,317 (30.75%) | 148.3 |

| Paired contrast | Difference and 95% interval (pp) |
|---|---|
| 512 − 128 | +5.38 [+3.11, +7.66] |

Under the two-epoch recipe the training count and the number of updates change together. Each row count, training file SHA-256 and original output archive is bound in the analysis. [Prefix index](../amendment11_addendum4_review_v1/DATA.json).

## Registered predictions

| Prediction | Result |
|---|---|
| P1-b · Qwen Instruct MATH, 512 minus 64 is at most +2.5 points | Met |
| P1-c · Qwen Instruct MATH, untuned minus 512 is at least +3 points | Met |
| P1-a · Llama Instruct MATH, 128 minus 512 is at least −2.5 points | Met |
| P1-d · Llama base GSM8K, 512 minus 128 is at least +3 points with an interval excluding zero | Met |

[Complete analysis](P1_ANALYSIS.json) · [Preregistered protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9775e6ed/audit/claude/20261203e/P012_AMENDMENT_11_ADDENDUM_4.md).
