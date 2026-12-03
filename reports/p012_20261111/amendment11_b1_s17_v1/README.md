# Amendment 11 B1, seed 17

2 of 8 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

B1 uses the R1 protocol and each evaluated tokenizer's chat template. The launcher sets the model family and the frozen R1 Llama date rule applies. Both columns use exact match or math-verify, as recorded in `RESULTS.json`.

| Endpoint | MATH full | MATH-500 | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_math_base](a11_b1_qwen_instruct_math_base_s17_v1_greedy_v1.zip) | 2,472/5,000 (49.44%) | 242/500 (48.40%) | — | 1222.85 | — / 70,419 |
| [qwen_instruct_math_p512_k1_e2](a11_b1_qwen_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 2,542/5,000 (50.84%) | 257/500 (51.40%) | 112.12 | 1171.07 | 76,077 / 70,419 |
