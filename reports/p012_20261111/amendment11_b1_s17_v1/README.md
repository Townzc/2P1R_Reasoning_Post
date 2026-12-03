# Amendment 11 B1, seed 17

8 of 8 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The frozen UWNSL source contains 5,383 rows. Training uses nested subsets of 512 and 4,096 rows, seed 17, eight examples per update, zero validation holdout and a 4,096-token cutoff. B1 evaluation uses the R1 protocol and each evaluated tokenizer's chat template. The launcher sets the model family and the frozen R1 Llama date rule applies. Both columns use exact match or math-verify, as recorded in `RESULTS.json`.

| Endpoint | MATH full | MATH-500 | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_math_base](a11_b1_qwen_instruct_math_base_s17_v1_greedy_v1.zip) | 2,472/5,000 (49.44%) | 242/500 (48.40%) | — | 1222.85 | — / 70,419 |
| [qwen_instruct_math_p512_k1_e2](a11_b1_qwen_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 2,542/5,000 (50.84%) | 257/500 (51.40%) | 112.12 | 1171.07 | 76,077 / 70,419 |
| [qwen_instruct_math_p4096_k1_e2](a11_b1_qwen_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 2,514/5,000 (50.28%) | 257/500 (51.40%) | 794.57 | 1084.76 | 73,061 / 70,419 |
| [qwen_instruct_math_p512_k1_e16](a11_b1_qwen_instruct_math_p512_k1_e16_s17_v1_greedy_v1.zip) | 2,133/5,000 (42.66%) | 224/500 (44.80%) | 788.69 | 998.41 | 76,079 / 70,419 |
| [llama_instruct_math_base](a11_b1_llama_instruct_math_base_s17_v1_greedy_v1.zip) | 967/5,000 (19.34%) | 83/500 (16.60%) | — | 2352.82 | — / 69,985 |
| [llama_instruct_math_p512_k1_e2](a11_b1_llama_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 1,413/5,000 (28.26%) | 137/500 (27.40%) | 85.75 | 1902.48 | 64,359 / 69,985 |
| [llama_instruct_math_p4096_k1_e2](a11_b1_llama_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 1,505/5,000 (30.10%) | 142/500 (28.40%) | 581.22 | 1628.23 | 73,615 / 69,985 |
| [llama_instruct_math_p512_k1_e16](a11_b1_llama_instruct_math_p512_k1_e16_s17_v1_greedy_v1.zip) | 1,031/5,000 (20.62%) | 105/500 (21.00%) | 579.22 | 1330.41 | 64,359 / 69,983 |
