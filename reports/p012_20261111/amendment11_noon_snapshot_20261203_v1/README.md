# Amendment 11 results at the owner’s snapshot

Cutoff 2026-12-03T20:00:00+00:00. The host assembled its capture at 2026-12-03T20:00:02.974026+00:00. [Per-endpoint state and evidence hashes](SNAPSHOT.json).

The schedule contains 60 seed-17 evaluations and nine secondary seed-29 evaluations after the two LogiQA screens. Each untrained LogiQA student missed the accuracy floor, so the conditional LogiQA training arms did not enter the schedule.

| Seed | Block | Evaluated | Trained, awaiting evaluation | Incomplete or interrupted | Not started | Scheduled |
|---:|---|---:|---:|---:|---:|---:|
| 17 | B0 | 4 | 0 | 0 | 0 | 4 |
| 17 | B1 | 8 | 0 | 0 | 0 | 8 |
| 17 | B3 | 4 | 0 | 0 | 0 | 4 |
| 17 | E1 | 12 | 0 | 0 | 0 | 12 |
| 17 | G1 | 4 | 0 | 0 | 0 | 4 |
| 17 | S1 | 6 | 0 | 0 | 0 | 6 |
| 17 | H1 | 4 | 0 | 0 | 0 | 4 |
| 17 | D-G1 | 5 | 0 | 0 | 0 | 5 |
| 17 | D-G2 | 5 | 0 | 0 | 0 | 5 |
| 17 | D-M1 | 4 | 0 | 0 | 0 | 4 |
| 17 | D-M2 | 2 | 0 | 1 | 1 | 4 |
| 29 | B1 | 6 | 0 | 0 | 0 | 6 |
| 29 | D-G1 | 3 | 0 | 0 | 0 | 3 |

## Evaluated endpoints

| Seed | Endpoint | Correct / responses | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---:|---|---:|---:|---:|---:|---:|
| 17 | [b0_gsm8k_l_s17](../amendment11_b0_results_v1/gsm8k_L_evidence.zip) | 866/1,319 | 65.66% | 68.67 | 83.61 | 57,241 / 70,399 |
| 17 | [b0_gsm8k_p_s17](../amendment11_b0_results_v1/gsm8k_P_evidence.zip) | 927/1,319 | 70.28% | 443.29 | 79.11 | 74,855 / 70,399 |
| 17 | [b0_math_l_s17](../amendment11_b0_results_v1/math_L_evidence.zip) | 2,158/5,000 | 43.16% | 105.79 | 369.29 | 78,215 / 70,399 |
| 17 | [b0_math_p_s17](../amendment11_b0_results_v1/math_P_evidence.zip) | 2,174/5,000 | 43.48% | 721.37 | 366.39 | 78,865 / 70,399 |
| 17 | [b1_qwen_instruct_math_base_s17](../amendment11_b1_s17_v1/a11_b1_qwen_instruct_math_base_s17_v1_greedy_v1.zip) | 2,472/5,000 | 49.44% | — | 1222.85 | — / 70,419 |
| 17 | [b1_qwen_instruct_math_p512_k1_e2_s17](../amendment11_b1_s17_v1/a11_b1_qwen_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 2,542/5,000 | 50.84% | 112.12 | 1171.07 | 76,077 / 70,419 |
| 17 | [b1_qwen_instruct_math_p4096_k1_e2_s17](../amendment11_b1_s17_v1/a11_b1_qwen_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 2,514/5,000 | 50.28% | 794.57 | 1084.76 | 73,061 / 70,419 |
| 17 | [b1_qwen_instruct_math_p512_k1_e16_s17](../amendment11_b1_s17_v1/a11_b1_qwen_instruct_math_p512_k1_e16_s17_v1_greedy_v1.zip) | 2,133/5,000 | 42.66% | 788.69 | 998.41 | 76,079 / 70,419 |
| 17 | [b1_llama_instruct_math_base_s17](../amendment11_b1_s17_v1/a11_b1_llama_instruct_math_base_s17_v1_greedy_v1.zip) | 967/5,000 | 19.34% | — | 2352.82 | — / 69,985 |
| 17 | [b1_llama_instruct_math_p512_k1_e2_s17](../amendment11_b1_s17_v1/a11_b1_llama_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 1,413/5,000 | 28.26% | 85.75 | 1902.48 | 64,359 / 69,985 |
| 17 | [b1_llama_instruct_math_p4096_k1_e2_s17](../amendment11_b1_s17_v1/a11_b1_llama_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 1,505/5,000 | 30.10% | 581.22 | 1628.23 | 73,615 / 69,985 |
| 17 | [b1_llama_instruct_math_p512_k1_e16_s17](../amendment11_b1_s17_v1/a11_b1_llama_instruct_math_p512_k1_e16_s17_v1_greedy_v1.zip) | 1,031/5,000 | 20.62% | 579.22 | 1330.41 | 64,359 / 69,983 |
| 17 | [d_g1_llama_base_gsm8k_p512_k1_e2_s17](../amendment11_d_g1_s17_v1/a11_d_g1_llama_base_gsm8k_p512_k1_e2_s17_v1_greedy_v1.zip) | 210/1,319 | 15.92% | 57.65 | 83.29 | 78,799 / 69,985 |
| 17 | [d_g1_llama_base_gsm8k_p4096_k1_e2_s17](../amendment11_d_g1_s17_v1/a11_d_g1_llama_base_gsm8k_p4096_k1_e2_s17_v1_greedy_v1.zip) | 392/1,319 | 29.72% | 339.53 | 68.32 | 58,263 / 69,985 |
| 17 | [d_g1_llama_base_gsm8k_p16384_k1_e2_s17](../amendment11_d_g1_s17_v1/a11_d_g1_llama_base_gsm8k_p16384_k1_e2_s17_v1_greedy_v1.zip) | 558/1,319 | 42.30% | 1319.04 | 66.33 | 81,055 / 69,985 |
| 17 | [d_g1_llama_base_gsm8k_p65536_k1_e2_s17](../amendment11_d_g1_s17_v1/a11_d_g1_llama_base_gsm8k_p65536_k1_e2_s17_v1_greedy_v1.zip) | 698/1,319 | 52.92% | 5250.89 | 65.73 | 78,609 / 69,985 |
| 17 | [d_g1_llama_base_gsm8k_p8192_k2_e2_s17](../amendment11_d_g1_s17_v1/a11_d_g1_llama_base_gsm8k_p8192_k2_e2_s17_v1_greedy_v1.zip) | 534/1,319 | 40.49% | 1321.61 | 67.25 | 79,577 / 69,985 |
| 17 | [d_g2_qwen_instruct_gsm8k_p512_k1_e2_s17](../amendment11_d_g2_s17_v1/a11_d_g2_qwen_instruct_gsm8k_p512_k1_e2_s17_v1_greedy_v1.zip) | 877/1,319 | 66.49% | 75.69 | 83.34 | 80,423 / 70,399 |
| 17 | [d_g2_qwen_instruct_gsm8k_p4096_k1_e2_s17](../amendment11_d_g2_s17_v1/a11_d_g2_qwen_instruct_gsm8k_p4096_k1_e2_s17_v1_greedy_v1.zip) | 913/1,319 | 69.22% | 478.53 | 80.97 | 73,243 / 70,399 |
| 17 | [d_g2_qwen_instruct_gsm8k_p16384_k1_e2_s17](../amendment11_d_g2_s17_v1/a11_d_g2_qwen_instruct_gsm8k_p16384_k1_e2_s17_v1_greedy_v1.zip) | 937/1,319 | 71.04% | 1873.55 | 82.20 | 78,077 / 70,399 |
| 17 | [d_g2_qwen_instruct_gsm8k_p65536_k1_e2_s17](../amendment11_d_g2_s17_v1/a11_d_g2_qwen_instruct_gsm8k_p65536_k1_e2_s17_v1_greedy_v1.zip) | 977/1,319 | 74.07% | 7472.85 | 82.55 | 80,355 / 70,399 |
| 17 | [d_g2_qwen_instruct_gsm8k_p8192_k2_e2_s17](../amendment11_d_g2_s17_v1/a11_d_g2_qwen_instruct_gsm8k_p8192_k2_e2_s17_v1_greedy_v1.zip) | 952/1,319 | 72.18% | 1879.33 | 83.78 | 80,317 / 70,399 |
| 17 | [d_m1_qwen_instruct_math_p512_k1_e2_s17](../amendment11_d_m1_s17_v1/a11_d_m1_qwen_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 2,150/5,000 | 43.00% | 117.66 | 408.99 | 76,307 / 70,399 |
| 17 | [d_m1_qwen_instruct_math_p4096_k1_e2_s17](../amendment11_d_m1_s17_v1/a11_d_m1_qwen_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 2,119/5,000 | 42.38% | 821.66 | 368.91 | 80,603 / 70,399 |
| 17 | [d_m1_qwen_instruct_math_p16384_k1_e2_s17](../amendment11_d_m1_s17_v1/a11_d_m1_qwen_instruct_math_p16384_k1_e2_s17_v1_greedy_v1.zip) | 2,205/5,000 | 44.10% | 3285.82 | 370.81 | 79,401 / 70,399 |
| 17 | [d_m1_qwen_instruct_math_p65536_k1_e2_s17](../amendment11_d_m1_s17_v1/a11_d_m1_qwen_instruct_math_p65536_k1_e2_s17_v1_greedy_v1.zip) | 2,268/5,000 | 45.36% | 12931.90 | 342.44 | 79,559 / 70,399 |
| 17 | [d_m2_llama_instruct_math_p512_k1_e2_s17](../amendment11_d_m2_s17_v1/a11_d_m2_llama_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 1,409/5,000 | 28.18% | 142.99 | 397.61 | 75,097 / 69,985 |
| 17 | [d_m2_llama_instruct_math_p4096_k1_e2_s17](../amendment11_d_m2_s17_v1/a11_d_m2_llama_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 1,379/5,000 | 27.58% | 660.02 | 424.65 | 77,855 / 69,985 |
| 17 | [e1_llama_instruct_gsm8k_p512_k1_e1_s17](../amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p512_k1_e1_s17_v1_greedy_v1.zip) | 572/1,319 | 43.37% | 34.06 | 65.70 | 37,407 / 69,983 |
| 17 | [e1_llama_instruct_gsm8k_p512_k1_e4_s17](../amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p512_k1_e4_s17_v1_greedy_v1.zip) | 577/1,319 | 43.75% | 87.94 | 62.94 | 37,407 / 69,983 |
| 17 | [e1_llama_instruct_gsm8k_p512_k1_e8_s17](../amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p512_k1_e8_s17_v1_greedy_v1.zip) | 519/1,319 | 39.35% | 161.11 | 60.81 | 37,407 / 69,985 |
| 17 | [e1_llama_instruct_gsm8k_p2048_k1_e4_s17](../amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p2048_k1_e4_s17_v1_greedy_v1.zip) | 618/1,319 | 46.85% | 311.21 | 62.84 | 59,629 / 69,985 |
| 17 | [e1_llama_instruct_gsm8k_p1024_k1_e8_s17](../amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p1024_k1_e8_s17_v1_greedy_v1.zip) | 546/1,319 | 41.39% | 307.34 | 61.46 | 46,397 / 69,985 |
| 17 | [e1_llama_instruct_gsm8k_p512_k1_e16_s17](../amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p512_k1_e16_s17_v1_greedy_v1.zip) | 463/1,319 | 35.10% | 1142.32 | 60.62 | 42,605 / 69,985 |
| 17 | [e1_qwen_instruct_math_p512_k1_e1_s17](../amendment11_e1_s17_v1/a11_e1_qwen_instruct_math_p512_k1_e1_s17_v1_greedy_v1.zip) | 2,030/5,000 | 40.60% | 61.26 | 512.83 | 78,215 / 70,399 |
| 17 | [e1_qwen_instruct_math_p512_k1_e4_s17](../amendment11_e1_s17_v1/a11_e1_qwen_instruct_math_p512_k1_e4_s17_v1_greedy_v1.zip) | 1,976/5,000 | 39.52% | 190.21 | 293.58 | 78,215 / 70,399 |
| 17 | [e1_qwen_instruct_math_p512_k1_e8_s17](../amendment11_e1_s17_v1/a11_e1_qwen_instruct_math_p512_k1_e8_s17_v1_greedy_v1.zip) | 1,750/5,000 | 35.00% | 365.94 | 270.66 | 78,215 / 70,399 |
| 17 | [e1_qwen_instruct_math_p2048_k1_e4_s17](../amendment11_e1_s17_v1/a11_e1_qwen_instruct_math_p2048_k1_e4_s17_v1_greedy_v1.zip) | 1,926/5,000 | 38.52% | 720.42 | 292.04 | 67,975 / 70,399 |
| 17 | [e1_qwen_instruct_math_p1024_k1_e8_s17](../amendment11_e1_s17_v1/a11_e1_qwen_instruct_math_p1024_k1_e8_s17_v1_greedy_v1.zip) | 1,814/5,000 | 36.28% | 718.85 | 253.40 | 77,297 / 70,399 |
| 17 | [e1_qwen_instruct_math_p512_k1_e16_s17](../amendment11_e1_s17_v1/a11_e1_qwen_instruct_math_p512_k1_e16_s17_v1_greedy_v1.zip) | 1,642/5,000 | 32.84% | 1784.16 | 250.45 | 77,189 / 70,399 |
| 17 | [g1_llama_base_gsm8k_p1024_k2_e2_s17](../amendment11_g1_s17_v1/a11_g1_llama_base_gsm8k_p1024_k2_e2_s17_v1_greedy_v1.zip) | 322/1,319 | 24.41% | 207.05 | 63.14 | 60,043 / 69,983 |
| 17 | [g1_llama_base_gsm8k_p1024_k8_e2_s17](../amendment11_g1_s17_v1/a11_g1_llama_base_gsm8k_p1024_k8_e2_s17_v1_greedy_v1.zip) | 412/1,319 | 31.24% | 651.05 | 61.75 | 74,245 / 69,985 |
| 17 | [g1_llama_base_gsm8k_p2048_k4_e2_s17](../amendment11_g1_s17_v1/a11_g1_llama_base_gsm8k_p2048_k4_e2_s17_v1_greedy_v1.zip) | 448/1,319 | 33.97% | 654.33 | 64.29 | 60,635 / 69,985 |
| 17 | [g1_llama_base_gsm8k_p2048_k8_e2_s17](../amendment11_g1_s17_v1/a11_g1_llama_base_gsm8k_p2048_k8_e2_s17_v1_greedy_v1.zip) | 511/1,319 | 38.74% | 1262.01 | 64.98 | 67,755 / 69,985 |
| 17 | [s1_llama_base_gsm8k_p512_k1_e2_draw20261203_s17](../amendment11_s1_s17_v1/a11_s1_llama_base_gsm8k_p512_k1_e2_draw20261203_s17_v1_greedy_v1.zip) | 253/1,319 | 19.18% | 101.13 | 67.15 | 44,973 / 69,985 |
| 17 | [s1_llama_base_gsm8k_p512_k1_e2_draw20261204_s17](../amendment11_s1_s17_v1/a11_s1_llama_base_gsm8k_p512_k1_e2_draw20261204_s17_v1_greedy_v1.zip) | 241/1,319 | 18.27% | 104.24 | 61.53 | 56,153 / 69,985 |
| 17 | [s1_llama_base_gsm8k_p512_k1_e2_draw20261205_s17](../amendment11_s1_s17_v1/a11_s1_llama_base_gsm8k_p512_k1_e2_draw20261205_s17_v1_greedy_v1.zip) | 225/1,319 | 17.06% | 102.28 | 67.03 | 65,215 / 69,985 |
| 17 | [s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261203_s17](../amendment11_s1_s17_v1/a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261203_s17_v1_greedy_v1.zip) | 924/1,319 | 70.05% | 128.39 | 78.66 | 57,887 / 70,399 |
| 17 | [s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261204_s17](../amendment11_s1_s17_v1/a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261204_s17_v1_greedy_v1.zip) | 893/1,319 | 67.70% | 126.93 | 79.37 | 76,787 / 70,399 |
| 17 | [s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261205_s17](../amendment11_s1_s17_v1/a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261205_s17_v2_greedy_v1.zip) | 895/1,319 | 67.85% | 128.41 | 79.15 | 79,197 / 70,399 |
| 17 | [h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em06_s17](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em06_s17_v1_greedy_v1.zip) | 711/1,319 | 53.90% | 358.63 | 67.11 | 59,337 / 69,985 |
| 17 | [h1_llama_instruct_gsm8k_p512_k1_e16_lr3em06_s17](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p512_k1_e16_lr3em06_s17_v1_greedy_v1.zip) | 628/1,319 | 47.61% | 354.80 | 64.65 | 37,407 / 69,985 |
| 17 | [h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em05_s17](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em05_s17_v1_greedy_v1.zip) | 558/1,319 | 42.30% | 356.79 | 61.24 | 59,337 / 69,985 |
| 17 | [h1_llama_instruct_gsm8k_p512_k1_e16_lr3em05_s17](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p512_k1_e16_lr3em05_s17_v1_greedy_v1.zip) | 238/1,319 | 18.04% | 356.21 | 60.76 | 37,407 / 69,985 |
| 29 | [b1_qwen_instruct_math_p512_k1_e2_s29](../amendment11_b1_s29_v1/a11_b1_qwen_instruct_math_p512_k1_e2_s29_v1_greedy_v1.zip) | 2,544/5,000 | 50.88% | 171.91 | 1111.83 | 80,307 / 70,419 |
| 29 | [b1_qwen_instruct_math_p4096_k1_e2_s29](../amendment11_b1_s29_v1/a11_b1_qwen_instruct_math_p4096_k1_e2_s29_v1_greedy_v1.zip) | 2,555/5,000 | 51.10% | 847.90 | 1110.38 | 79,569 / 70,419 |
| 29 | [b1_qwen_instruct_math_p512_k1_e16_s29](../amendment11_b1_s29_v1/a11_b1_qwen_instruct_math_p512_k1_e16_s29_v1_greedy_v1.zip) | 2,097/5,000 | 41.94% | 850.23 | 998.02 | 80,307 / 70,419 |
| 29 | [b1_llama_instruct_math_p512_k1_e2_s29](../amendment11_b1_s29_v1/a11_b1_llama_instruct_math_p512_k1_e2_s29_v1_greedy_v1.zip) | 1,451/5,000 | 29.02% | 130.26 | 2183.92 | 65,827 / 69,985 |
| 29 | [b1_llama_instruct_math_p4096_k1_e2_s29](../amendment11_b1_s29_v1/a11_b1_llama_instruct_math_p4096_k1_e2_s29_v1_greedy_v1.zip) | 1,533/5,000 | 30.66% | 624.71 | 1597.29 | 73,159 / 69,985 |
| 29 | [b1_llama_instruct_math_p512_k1_e16_s29](../amendment11_b1_s29_v1/a11_b1_llama_instruct_math_p512_k1_e16_s29_v1_greedy_v1.zip) | 996/5,000 | 19.92% | 620.94 | 1272.49 | 65,827 / 69,985 |
| 29 | [d_g1_llama_base_gsm8k_p512_k1_e2_s29](../amendment11_d_g1_s29_v1/a11_d_g1_llama_base_gsm8k_p512_k1_e2_s29_v1_greedy_v1.zip) | 220/1,319 | 16.68% | 112.76 | 77.31 | 60,283 / 69,985 |
| 29 | [d_g1_llama_base_gsm8k_p4096_k1_e2_s29](../amendment11_d_g1_s29_v1/a11_d_g1_llama_base_gsm8k_p4096_k1_e2_s29_v1_greedy_v1.zip) | 380/1,319 | 28.81% | 393.74 | 67.32 | 55,987 / 69,985 |
| 29 | [d_g1_llama_base_gsm8k_p16384_k1_e2_s29](../amendment11_d_g1_s29_v1/a11_d_g1_llama_base_gsm8k_p16384_k1_e2_s29_v1_greedy_v1.zip) | 533/1,319 | 40.41% | 1375.45 | 68.48 | 73,811 / 69,985 |
| 17 | [b3_qwen_base_test_s17](../amendment11_b3_s17_v1/a11_b3_qwen_base_test_s17.zip) | 330/1,572 | 20.99% | — | 97.97 | — / 70,399 |
| 17 | [b3_qwen_base_pilot_s17](../amendment11_b3_s17_v1/a11_b3_qwen_base_pilot_s17.zip) | 578/2,400 | 24.08% | — | 94.10 | — / 70,399 |
| 17 | [b3_llama3_base_test_s17](../amendment11_b3_s17_v1/a11_b3_llama3_base_test_s17.zip) | 114/1,572 | 7.25% | — | 78.09 | — / 69,985 |
| 17 | [b3_llama3_base_pilot_s17](../amendment11_b3_s17_v1/a11_b3_llama3_base_pilot_s17.zip) | 220/2,400 | 9.17% | — | 71.68 | — / 69,987 |

## Unfinished endpoints at cutoff

| Seed | Endpoint | State | Last recorded progress |
|---:|---|---|---|
| 17 | a11_d_m2_llama_instruct_math_p16384_k1_e2_s17 | training incomplete | 123/4,096 optimizer updates |
| 17 | a11_d_m2_llama_instruct_math_p65536_k1_e2_s17 | not started | — |

The original local data disk retained the first 34 training directories. Later training directories used the existing private mounted volume. [Checkpoint storage provenance](../amendment11_weight_storage.json).

MATH B1 uses the full-test exact-or-math-verify primary metric. The B1 group evidence also reports the MATH-500 measure. The LogiQA pilot counts responses over eight draws per training question. Other greedy endpoints use one response per test question. The B0 GSM8K-L infrastructure attempt with zero outputs is retained as an attempt of its one successful endpoint.
