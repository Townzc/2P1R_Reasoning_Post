# Amendment 11 D-M1, seed 17

4 of 4 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The augmented pool requires at least two eligible distinct solutions per problem. The original main grid requires eight. Each packet binds its training data by SHA-256 to the [shared D0 data](../amendment11_d0_data_v1/INDEX.json).

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_math_p512_k1_e2](a11_d_m1_qwen_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 2,150 / 5,000 | 43.00% | 117.66 | 408.99 | 76,307 / 70,399 |
| [qwen_instruct_math_p4096_k1_e2](a11_d_m1_qwen_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 2,119 / 5,000 | 42.38% | 821.66 | 368.91 | 80,603 / 70,399 |
| [qwen_instruct_math_p16384_k1_e2](a11_d_m1_qwen_instruct_math_p16384_k1_e2_s17_v1_greedy_v1.zip) | 2,205 / 5,000 | 44.10% | 3285.82 | 370.81 | 79,401 / 70,399 |
| [qwen_instruct_math_p65536_k1_e2](a11_d_m1_qwen_instruct_math_p65536_k1_e2_s17_v1_greedy_v1.zip) | 2,268 / 5,000 | 45.36% | 12931.90 | 342.44 | 79,559 / 70,399 |

Of the trained endpoints in this report, 2 used the original local data disk and 2 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## First MATH training run

Both runs used 512 problems, one solution per problem, two epochs and 128 optimizer updates. The trainer runtime covers the training loop. The training wall time also includes launcher and model initialization overhead. [Original timing comparison](D_M1_FIRST_TIMING.json).

| Dataset | Trainer time (s) | Trainer (s/update) | Train wall (s) | Train wall (s/update) |
|---|---:|---:|---:|---:|
| Augmented MATH | 101.041 | 0.789 | 117.662 | 0.919 |
| Original MATH L replay | 89.296 | 0.698 | 105.788 | 0.826 |

On this first cell, augmented MATH took +13.15% longer per trainer update and +11.22% longer per update using total training wall time.

## Ladder analysis

[Analysis in the D-G1 format](D_M1_ANALYSIS.json). Differences use a 95% question-paired bootstrap conditional on seed 17.

The maximum-size comparison pairs the 65,536- and 512-problem arms on all 5,000 MATH test IDs.

At 16,384 problems the flat forecast was 42.38% and the observed score was 44.10%. Its absolute error of 1.72 percentage points was within the registered ±2.5-point band.

The maximum-size arm scored 45.36%, 3.81 points above the frozen linear forecast and outside its ±2.5-point band. The absolute error for the flat reference was 2.98 points.

On the paired test IDs, 620 answers were correct only at 65,536 training problems and 502 only at 512. [Paired counts and independent bootstrap check](MAX_MINUS_512_RECONCILIATION.json).

| Contrast | Difference (pp) | 95% paired interval (pp) |
|---|---:|---:|
| D-2, augmented 4,096 − original P | -0.56 | [-1.82, +0.72] |
| 65,536 − 512 | +2.36 | [+1.06, +3.68] |
| 65,536 − 4,096 | +2.98 | [+1.70, +4.26] |
| 16,384 − 4,096 | +1.72 | [+0.46, +2.98] |
| 4,096 − 512 | -0.62 | [-1.88, +0.66] |

| Problems | Linear forecast | Flat forecast | Observed | Absolute error, linear / flat (pp) |
|---:|---:|---:|---:|---:|
| 16,384 | 41.97% | 42.38% | 44.10% | 2.13 / 1.72 |
| 65,536 | 41.55% | 42.38% | 45.36% | 3.81 / 2.98 |
