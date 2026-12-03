# Amendment 11 D-G1, seed 29

3 of 3 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The augmented pool requires at least two eligible distinct solutions per problem. The original main grid requires eight. Each packet binds its training data by SHA-256 to the [shared D0 data](../amendment11_d0_data_v1/INDEX.json).

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [llama_base_gsm8k_p512_k1_e2](a11_d_g1_llama_base_gsm8k_p512_k1_e2_s29_v1_greedy_v1.zip) | 220 / 1,319 | 16.68% | 112.76 | 77.31 | 60,283 / 69,985 |
| [llama_base_gsm8k_p4096_k1_e2](a11_d_g1_llama_base_gsm8k_p4096_k1_e2_s29_v1_greedy_v1.zip) | 380 / 1,319 | 28.81% | 393.74 | 67.32 | 55,987 / 69,985 |
| [llama_base_gsm8k_p16384_k1_e2](a11_d_g1_llama_base_gsm8k_p16384_k1_e2_s29_v1_greedy_v1.zip) | 533 / 1,319 | 40.41% | 1375.45 | 68.48 | 73,811 / 69,985 |

Of the trained endpoints in this report, 0 used the original local data disk and 3 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Single-card routing

The single-A800 dispatcher used physical ordinal 0 for both phases. The links preserve the exact JSON lines written to standard error. Each public endpoint archive contains the same two files under `routing/`. [Accepted host preflight](../amendment11_single_gpu_review_v1/README.md).

| Training problems | Training | Evaluation |
|---:|---|---|
| 512 | [Receipt](routing/512_train.json) | [Receipt](routing/512_eval.json) |
| 4,096 | [Receipt](routing/4096_train.json) | [Receipt](routing/4096_eval.json) |
| 16,384 | [Receipt](routing/16384_train.json) | [Receipt](routing/16384_eval.json) |

The 512- and 4,096-problem endpoints determine the registered extrapolation. [Frozen forecast](D1_FORECAST.json).

The forecast was present on the execution branch at `7b6436c7` before the 16,384-problem training process began. [Publication record](D1_PUBLICATION.json).

## Seed-29 replication

The 16,384-problem endpoint scored 40.41%. The frozen linear prediction was 36.90% and the flat prediction was 28.81%. [Both training seeds and paired contrasts](D_G1_REPLICATION.json).
