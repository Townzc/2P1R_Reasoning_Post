# Amendment 11 D-M2, seed 17

4 of 4 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The augmented pool requires at least two eligible distinct solutions per problem. The original main grid requires eight. Each packet binds its training data by SHA-256 to the [shared D0 data](../amendment11_d0_data_v1/INDEX.json).

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [llama_instruct_math_p512_k1_e2](a11_d_m2_llama_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 1,409 / 5,000 | 28.18% | 142.99 | 397.61 | 75,097 / 69,985 |
| [llama_instruct_math_p4096_k1_e2](a11_d_m2_llama_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 1,379 / 5,000 | 27.58% | 660.02 | 424.65 | 77,855 / 69,985 |
| [llama_instruct_math_p16384_k1_e2](a11_d_m2_llama_instruct_math_p16384_k1_e2_s17_v1_greedy_v1.zip) | 1,486 / 5,000 | 29.72% | 2421.15 | 409.03 | 76,293 / 69,985 |
| [llama_instruct_math_p65536_k1_e2](a11_d_m2_llama_instruct_math_p65536_k1_e2_s17_v1_greedy_v1.zip) | 1,537 / 5,000 | 30.74% | 9499.11 | 377.74 | 79,267 / 69,985 |

Of the trained endpoints in this report, 0 used the original local data disk and 4 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Ladder analysis

[Analysis in the D-G1 format](D_M2_ANALYSIS.json). Differences use a 95% question-paired bootstrap conditional on seed 17.

| Contrast | Difference (pp) | 95% paired interval (pp) |
|---|---:|---:|
| D-2, augmented 4,096 − original P | -0.88 | [-2.16, +0.36] |

| Problems | Linear forecast | Flat forecast | Observed | Absolute error, linear / flat (pp) |
|---:|---:|---:|---:|---:|
| 16,384 | 27.18% | 27.58% | 29.72% | 2.54 / 2.14 |
| 65,536 | 26.78% | 27.58% | 30.74% | 3.96 / 3.16 |

## Single-card routing

The single-A800 dispatcher used physical ordinal 0 for both phases. The links preserve the exact JSON lines written to standard error. Each public endpoint archive contains the same two files under `routing/`. [Accepted host preflight](../amendment11_single_gpu_review_v1/README.md).

| Training problems | Training | Evaluation |
|---:|---|---|
| 512 | [Receipt](routing/512_train.json) | [Receipt](routing/512_eval.json) |
| 4,096 | [Receipt](routing/4096_train.json) | [Receipt](routing/4096_eval.json) |
| 16,384 | [Receipt](routing/16384_train.json) | [Receipt](routing/16384_eval.json) |
| 65,536 | [Receipt](routing/65536_train.json) | [Receipt](routing/65536_eval.json) |

The 512- and 4,096-problem endpoints determine the registered extrapolation. [Frozen forecast](D1_FORECAST.json).

The forecast was present on the execution branch at `e8e17676` before the 16,384-problem training process began. [Publication record](D1_PUBLICATION.json).
