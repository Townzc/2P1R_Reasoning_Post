# Amendment 11 D-G2, seed 17

5 of 5 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The augmented pool requires at least two eligible distinct solutions per problem. The original main grid requires eight. Each packet binds its training data by SHA-256 to the [shared D0 data](../amendment11_d0_data_v1/INDEX.json).

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_gsm8k_p512_k1_e2](a11_d_g2_qwen_instruct_gsm8k_p512_k1_e2_s17_v1_greedy_v1.zip) | 877 / 1,319 | 66.49% | 75.69 | 83.34 | 80,423 / 70,399 |
| [qwen_instruct_gsm8k_p4096_k1_e2](a11_d_g2_qwen_instruct_gsm8k_p4096_k1_e2_s17_v1_greedy_v1.zip) | 913 / 1,319 | 69.22% | 478.53 | 80.97 | 73,243 / 70,399 |
| [qwen_instruct_gsm8k_p16384_k1_e2](a11_d_g2_qwen_instruct_gsm8k_p16384_k1_e2_s17_v1_greedy_v1.zip) | 937 / 1,319 | 71.04% | 1873.55 | 82.20 | 78,077 / 70,399 |
| [qwen_instruct_gsm8k_p8192_k2_e2](a11_d_g2_qwen_instruct_gsm8k_p8192_k2_e2_s17_v1_greedy_v1.zip) | 952 / 1,319 | 72.18% | 1879.33 | 83.78 | 80,317 / 70,399 |
| [qwen_instruct_gsm8k_p65536_k1_e2](a11_d_g2_qwen_instruct_gsm8k_p65536_k1_e2_s17_v1_greedy_v1.zip) | 977 / 1,319 | 74.07% | 7472.85 | 82.55 | 80,355 / 70,399 |

## Ladder analysis

[Analysis in the D-G1 format](D_G2_ANALYSIS.json). Differences use a 95% question-paired bootstrap conditional on seed 17.

At 16,384 problems the observed score was 71.04% and the linear forecast was 71.04%. The no-further-growth forecast was 69.22%, an absolute error of 1.82 percentage points, also within the ±4-point band. The hit at 16,384 problems cannot distinguish linear growth from flattening.

The first four endpoints passed [Claude’s independent audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/0da0986f/audit/claude/20261202g/AUDIT_4e0e91a1_A11_D_G2.md). All ten audited contrasts agree at the reported precision. [Numerical reconciliation](FOUR_ENDPOINT_AUDIT.json).

At 65,536 problems the flat forecast missed by 4.85 percentage points, outside the ±4-point band. The observed gain over 4,096 problems was +4.85 points (95% paired interval [+2.43, +7.28]). The full interval lies above zero.

Claude accepted the fifth endpoint and independently reproduced the full ladder analysis. [Full audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/3a9dfe76/audit/claude/20261202h/AUDIT_b980a525_A11_D_G2_FULL.md), [reconciliation](FULL_AUDIT.json).

| Contrast | Difference (pp) | 95% paired interval (pp) |
|---|---:|---:|
| D-2, augmented 4,096 − original P | -0.53 | [-2.96, +1.97] |
| D-3, (8,192 × 2) − (16,384 × 1) | +1.14 | [-1.29, +3.57] |
| 16,384 − 4,096 | +1.82 | [-0.68, +4.32] |
| 16,384 − 512 | +4.55 | [+1.90, +7.13] |
| 65,536 − 4,096 | +4.85 | [+2.43, +7.28] |
| 65,536 − 16,384 | +3.03 | [+0.68, +5.46] |
| 65,536 − 512 | +7.58 | [+5.00, +10.08] |
| 65,536 − (8,192 × 2) | +1.90 | [-0.38, +4.09] |

| Problems | Linear forecast | Flat forecast | Observed | Absolute error, linear / flat (pp) |
|---:|---:|---:|---:|---:|
| 16,384 | 71.04% | 69.22% | 71.04% | 0.00 / 1.82 |
| 65,536 | 72.86% | 69.22% | 74.07% | 1.21 / 4.85 |
