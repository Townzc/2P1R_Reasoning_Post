# Amendment 11 E1, seed 17

12 of 12 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_math_p1024_k1_e8](a11_e1_qwen_instruct_math_p1024_k1_e8_s17_v1_greedy_v1.zip) | 1,814 / 5,000 | 36.28% | 718.85 | 253.40 | 77,297 / 70,399 |
| [qwen_instruct_math_p2048_k1_e4](a11_e1_qwen_instruct_math_p2048_k1_e4_s17_v1_greedy_v1.zip) | 1,926 / 5,000 | 38.52% | 720.42 | 292.04 | 67,975 / 70,399 |
| [qwen_instruct_math_p512_k1_e1](a11_e1_qwen_instruct_math_p512_k1_e1_s17_v1_greedy_v1.zip) | 2,030 / 5,000 | 40.60% | 61.26 | 512.83 | 78,215 / 70,399 |
| [qwen_instruct_math_p512_k1_e16](a11_e1_qwen_instruct_math_p512_k1_e16_s17_v1_greedy_v1.zip) | 1,642 / 5,000 | 32.84% | 1784.16 | 250.45 | 77,189 / 70,399 |
| [qwen_instruct_math_p512_k1_e4](a11_e1_qwen_instruct_math_p512_k1_e4_s17_v1_greedy_v1.zip) | 1,976 / 5,000 | 39.52% | 190.21 | 293.58 | 78,215 / 70,399 |
| [qwen_instruct_math_p512_k1_e8](a11_e1_qwen_instruct_math_p512_k1_e8_s17_v1_greedy_v1.zip) | 1,750 / 5,000 | 35.00% | 365.94 | 270.66 | 78,215 / 70,399 |
| [llama_instruct_gsm8k_p1024_k1_e8](a11_e1_llama_instruct_gsm8k_p1024_k1_e8_s17_v1_greedy_v1.zip) | 546 / 1,319 | 41.39% | 307.34 | 61.46 | 46,397 / 69,985 |
| [llama_instruct_gsm8k_p2048_k1_e4](a11_e1_llama_instruct_gsm8k_p2048_k1_e4_s17_v1_greedy_v1.zip) | 618 / 1,319 | 46.85% | 311.21 | 62.84 | 59,629 / 69,985 |
| [llama_instruct_gsm8k_p512_k1_e1](a11_e1_llama_instruct_gsm8k_p512_k1_e1_s17_v1_greedy_v1.zip) | 572 / 1,319 | 43.37% | 34.06 | 65.70 | 37,407 / 69,983 |
| [llama_instruct_gsm8k_p512_k1_e16](a11_e1_llama_instruct_gsm8k_p512_k1_e16_s17_v1_greedy_v1.zip) | 463 / 1,319 | 35.10% | 1142.32 | 60.62 | 42,605 / 69,985 |
| [llama_instruct_gsm8k_p512_k1_e4](a11_e1_llama_instruct_gsm8k_p512_k1_e4_s17_v1_greedy_v1.zip) | 577 / 1,319 | 43.75% | 87.94 | 62.94 | 37,407 / 69,983 |
| [llama_instruct_gsm8k_p512_k1_e8](a11_e1_llama_instruct_gsm8k_p512_k1_e8_s17_v1_greedy_v1.zip) | 519 / 1,319 | 39.35% | 161.11 | 60.81 | 37,407 / 69,985 |

Of the trained endpoints in this report, 12 used the original local data disk and 0 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Registered analysis

[Full calculations](E1_ANALYSIS.json). Intervals use the registered question-paired bootstrap, conditional on training seed 17.

| Setting | Accuracy for 1 / 2 / 4 / 8 / 16 epochs (%) | Best epoch | E1-a |
|---|---|---:|---|
| Llama Instruct × GSM8K | 43.37 / 47.08 / 43.75 / 39.35 / 35.94 | 2 | Met |
| Qwen Instruct × MATH | 40.60 / 42.88 / 39.52 / 35.00 / 32.72 | 2 | Met |

In both E1-a series the two-epoch point uses the original platform’s seed-17 L endpoint and the sixteen-epoch point uses its R endpoint. The one-, four- and eight-epoch points were measured on the A800. The separately reported A800 R′ replay supplies the loss curve.

For Llama Instruct × GSM8K, H2 subsequently repeated L, P and R on the A800. The paired comparisons using those A800 reference endpoints are available alongside the replication results. [Same-platform E1 comparisons](../amendment11_h2_s17_v1/README.md#same-platform-e1-comparisons).

| Paired contrast (pp, 95% interval) | Llama Instruct × GSM8K | Qwen Instruct × MATH |
|---|---:|---:|
| 1 epoch − 2 epochs, 512 problems | -3.71 [-6.37, -1.06] | -2.28 [-3.50, -1.08] |
| 4 epochs − 2 epochs, 512 problems | -3.34 [-5.99, -0.61] | -3.36 [-4.64, -2.10] |
| (2,048, 1, 4) − L | -0.23 [-3.11, +2.58] | -4.36 [-5.72, -3.00] |

| Setting | Held-out NLL minimum (epoch) | Held-out NLL at epoch 16 | Rise from minimum | R′ / original R accuracy (%) | E1-b |
|---|---:|---:|---:|---:|---|
| Llama Instruct × GSM8K | 0.3895 (1) | 0.9063 | 132.69% | 35.10 / 35.94 | Met |
| Qwen Instruct × MATH | 0.4220 (1) | 1.2662 | 200.03% | 32.84 / 32.72 | Met |

| Setting | Equal-budget accuracy for 4,096 / 2,048 / 1,024 / 512 problems (%) | E1-c |
|---|---|---|
| Llama Instruct × GSM8K | 51.71 / 46.85 / 41.39 / 35.94 | Met |
| Qwen Instruct × MATH | 42.94 / 38.52 / 36.28 / 32.72 | Met |

From the repository root, run the following command in the registered NumPy environment. It recomputes the accuracy contrasts and the training and held-out NLL for all 34 epoch records by weighting the original bucket losses by their target-token counts.

```sh
python -m operations.p012.a11_e1_analysis
```
