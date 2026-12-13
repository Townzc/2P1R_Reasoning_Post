# S5 · Qwen model size on GSM8K

Scientific commit `4b02471d4dc3932a9f0bb33c7307e4d2bd5f72dc`. [Frozen analysis](ANALYSIS.json) · [Input index](../S5_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Supported |
| --- | --- | --- |
| S5-a | 0.5B P − L meets the positive threshold | Yes |
| S5-b | 0.5B P − R meets the positive threshold | Yes |
| S5-c | 0.5B K8 − R meets the positive threshold | Yes |
| S5-d | 3B P − R meets the positive threshold | Yes |
| S5-e | 3B K8 − R meets the positive threshold | No |
| S5-f | 3B P − L falls below the threshold | Yes |
| S5-g | P − L strictly shrinks from 0.5B to 1.5B to 3B | No |
| S5-h | L − R falls below the threshold for both new students | No |
| S5-i | Sampling agrees on S5-a, S5-b and S5-d | Yes |
| S5-j | Untuned greedy is below 45% for 0.5B and above 65% for 3B | No |
| S5-k | At least three 3B arms select a rate at or below 3e-6 | Yes |

## Analysis

Intervals use 10,000 paired bootstrap resamples of test questions. The threshold requires an absolute gap of at least three percentage points and a 95% interval excluding zero. A directed prediction requires a positive difference.

Rates are selected on odd questions and applied to even questions, then reversed. Ties favor the smaller rate. Full-test maxima are descriptive. L uses 512 questions for two epochs, P uses 4,096 for two epochs and R uses the L file for sixteen epochs. K8 uses 512 questions with eight solutions each for two epochs.

All new fits use seed 17. Greedy is primary. Sampling averages eight draws per question. The middle student uses the released seed-17 H4 greedy reference.

The 3B P trial at 3e-6 took 22.70 minutes including both evaluations and scoring. The full three-rate grid remained eligible.

| Student | New untuned % | P − L pp | P − R pp | K8 − R pp | L − R pp |
| --- | --- | --- | --- | --- | --- |
| Qwen 0.5B Instruct | 49.13 | +4.40 | +8.64 | +10.24 | +4.25 |
| Qwen 1.5B Instruct | — | +6.44 | +7.81 | +4.25 | +1.36 |
| Qwen 3B Instruct | 86.20 | +2.88 | +4.17 | +2.81 | +1.29 |

## Qwen 0.5B Instruct

| Arm | Rate | Greedy % | Sampled % |
| --- | --- | --- | --- |
| L | 3e-6 | 45.11 | 39.00 |
| L | 1e-6 | 41.02 | 33.67 |
| L | 1e-5 | 43.44 | 38.76 |
| P | 3e-6 | 49.96 | 45.38 |
| P | 1e-6 | 49.66 | 42.97 |
| P | 1e-5 | 46.63 | 44.05 |
| K8 | 3e-6 | 51.10 | 44.29 |
| K8 | 1e-6 | 48.29 | 42.44 |
| K8 | 1e-5 | 44.58 | 40.41 |
| R | 3e-6 | 40.86 | 39.51 |
| R | 1e-6 | 37.60 | 36.76 |
| R | 1e-5 | 35.25 | 34.03 |

Boundary extensions were P closed, R closed.

Cross-fitted greedy differences from the untuned snapshot in percentage points were L -4.02, P +0.38, K8 +1.97, R -8.26.

### Greedy

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 45.11 | 3e-6 | 45.11 |
| P | 1e-6, 3e-6, 1e-5 | 1e-6 | 3e-6 | 49.51 | 3e-6 | 49.96 |
| K8 | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 51.10 | 3e-6 | 51.10 |
| R | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 40.86 | 3e-6 | 40.86 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +4.40 | [+1.74, +7.05] | 17 (+4.40) | threshold met | +4.85 | [+2.12, +7.58] |
| P − K8 | -1.59 | [-4.17, +0.91] | 17 (-1.59) | below threshold | -1.14 | [-3.79, +1.36] |
| P − R | +8.64 | [+5.84, +11.52] | 17 (+8.64) | threshold met | +9.10 | [+6.22, +11.98] |
| L − R | +4.25 | [+1.21, +7.20] | 17 (+4.25) | threshold met | +4.25 | [+1.21, +7.20] |
| K8 − R | +10.24 | [+7.43, +13.12] | 17 (+10.24) | threshold met | +10.24 | [+7.43, +13.12] |

### Sampled

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 39.00 | 3e-6 | 39.00 |
| P | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 45.38 | 3e-6 | 45.38 |
| K8 | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 44.29 | 3e-6 | 44.29 |
| R | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 39.51 | 3e-6 | 39.51 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +6.39 | [+5.23, +7.54] | 17 (+6.39) | threshold met | +6.39 | [+5.23, +7.54] |
| P − K8 | +1.10 | [+0.05, +2.17] | 17 (+1.10) | below threshold | +1.10 | [+0.05, +2.17] |
| P − R | +5.88 | [+4.38, +7.39] | 17 (+5.88) | threshold met | +5.88 | [+4.38, +7.39] |
| L − R | -0.51 | [-2.05, +1.00] | 17 (-0.51) | below threshold | -0.51 | [-2.05, +1.00] |
| K8 − R | +4.78 | [+3.32, +6.30] | 17 (+4.78) | threshold met | +4.78 | [+3.32, +6.30] |

## Qwen 1.5B Instruct

### Greedy

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5, 3e-5 | 3e-6 | 3e-6 | 67.02 | 3e-6 | 67.02 |
| P | 1e-6, 3e-6, 1e-5, 3e-5 | 3e-6 | 3e-6 | 73.46 | 3e-6 | 73.46 |
| K8 | 1e-6, 3e-6, 1e-5, 3e-5 | 1e-6 | 3e-6 | 69.90 | 3e-6 | 70.89 |
| R | 1e-6, 3e-6, 1e-5, 3e-5 | 3e-6 | 3e-6 | 65.66 | 3e-6 | 65.66 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +6.44 | [+4.17, +8.79] | 17 (+6.44) | threshold met | +6.44 | [+4.17, +8.79] |
| P − K8 | +3.56 | [+1.44, +5.69] | 17 (+3.56) | threshold met | +2.58 | [+0.38, +4.78] |
| P − R | +7.81 | [+5.16, +10.54] | 17 (+7.81) | threshold met | +7.81 | [+5.16, +10.54] |
| L − R | +1.36 | [-1.29, +4.02] | 17 (+1.36) | below threshold | +1.36 | [-1.29, +4.02] |
| K8 − R | +4.25 | [+1.67, +6.90] | 17 (+4.25) | threshold met | +5.23 | [+2.65, +7.88] |

## Qwen 3B Instruct

| Arm | Rate | Greedy % | Sampled % |
| --- | --- | --- | --- |
| L | 3e-6 | 78.85 | 75.21 |
| L | 1e-6 | 76.42 | 71.03 |
| L | 1e-5 | 76.19 | 75.16 |
| P | 3e-6 | 81.73 | 80.23 |
| P | 1e-6 | 79.15 | 77.76 |
| P | 1e-5 | 79.30 | 77.06 |
| K8 | 3e-6 | 80.59 | 79.32 |
| K8 | 1e-6 | 81.12 | 77.40 |
| K8 | 1e-5 | 75.06 | 73.12 |
| R | 3e-6 | 77.56 | 76.19 |
| R | 1e-6 | 71.34 | 71.32 |
| R | 1e-5 | 66.94 | 67.12 |

Boundary extensions were P closed, R closed.

Cross-fitted greedy differences from the untuned snapshot in percentage points were L -7.35, P -4.47, K8 -5.84, R -8.64.

### Greedy

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 78.85 | 3e-6 | 78.85 |
| P | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 81.73 | 3e-6 | 81.73 |
| K8 | 1e-6, 3e-6, 1e-5 | 1e-6 | 3e-6 | 80.36 | 1e-6 | 81.12 |
| R | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 77.56 | 3e-6 | 77.56 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +2.88 | [+0.76, +5.00] | 17 (+2.88) | below threshold | +2.88 | [+0.76, +5.00] |
| P − K8 | +1.36 | [-0.61, +3.34] | 17 (+1.36) | below threshold | +0.61 | [-1.36, +2.58] |
| P − R | +4.17 | [+1.97, +6.37] | 17 (+4.17) | threshold met | +4.17 | [+1.97, +6.37] |
| L − R | +1.29 | [-0.99, +3.64] | 17 (+1.29) | below threshold | +1.29 | [-0.99, +3.64] |
| K8 − R | +2.81 | [+0.53, +5.16] | 17 (+2.81) | below threshold | +3.56 | [+1.29, +5.84] |

The full-test maximum lies at a tested boundary for K8 at 1e-6. This limits conclusions about rates outside the grid.

### Sampled

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 3e-6 | 1e-5 | 75.06 | 3e-6 | 75.21 |
| P | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 80.23 | 3e-6 | 80.23 |
| K8 | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 79.32 | 3e-6 | 79.32 |
| R | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 76.19 | 3e-6 | 76.19 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +5.17 | [+4.17, +6.19] | 17 (+5.17) | threshold met | +5.02 | [+4.09, +5.95] |
| P − K8 | +0.91 | [+0.06, +1.75] | 17 (+0.91) | below threshold | +0.91 | [+0.06, +1.75] |
| P − R | +4.04 | [+2.69, +5.44] | 17 (+4.04) | threshold met | +4.04 | [+2.69, +5.44] |
| L − R | -1.14 | [-2.45, +0.22] | 17 (-1.14) | below threshold | -0.99 | [-2.32, +0.39] |
| K8 − R | +3.13 | [+1.76, +4.53] | 17 (+3.13) | threshold met | +3.13 | [+1.76, +4.53] |

Built with Qwen. The 3B student is used for noncommercial research and evaluation under the [Qwen Research License Agreement](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/aa8e72537993ba99e69dfaafa59ed015b17504d1/LICENSE).

### Conditional decisions

[3B time trial](TIME_TRIAL.json) · [Qwen 0.5B Instruct P](BOUNDARY_qwen_05b_instruct_P.json) · [Qwen 0.5B Instruct R](BOUNDARY_qwen_05b_instruct_R.json) · [Qwen 3B Instruct P](BOUNDARY_qwen_3b_instruct_P.json) · [Qwen 3B Instruct R](BOUNDARY_qwen_3b_instruct_R.json)

## Execution

Time sums recorded training and evaluation phases. Each endpoint ran on one physical GPU. The evidence index links the files used by the estimator.

| Student | Task | Arm | Rate | Seed | GPU | Minutes | Evidence | Weights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen 0.5B Instruct | gsm8k | Untuned | — | 17 | 0 | 1.09 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_base_s17/VERIFIED.json) | Untuned |
| Qwen 0.5B Instruct | gsm8k | L | 3e-6 | 17 | 0 | 5.31 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e2_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | P | 3e-6 | 17 | 0 | 8.60 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p4096_k1_e2_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p4096_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | K8 | 3e-6 | 17 | 0 | 8.63 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k8_e2_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k8_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | R | 3e-6 | 17 | 0 | 8.52 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e16_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e16_lr3em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | L | 1e-6 | 17 | 0 | 6.09 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e2_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | P | 1e-6 | 17 | 0 | 8.61 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p4096_k1_e2_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p4096_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | K8 | 1e-6 | 17 | 0 | 8.50 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k8_e2_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k8_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | R | 1e-6 | 17 | 0 | 8.80 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e16_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e16_lr1em06_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | L | 1e-5 | 17 | 0 | 5.20 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e2_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e2_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | P | 1e-5 | 17 | 0 | 8.67 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p4096_k1_e2_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p4096_k1_e2_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | K8 | 1e-5 | 17 | 0 | 8.95 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k8_e2_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k8_e2_s17/RETIREMENT.json) |
| Qwen 0.5B Instruct | gsm8k | R | 1e-5 | 17 | 0 | 8.44 | [Receipt](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e16_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_05b_instruct_gsm8k_p512_k1_e16_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | Untuned | — | 17 | 0 | 1.36 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_base_s17/VERIFIED.json) | Untuned |
| Qwen 3B Instruct | gsm8k | L | 3e-6 | 17 | 0 | 10.39 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e2_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | P | 3e-6 | 17 | 0 | 22.61 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | K8 | 3e-6 | 17 | 0 | 22.24 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k8_e2_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k8_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | R | 3e-6 | 17 | 0 | 19.22 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e16_lr3em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e16_lr3em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | L | 1e-6 | 17 | 0 | 11.44 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e2_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | P | 1e-6 | 17 | 0 | 24.46 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | K8 | 1e-6 | 17 | 0 | 22.57 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k8_e2_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k8_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | R | 1e-6 | 17 | 0 | 23.68 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e16_lr1em06_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e16_lr1em06_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | L | 1e-5 | 17 | 0 | 11.78 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e2_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e2_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | P | 1e-5 | 17 | 0 | 24.74 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | K8 | 1e-5 | 17 | 0 | 23.23 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k8_e2_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k8_e2_s17/RETIREMENT.json) |
| Qwen 3B Instruct | gsm8k | R | 1e-5 | 17 | 0 | 24.37 | [Receipt](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e16_s17/VERIFIED.json) | [Retired](../cells/s5_qwen_3b_instruct_gsm8k_p512_k1_e16_s17/RETIREMENT.json) |

## First-step loss

Each comparison uses all available runs with the same student, training bytes and seed. The maximum allowed difference is 0.0002. Recorded means no earlier match was available.

| Student | Task | Arm | Rate | Seed | GPU | Steps | Loss | References | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen 0.5B Instruct | gsm8k | L | 3e-6 | 17 | 0 | 128 | 0.6111 | 0 | Recorded |
| Qwen 0.5B Instruct | gsm8k | P | 3e-6 | 17 | 0 | 1024 | 0.5547 | 0 | Recorded |
| Qwen 0.5B Instruct | gsm8k | K8 | 3e-6 | 17 | 0 | 1024 | 0.6069 | 0 | Recorded |
| Qwen 0.5B Instruct | gsm8k | R | 3e-6 | 17 | 0 | 1024 | 0.6111 | 1 | Pass |
| Qwen 0.5B Instruct | gsm8k | L | 1e-6 | 17 | 0 | 128 | 0.6111 | 2 | Pass |
| Qwen 0.5B Instruct | gsm8k | P | 1e-6 | 17 | 0 | 1024 | 0.5547 | 1 | Pass |
| Qwen 0.5B Instruct | gsm8k | K8 | 1e-6 | 17 | 0 | 1024 | 0.6069 | 1 | Pass |
| Qwen 0.5B Instruct | gsm8k | R | 1e-6 | 17 | 0 | 1024 | 0.6111 | 3 | Pass |
| Qwen 0.5B Instruct | gsm8k | L | 1e-5 | 17 | 0 | 128 | 0.6111 | 4 | Pass |
| Qwen 0.5B Instruct | gsm8k | P | 1e-5 | 17 | 0 | 1024 | 0.5547 | 2 | Pass |
| Qwen 0.5B Instruct | gsm8k | K8 | 1e-5 | 17 | 0 | 1024 | 0.6069 | 2 | Pass |
| Qwen 0.5B Instruct | gsm8k | R | 1e-5 | 17 | 0 | 1024 | 0.6111 | 5 | Pass |
| Qwen 3B Instruct | gsm8k | L | 3e-6 | 17 | 0 | 128 | 0.5719 | 0 | Recorded |
| Qwen 3B Instruct | gsm8k | P | 3e-6 | 17 | 0 | 1024 | 0.5370 | 0 | Recorded |
| Qwen 3B Instruct | gsm8k | K8 | 3e-6 | 17 | 0 | 1024 | 0.6870 | 0 | Recorded |
| Qwen 3B Instruct | gsm8k | R | 3e-6 | 17 | 0 | 1024 | 0.5719 | 1 | Pass |
| Qwen 3B Instruct | gsm8k | L | 1e-6 | 17 | 0 | 128 | 0.5719 | 2 | Pass |
| Qwen 3B Instruct | gsm8k | P | 1e-6 | 17 | 0 | 1024 | 0.5370 | 1 | Pass |
| Qwen 3B Instruct | gsm8k | K8 | 1e-6 | 17 | 0 | 1024 | 0.6870 | 1 | Pass |
| Qwen 3B Instruct | gsm8k | R | 1e-6 | 17 | 0 | 1024 | 0.5719 | 3 | Pass |
| Qwen 3B Instruct | gsm8k | L | 1e-5 | 17 | 0 | 128 | 0.5719 | 4 | Pass |
| Qwen 3B Instruct | gsm8k | P | 1e-5 | 17 | 0 | 1024 | 0.5370 | 2 | Pass |
| Qwen 3B Instruct | gsm8k | K8 | 1e-5 | 17 | 0 | 1024 | 0.6870 | 2 | Pass |
| Qwen 3B Instruct | gsm8k | R | 1e-5 | 17 | 0 | 1024 | 0.5719 | 5 | Pass |
