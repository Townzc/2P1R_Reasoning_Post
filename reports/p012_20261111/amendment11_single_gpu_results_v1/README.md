# Amendment 11 single-A800 results

The three seed-29 D-G1 replications and four seed-17 D-M2 endpoints produced 23,957 greedy test responses. The D-batch capture accounts for all 69 endpoints scheduled before the B3 correction. The 62 previously evaluated endpoints matched the earlier capture. [Endpoint hashes and routing receipts](INDEX.json).

| Block | Seed | Training problems | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| D-G1 | 29 | [512](../amendment11_d_g1_s29_v1/a11_d_g1_llama_base_gsm8k_p512_k1_e2_s29_v1_greedy_v1.zip) | 220/1,319 | 16.68% | 112.76 | 77.31 | 60,283 / 69,985 |
| D-G1 | 29 | [4,096](../amendment11_d_g1_s29_v1/a11_d_g1_llama_base_gsm8k_p4096_k1_e2_s29_v1_greedy_v1.zip) | 380/1,319 | 28.81% | 393.74 | 67.32 | 55,987 / 69,985 |
| D-G1 | 29 | [16,384](../amendment11_d_g1_s29_v1/a11_d_g1_llama_base_gsm8k_p16384_k1_e2_s29_v1_greedy_v1.zip) | 533/1,319 | 40.41% | 1375.45 | 68.48 | 73,811 / 69,985 |
| D-M2 | 17 | [512](../amendment11_d_m2_s17_v1/a11_d_m2_llama_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 1,409/5,000 | 28.18% | 142.99 | 397.61 | 75,097 / 69,985 |
| D-M2 | 17 | [4,096](../amendment11_d_m2_s17_v1/a11_d_m2_llama_instruct_math_p4096_k1_e2_s17_v1_greedy_v1.zip) | 1,379/5,000 | 27.58% | 660.02 | 424.65 | 77,855 / 69,985 |
| D-M2 | 17 | [16,384](../amendment11_d_m2_s17_v1/a11_d_m2_llama_instruct_math_p16384_k1_e2_s17_v1_greedy_v1.zip) | 1,486/5,000 | 29.72% | 2421.15 | 409.03 | 76,293 / 69,985 |
| D-M2 | 17 | [65,536](../amendment11_d_m2_s17_v1/a11_d_m2_llama_instruct_math_p65536_k1_e2_s17_v1_greedy_v1.zip) | 1,537/5,000 | 30.74% | 9499.11 | 377.74 | 79,267 / 69,985 |

## Frozen forecasts

| Block | Training problems | Linear forecast | Observed | Signed error (pp) | Registered band (pp) | Hit |
|---|---:|---:|---:|---:|---:|---|
| D-G1 | 16,384 | 36.90% | 40.41% | +3.51 | ±4 | Yes |
| D-M2 | 16,384 | 27.18% | 29.72% | +2.54 | ±2.5 | No |
| D-M2 | 65,536 | 26.78% | 30.74% | +3.96 | ±2.5 | No |

D-G1 used forecast commit `7b6436c7`. The 16,384-problem training job started at 11:05:32 PST after verification on the remote branch.

D-M2 used forecast commit `e8e17676`. The 16,384-problem training job started at 11:58:26 PST after verification on the remote branch.

[Scoring, forecast publication and training timestamps](TIMELINE.json).

The paired D-2 differences against the registered main-grid P reference were -1.90 [-4.47, +0.68] points for D-G1 and -0.88 [-2.16, +0.36] for D-M2. [D-G1 two-seed results](../amendment11_d_g1_s29_v1/D_G1_REPLICATION.json) and [D-M2 analysis](../amendment11_d_m2_s17_v1/D_M2_ANALYSIS.json).

## Retention and shutdown

All seven original archives, their public derivatives and the 14 routing receipts were hash-verified. The seven retained training directories used 32.57 GiB. At the final measurement the checkpoint volume had 52.31 GiB free and the local data disk had 22.82 GiB free. [Storage and provider state](CLOSEOUT.json).

The AutoDL console showed the single-A800 instance powered off at 16:09:31 PST. The seven-endpoint D batch was complete and Qwen B3 training was awaiting Claude’s pre-review. [Corrected screen and scientific diff](../amendment11_b3_addendum3_screen_v1/README.md).
