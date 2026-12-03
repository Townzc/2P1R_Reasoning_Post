# Amendment 11 B1, seed 29

6 of 6 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The frozen UWNSL source contains 5,383 rows. Training uses nested subsets of 512 and 4,096 rows, seed 29, eight examples per update, zero validation holdout and a 4,096-token cutoff. B1 evaluation uses the R1 protocol and each evaluated tokenizer's chat template. The launcher sets the model family and the frozen R1 Llama date rule applies. Both columns use exact match or math-verify, as recorded in `RESULTS.json`.

| Endpoint | MATH full | MATH-500 | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_math_p512_k1_e2](a11_b1_qwen_instruct_math_p512_k1_e2_s29_v1_greedy_v1.zip) | 2,544/5,000 (50.88%) | 253/500 (50.60%) | 171.91 | 1111.83 | 80,307 / 70,419 |
| [qwen_instruct_math_p4096_k1_e2](a11_b1_qwen_instruct_math_p4096_k1_e2_s29_v1_greedy_v1.zip) | 2,555/5,000 (51.10%) | 261/500 (52.20%) | 847.90 | 1110.38 | 79,569 / 70,419 |
| [qwen_instruct_math_p512_k1_e16](a11_b1_qwen_instruct_math_p512_k1_e16_s29_v1_greedy_v1.zip) | 2,097/5,000 (41.94%) | 208/500 (41.60%) | 850.23 | 998.02 | 80,307 / 70,419 |
| [llama_instruct_math_p512_k1_e2](a11_b1_llama_instruct_math_p512_k1_e2_s29_v1_greedy_v1.zip) | 1,451/5,000 (29.02%) | 150/500 (30.00%) | 130.26 | 2183.92 | 65,827 / 69,985 |
| [llama_instruct_math_p4096_k1_e2](a11_b1_llama_instruct_math_p4096_k1_e2_s29_v1_greedy_v1.zip) | 1,533/5,000 (30.66%) | 149/500 (29.80%) | 624.71 | 1597.29 | 73,159 / 69,985 |
| [llama_instruct_math_p512_k1_e16](a11_b1_llama_instruct_math_p512_k1_e16_s29_v1_greedy_v1.zip) | 996/5,000 (19.92%) | 107/500 (21.40%) | 620.94 | 1272.49 | 65,827 / 69,985 |

Of the trained endpoints in this report, 0 used the original local data disk and 6 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Training-seed replication

All six trained arms use the same frozen training files at seeds 17 and 29. Each seed is paired across the 5,000 full MATH test IDs. The two-seed mean averages the two score differences on each question before bootstrapping questions. Its interval is conditional on these two training seeds.

| Student | Contrast | Seed 17 (pp, 95% interval) | Seed 29 (pp, 95% interval) | Two-seed mean (pp, 95% interval) |
|---|---|---:|---:|---:|
| Qwen Instruct | P − L | -0.56 [-1.78, +0.62] | +0.22 [-1.08, +1.48] | -0.17 [-1.11, +0.73] |
| Qwen Instruct | R − L | -8.18 [-9.48, -6.92] | -8.94 [-10.26, -7.66] | -8.56 [-9.52, -7.62] |
| Qwen Instruct | P − untrained | +0.84 [-0.56, +2.22] | +1.66 [+0.26, +3.02] | +1.25 [-0.01, +2.48] |
| Qwen Instruct | L − original main-grid L (seed 17) | +7.96 [+6.64, +9.28] | +8.00 [+6.68, +9.32] | +7.98 [+6.79, +9.16] |
| Llama Instruct | P − L | +1.84 [+0.58, +3.12] | +1.64 [+0.40, +2.86] | +1.74 [+0.82, +2.67] |
| Llama Instruct | R − L | -7.64 [-8.86, -6.46] | -9.10 [-10.34, -7.84] | -8.37 [-9.29, -7.47] |
| Llama Instruct | P − untrained | +10.76 [+9.38, +12.10] | +11.32 [+9.96, +12.64] | +11.04 [+9.82, +12.23] |

The untrained greedy reference and the original main-grid Qwen L reference each use the same original labels in both columns. The registered seed-17 decisions and their first audit are available in the [original B1 analysis](../amendment11_minimum_review_v1/B1_ANALYSIS.json). The six seed-29 endpoint packets above include both the full MATH primary measure and the MATH-500 primary measure.

The [replication analysis](B1_REPLICATION.json) includes full-precision limits and bootstrap draw hashes. Recompute it from the repository root in the registered NumPy environment.

```sh
python -m operations.p012.a11_b1_replication
```
