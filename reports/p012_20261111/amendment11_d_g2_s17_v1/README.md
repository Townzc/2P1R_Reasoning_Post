# Amendment 11 D-G2, seed 17

4 of 5 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

Each packet binds its training data by SHA-256 to the [shared D0 data](../amendment11_d0_data_v1/INDEX.json).

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_gsm8k_p512_k1_e2](a11_d_g2_qwen_instruct_gsm8k_p512_k1_e2_s17_v1_greedy_v1.zip) | 877 / 1,319 | 66.49% | 75.69 | 83.34 | 80,423 / 70,399 |
| [qwen_instruct_gsm8k_p4096_k1_e2](a11_d_g2_qwen_instruct_gsm8k_p4096_k1_e2_s17_v1_greedy_v1.zip) | 913 / 1,319 | 69.22% | 478.53 | 80.97 | 73,243 / 70,399 |
| [qwen_instruct_gsm8k_p16384_k1_e2](a11_d_g2_qwen_instruct_gsm8k_p16384_k1_e2_s17_v1_greedy_v1.zip) | 937 / 1,319 | 71.04% | 1873.55 | 82.20 | 78,077 / 70,399 |
| [qwen_instruct_gsm8k_p8192_k2_e2](a11_d_g2_qwen_instruct_gsm8k_p8192_k2_e2_s17_v1_greedy_v1.zip) | 952 / 1,319 | 72.18% | 1879.33 | 83.78 | 80,317 / 70,399 |
