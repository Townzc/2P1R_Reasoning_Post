# Amendment 11 B0 platform check

Qwen2.5-1.5B-Instruct, seed 17, full-parameter fine-tuning and greedy evaluation. Each row pairs the local run with the formal seed-17 result on the same questions. L used 512 training problems, P used 4,096. Both used one solution and two epochs.

| Task | Arm | GPU | Correct | Accuracy | Reference | Change (pp) | Train (s) | Eval (s) | Train peak (MiB) | Eval peak (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GSM8K | [L](gsm8k_L_evidence.zip) | 1 | 866/1,319 | 65.656% | 65.580% | +0.076 | 68.67 | 83.61 | 57,241 | 70,399 |
| GSM8K | [P](gsm8k_P_evidence.zip) | 1 | 927/1,319 | 70.281% | 69.750% | +0.531 | 443.29 | 79.11 | 74,855 | 70,399 |
| MATH | [L](math_L_evidence.zip) | 2 | 2,158/5,000 | 43.160% | 42.880% | +0.280 | 105.79 | 369.29 | 78,215 | 70,399 |
| MATH | [P](math_P_evidence.zip) | 2 | 2,174/5,000 | 43.480% | 42.940% | +0.540 | 721.37 | 366.39 | 78,865 | 70,399 |

Platform criterion (absolute difference at most 2.0 percentage points in each cell): **pass**. The maximum absolute difference was 0.540 percentage points.

Training and evaluation used the same clean scientific checkout, `0ed61b4d932d2a7016ffaebd0fca7f9e33acd2da`. Its HEAD matched `P012_CODE_COMMIT` on both devices. The separate reviewed evaluation adapter ran from `5fee21ccdc7652337747c4c150dbecd5d26e34a6` (SHA-256 `9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc`). GPU-1 used physical index 0 and GPU-2 used index 1. The [four transport receipts](transport) bind the original worker command and verified device to each evaluation.

Training time is the training worker's wall time. Evaluation time includes generation and scoring. Memory peaks are device memory in MiB sampled every 200 ms. [Reconciliation](B0_RECONCILED.json) records full-precision values, generation-only times, paired reference counts and archive hashes.

GSM8K-L used evaluation attempt 2 with its original training checkpoint. Attempt 1 stopped during vLLM device initialization after 19.584 seconds, produced zero outputs and had no score. Its original directory was preserved. The table reports the successful attempt. [Failure receipt and hashes](INCIDENT.json)
