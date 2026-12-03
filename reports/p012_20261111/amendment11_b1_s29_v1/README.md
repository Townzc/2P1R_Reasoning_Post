# Amendment 11 B1, seed 29

3 of 6 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The frozen UWNSL source contains 5,383 rows. Training uses nested subsets of 512 and 4,096 rows, seed 29, eight examples per update, zero validation holdout and a 4,096-token cutoff. B1 evaluation uses the R1 protocol and each evaluated tokenizer's chat template. The launcher sets the model family and the frozen R1 Llama date rule applies. Both columns use exact match or math-verify, as recorded in `RESULTS.json`.

| Endpoint | MATH full | MATH-500 | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_math_p512_k1_e2](a11_b1_qwen_instruct_math_p512_k1_e2_s29_v1_greedy_v1.zip) | 2,544/5,000 (50.88%) | 253/500 (50.60%) | 171.91 | 1111.83 | 80,307 / 70,419 |
| [qwen_instruct_math_p4096_k1_e2](a11_b1_qwen_instruct_math_p4096_k1_e2_s29_v1_greedy_v1.zip) | 2,555/5,000 (51.10%) | 261/500 (52.20%) | 847.90 | 1110.38 | 79,569 / 70,419 |
| [qwen_instruct_math_p512_k1_e16](a11_b1_qwen_instruct_math_p512_k1_e16_s29_v1_greedy_v1.zip) | 2,097/5,000 (41.94%) | 208/500 (41.60%) | 850.23 | 998.02 | 80,307 / 70,419 |

Of the trained endpoints in this report, 0 used the original local data disk and 3 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).
