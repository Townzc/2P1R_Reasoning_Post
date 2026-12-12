# E2 · Numeric epoch ladders

Scientific commit `39337ea243bcc2fdee166da827f05172081c2d49`. [Frozen analysis](ANALYSIS.json) · [Input index](../E2_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Supported |
| --- | --- | --- |
| E2-a | Llama MATH accuracy strictly decreases | No |
| E2-b | Qwen MATH accuracy strictly decreases | Yes |
| E2-c | Both MATH four-epoch scores trail L by at least 1.5 pp | Yes |
| E2-g | At least five of six new GSM8K points are within 3 pp of L | No |

## Analysis

Intervals use 10,000 paired bootstrap resamples of test questions. The threshold requires an absolute gap of at least three percentage points and a 95% interval excluding zero. A directed prediction requires a positive difference.

Both interior points reuse the 512-parent L file at seed 17. L is two epochs and R is sixteen. Each interval resamples question IDs jointly.

3 of six new GSM8K endpoints are within three percentage points of their own L.

### Llama Instruct on MATH at 3e-6

| Epochs | Steps | Correct | Accuracy % |
| --- | --- | --- | --- |
| 2 | 128 | 1559 | 31.18 |
| 4 | 256 | 1444 | 28.88 |
| 8 | 512 | 1209 | 24.18 |
| 16 | 1024 | 1244 | 24.88 |

The four points do not form a strictly decreasing sequence.

| Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- |
| E4 − L | -2.30 | [-3.50, -1.12] | below threshold |
| E4 − R | +4.00 | [+2.84, +5.18] | threshold met |
| E8 − L | -7.00 | [-8.26, -5.74] | threshold met |
| E8 − R | -0.70 | [-1.82, +0.44] | below threshold |

### Qwen 1.5B Instruct on MATH at 3e-6

| Epochs | Steps | Correct | Accuracy % |
| --- | --- | --- | --- |
| 2 | 128 | 2290 | 45.80 |
| 4 | 256 | 2214 | 44.28 |
| 8 | 512 | 1832 | 36.64 |
| 16 | 1024 | 1764 | 35.28 |

Accuracy strictly decreases across all four points.

| Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- |
| E4 − L | -1.52 | [-2.70, -0.32] | below threshold |
| E4 − R | +9.00 | [+7.68, +10.32] | threshold met |
| E8 − L | -9.16 | [-10.50, -7.82] | threshold met |
| E8 − R | +1.36 | [+0.06, +2.64] | below threshold |

### Llama Instruct on GSM8K at 3e-6

| Epochs | Steps | Correct | Accuracy % |
| --- | --- | --- | --- |
| 2 | 128 | 653 | 49.51 |
| 4 | 256 | 604 | 45.79 |
| 8 | 512 | 624 | 47.31 |
| 16 | 1024 | 628 | 47.61 |

The four points do not form a strictly decreasing sequence.

| Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- |
| E4 − L | -3.71 | [-6.29, -1.06] | threshold met |
| E4 − R | -1.82 | [-4.47, +0.91] | below threshold |
| E8 − L | -2.20 | [-4.93, +0.53] | below threshold |
| E8 − R | -0.30 | [-2.81, +2.20] | below threshold |

### Llama base on GSM8K at 1e-5

| Epochs | Steps | Correct | Accuracy % |
| --- | --- | --- | --- |
| 2 | 128 | 204 | 15.47 |
| 4 | 256 | 225 | 17.06 |
| 8 | 512 | 191 | 14.48 |
| 16 | 1024 | 178 | 13.50 |

The four points do not form a strictly decreasing sequence.

| Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- |
| E4 − L | +1.59 | [-0.68, +3.79] | below threshold |
| E4 − R | +3.56 | [+1.29, +5.91] | threshold met |
| E8 − L | -0.99 | [-3.18, +1.29] | below threshold |
| E8 − R | +0.99 | [-1.21, +3.26] | below threshold |

### Qwen 1.5B Instruct on GSM8K at 3e-6

| Epochs | Steps | Correct | Accuracy % |
| --- | --- | --- | --- |
| 2 | 128 | 884 | 67.02 |
| 4 | 256 | 928 | 70.36 |
| 8 | 512 | 830 | 62.93 |
| 16 | 1024 | 866 | 65.66 |

The four points do not form a strictly decreasing sequence.

| Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- |
| E4 − L | +3.34 | [+0.91, +5.76] | threshold met |
| E4 − R | +4.70 | [+2.20, +7.28] | threshold met |
| E8 − L | -4.09 | [-6.67, -1.44] | threshold met |
| E8 − R | -2.73 | [-5.23, -0.23] | below threshold |

## Execution

Time sums recorded training and evaluation phases. Each endpoint ran on one physical GPU. The evidence index links the files used by the estimator.

| Student | Task | Arm | Rate | Seed | GPU | Minutes | Evidence | Weights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | gsm8k | E4 | 3e-6 | 17 | 0 | 3.47 | [Receipt](../cells/e2_llama_instruct_gsm8k_p512_k1_e4_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_llama_instruct_gsm8k_p512_k1_e4_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | gsm8k | E8 | 3e-6 | 17 | 0 | 4.51 | [Receipt](../cells/e2_llama_instruct_gsm8k_p512_k1_e8_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_llama_instruct_gsm8k_p512_k1_e8_lr3em06_s17/RETIREMENT.json) |
| Llama base | gsm8k | E4 | 1e-5 | 17 | 0 | 4.11 | [Receipt](../cells/e2_llama_base_gsm8k_p512_k1_e4_s17/VERIFIED.json) | [Retired](../cells/e2_llama_base_gsm8k_p512_k1_e4_s17/RETIREMENT.json) |
| Llama base | gsm8k | E8 | 1e-5 | 17 | 0 | 4.43 | [Receipt](../cells/e2_llama_base_gsm8k_p512_k1_e8_s17/VERIFIED.json) | [Retired](../cells/e2_llama_base_gsm8k_p512_k1_e8_s17/RETIREMENT.json) |
| Qwen 1.5B Instruct | gsm8k | E4 | 3e-6 | 17 | 0 | 5.25 | [Receipt](../cells/e2_qwen_instruct_gsm8k_p512_k1_e4_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_qwen_instruct_gsm8k_p512_k1_e4_lr3em06_s17/RETIREMENT.json) |
| Qwen 1.5B Instruct | gsm8k | E8 | 3e-6 | 17 | 0 | 6.93 | [Receipt](../cells/e2_qwen_instruct_gsm8k_p512_k1_e8_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_qwen_instruct_gsm8k_p512_k1_e8_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | math | E4 | 3e-6 | 17 | 0 | 7.99 | [Receipt](../cells/e2_llama_instruct_math_p512_k1_e4_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_llama_instruct_math_p512_k1_e4_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | math | E8 | 3e-6 | 17 | 0 | 9.25 | [Receipt](../cells/e2_llama_instruct_math_p512_k1_e8_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_llama_instruct_math_p512_k1_e8_lr3em06_s17/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | E4 | 3e-6 | 17 | 0 | 8.78 | [Receipt](../cells/e2_qwen_instruct_math_p512_k1_e4_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_qwen_instruct_math_p512_k1_e4_lr3em06_s17/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | E8 | 3e-6 | 17 | 0 | 10.62 | [Receipt](../cells/e2_qwen_instruct_math_p512_k1_e8_lr3em06_s17/VERIFIED.json) | [Retired](../cells/e2_qwen_instruct_math_p512_k1_e8_lr3em06_s17/RETIREMENT.json) |

## First-step loss

Each comparison uses all available runs with the same student, training bytes and seed. The maximum allowed difference is 0.0002. Recorded means no earlier match was available.

| Student | Task | Arm | Rate | Seed | GPU | Steps | Loss | References | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | gsm8k | E4 | 3e-6 | 17 | 0 | 256 | 0.5956 | 12 | Pass |
| Llama Instruct | gsm8k | E8 | 3e-6 | 17 | 0 | 512 | 0.5956 | 13 | Pass |
| Llama base | gsm8k | E4 | 1e-5 | 17 | 0 | 256 | 0.9938 | 8 | Pass |
| Llama base | gsm8k | E8 | 1e-5 | 17 | 0 | 512 | 0.9938 | 9 | Pass |
| Qwen 1.5B Instruct | gsm8k | E4 | 3e-6 | 17 | 0 | 256 | 0.5147 | 8 | Pass |
| Qwen 1.5B Instruct | gsm8k | E8 | 3e-6 | 17 | 0 | 512 | 0.5147 | 9 | Pass |
| Llama Instruct | math | E4 | 3e-6 | 17 | 0 | 256 | 0.5924 | 6 | Pass |
| Llama Instruct | math | E8 | 3e-6 | 17 | 0 | 512 | 0.5924 | 7 | Pass |
| Qwen 1.5B Instruct | math | E4 | 3e-6 | 17 | 0 | 256 | 0.5463 | 10 | Pass |
| Qwen 1.5B Instruct | math | E8 | 3e-6 | 17 | 0 | 512 | 0.5463 | 11 | Pass |
