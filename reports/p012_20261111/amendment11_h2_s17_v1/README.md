# H2 learning-rate grid

All twelve cells use Llama-3.2-1B-Instruct × GSM8K on the A800. H2 supplies eight new runs and H1 supplies the four P and R runs at the two off-center learning rates.

| Arm | 3e-6 | 1e-5 | 3e-5 | Cross-fitted accuracy |
|---|---|---|---|---|
| L | [49.51%](a11_h2_llama_instruct_gsm8k_p512_k1_e2_lr3em06_s17_v1_greedy_v1.zip) | [45.87%](a11_h2_llama_instruct_gsm8k_p512_k1_e2_s17_v1_greedy_v1.zip) | [29.34%](a11_h2_llama_instruct_gsm8k_p512_k1_e2_lr3em05_s17_v1_greedy_v1.zip) | 49.51% |
| P | [53.90%](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em06_s17_v1_greedy_v1.zip) | [51.40%](a11_h2_llama_instruct_gsm8k_p4096_k1_e2_s17_v1_greedy_v1.zip) | [42.30%](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em05_s17_v1_greedy_v1.zip) | 53.90% |
| K8 | [55.12%](a11_h2_llama_instruct_gsm8k_p512_k8_e2_lr3em06_s17_v1_greedy_v1.zip) | [45.64%](a11_h2_llama_instruct_gsm8k_p512_k8_e2_s17_v1_greedy_v1.zip) | [28.43%](a11_h2_llama_instruct_gsm8k_p512_k8_e2_lr3em05_s17_v1_greedy_v1.zip) | 55.12% |
| R | [47.61%](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p512_k1_e16_lr3em06_s17_v1_greedy_v1.zip) | [33.66%](a11_h2_llama_instruct_gsm8k_p512_k1_e16_s17_v1_greedy_v1.zip) | [18.04%](../amendment11_h1_s17_v1/a11_h1_llama_instruct_gsm8k_p512_k1_e16_lr3em05_s17_v1_greedy_v1.zip) | 47.61% |

| Contrast | 3e-6 (pp) | 1e-5 (pp) | 3e-5 (pp) | Cross-fitted (pp) |
|---|---|---|---|---|
| P − L | +4.40 [+1.67, +7.13] | +5.53 [+2.81, +8.34] | +12.96 [+10.16, +15.77] | +4.40 [+1.67, +7.13] |
| P − K8 | -1.21 [-3.71, +1.36] | +5.76 [+3.03, +8.57] | +13.87 [+11.14, +16.68] | -1.21 [-3.71, +1.36] |
| P − R | +6.29 [+3.56, +9.02] | +17.74 [+14.86, +20.55] | +24.26 [+21.53, +26.99] | +6.29 [+3.56, +9.02] |
| L − R | +1.90 [-0.76, +4.62] | +12.21 [+9.47, +14.94] | +11.30 [+8.72, +13.87] | +1.90 [-0.76, +4.62] |
| K8 − R | +7.51 [+4.78, +10.31] | +11.98 [+9.17, +14.78] | +10.39 [+7.81, +12.89] | +7.51 [+4.78, +10.31] |

| Arm | Selected on odd, applied to even | Selected on even, applied to odd | Best rate on the full test | Full-test accuracy upper bound | A800 − original at 1e-5 (pp) |
|---|---|---|---|---|---|
| L | 3e-06 | 3e-06 | 3e-06 | 49.51% | -1.21 [-2.65, +0.23] |
| P | 3e-06 | 3e-06 | 3e-06 | 53.90% | -0.30 [-2.20, +1.59] |
| K8 | 3e-06 | 3e-06 | 3e-06 | 55.12% | -0.15 [-1.97, +1.67] |
| R | 3e-06 | 3e-06 | 3e-06 | 47.61% | -2.27 [-4.85, +0.23] |

## Same-platform E1 comparisons

The central-rate R replication fell outside the two-point platform tolerance. The following Llama Instruct × GSM8K comparisons use the H2 A800 L, P and R endpoints at 1e-5 and the original A800 E1 endpoints.

| Epochs | A800 correct / questions | Accuracy | Difference from 2 epochs (pp, 95% interval) |
|---|---|---|---|
| 1 | 572/1,319 | 43.37% | -2.50 [-5.16, +0.15] |
| 2 | 605/1,319 | 45.87% | Reference |
| 4 | 577/1,319 | 43.75% | -2.12 [-4.78, +0.53] |
| 8 | 519/1,319 | 39.35% | -6.52 [-9.25, -3.79] |
| 16 | 444/1,319 | 33.66% | -12.21 [-14.94, -9.47] |

| Equal-budget training questions | A800 accuracy | Difference from preceding row (pp, 95% interval) |
|---|---|---|
| 4,096 | 51.40% | Reference |
| 2,048 | 46.85% | -4.55 [-7.43, -1.74] |
| 1,024 | 41.39% | -5.46 [-8.34, -2.58] |
| 512 | 33.66% | -7.73 [-10.46, -5.00] |

| Additional paired contrast | Difference (pp, 95% interval) |
|---|---|
| (2,048, 1, 4) − A800 L | +0.99 [-1.90, +3.79] |
| E1 R′ − H2 R | +1.44 [-1.29, +4.09] |

The highest A800 accuracy occurred at 2 epochs. The registered decisions were E1-a met, E1-b met, E1-c met. [Original E1 results and loss curves](../amendment11_e1_s17_v1/README.md).

The cross-fit uses odd and even positions in the frozen test file. Each half selects the learning rate applied to the other half, with ties going to the smaller rate. Differences carry paired 95% bootstrap intervals. The JSON includes the separate full-test-selected upper bounds, fold selections and same-rate A800 versus original-platform differences.

## Registered predictions

| Prediction | Result |
|---|---|
| H2-a · All four central-rate replications are within 2 points of the original platform | Unmet |
| H2-b · R reaches or exceeds L at 3e-6 | Unmet |
| H2-c · L exceeds R by at least 3 points at 3e-5 with an interval excluding zero | Met |
| H2-d · Cross-fitted P − R is at least 3 points with an interval excluding zero | Met |
| H2-e · Cross-fitted P − K8 is at least 3 points with an interval excluding zero | Unmet |

[Complete analysis](H2_ANALYSIS.json) · [Preregistered protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9775e6ed/audit/claude/20261203e/P012_AMENDMENT_11_ADDENDUM_4.md).
