# H5 · GSM8K rate selection for two more students

Llama base had a cross-fitted P − K8 difference of +6.52 pp (95% CI +4.55 to +8.49) (clear) and a P − R difference of +17.63 pp (95% CI +15.62 to +19.67) (clear).

Qwen Instruct had a cross-fitted P − K8 difference of +2.69 pp (95% CI +0.91 to +4.47) (indeterminate) and a P − R difference of +7.28 pp (95% CI +5.23 to +9.40) (clear).

The P versus K8 result depends on the student. It favored new questions on Llama base, remained indeterminate on Qwen Instruct and met equivalence on Llama Instruct in Addendum 6.

Full-test best rates agreed across seeds for 4/8 arms. Sampled accuracy fell below greedy accuracy in 24/24 seed-29 runs.

Exploratory results from `ffc0c32fc8fbe6e51270bd3164952d3b7ff54567`. [Frozen analysis](ANALYSIS.json) · [Input index](../H5_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Met |
| --- | --- | --- |
| H5-a | Llama base has a clear positive P − K8 difference. | Yes |
| H5-b | Llama base L − R is not clear in either direction. | Yes |
| H5-c | Qwen Instruct has a clear positive P − K8 difference. | No |
| H5-d | Qwen Instruct P and K8 are equivalent. | No |
| H5-e | Qwen Instruct has a clear positive K8 − R difference. | Yes |
| H5-f | Both students have a clear positive P − R difference. | Yes |
| H5-g | Qwen Instruct L − R is not clear in either direction. | Yes |
| H5-h | At least six of eight arms select the same full-test rate across seeds. | No |
| H5-i | Sampled Llama base P − K8 reaches the positive threshold. | Yes |
| H5-j | Sampled Qwen Instruct P − K8 reaches the positive threshold. | No |
| H5-k | Sampled Qwen Instruct L − R falls below threshold in both directions. | Yes |
| H5-l | Sampling scores below greedy for at least 20 of 24 cells. | Yes |

## Analysis

Learning rates are selected on odd test questions and scored on even questions, then reversed. Ties select the smaller rate. Full-test maxima are descriptive. Intervals use 10,000 paired bootstrap resamples of questions. The threshold requires an absolute gap of at least 3 percentage points and a 95% interval excluding zero. A directed prediction needs a positive gap.

Two-seed results average each question across seeds before rate selection. A clear difference also requires consistent seed directions. Equivalence requires a 95% interval strictly inside ±3 points. Single-seed results report threshold attainment only.

The candidate rates were 1e-6, 3e-6 and 1e-5. Greedy combines the retained H4 seed-17 labels with H5 seed 29. Sampling uses only seed 29, with eight draws per question at temperature 0.7 and top-p 1. Historical seed-17 results at 3e-5 are descriptive.

### Llama base · greedy, seeds 17 and 29

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 16.00 | 1e-5 | 16.00 |
| P | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 31.27 | 1e-5 | 31.27 |
| K8 | 1e-6, 3e-6, 1e-5 | 1e-5 | 3e-6 | 24.75 | 3e-6 | 25.70 |
| R | 1e-6, 3e-6, 1e-5 | 1e-5 | 3e-6 | 13.65 | 3e-6 | 14.18 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +15.28 | [+13.31, +17.29] | 17 (+15.16), 29 (+15.39) | clear |
| P − K8 | +6.52 | [+4.55, +8.49] | 17 (+6.14), 29 (+6.90) | clear |
| P − R | +17.63 | [+15.62, +19.67] | 17 (+17.21), 29 (+18.04) | clear |
| L − R | +2.35 | [+0.80, +3.90] | 17 (+2.05), 29 (+2.65) | indeterminate |
| K8 − R | +11.11 | [+9.36, +12.85] | 17 (+11.07), 29 (+11.14) | clear |

Grid limit. The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5. Rates beyond the grid remain untested.

### Llama base · sampled, seed 29

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 14.07 | 1e-5 | 14.07 |
| P | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 28.51 | 1e-5 | 28.51 |
| K8 | 1e-6, 3e-6, 1e-5 | 1e-5 | 3e-6 | 22.48 | 1e-5 | 23.19 |
| R | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 13.85 | 1e-5 | 13.85 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +14.43 | [+13.11, +15.75] | 29 (+14.43) | threshold met |
| P − K8 | +6.03 | [+4.88, +7.16] | 29 (+6.03) | threshold met |
| P − R | +14.66 | [+13.18, +16.17] | 29 (+14.66) | threshold met |
| L − R | +0.23 | [-0.92, +1.37] | 29 (+0.23) | below threshold |
| K8 − R | +8.63 | [+7.34, +9.95] | 29 (+8.63) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5, K8 at 1e-5, R at 1e-5. Rates beyond the grid remain untested.

| Arm | Best rate, seed 17 | Best rate, seed 29 | Seed 17 at 3e-5 (%) |
| --- | --- | --- | --- |
| L | 1e-5 | 1e-5 | 12.13 |
| P | 1e-5 | 1e-5 | 27.29 |
| K8 | 3e-6 | 1e-5 | 17.97 |
| R | 3e-6 | 1e-5 | 9.02 |

### Qwen Instruct · greedy, seeds 17 and 29

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 1e-5 | 3e-6 | 66.98 | 3e-6 | 67.32 |
| P | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 73.12 | 3e-6 | 73.12 |
| K8 | 1e-6, 3e-6, 1e-5 | 1e-6 | 3e-6 | 70.43 | 1e-6 | 71.42 |
| R | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 65.85 | 3e-6 | 65.85 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +6.14 | [+4.28, +8.04] | 17 (+7.05), 29 (+5.23) | clear |
| P − K8 | +2.69 | [+0.91, +4.47] | 17 (+3.56), 29 (+1.82) | indeterminate |
| P − R | +7.28 | [+5.23, +9.40] | 17 (+7.81), 29 (+6.75) | clear |
| L − R | +1.14 | [-0.80, +3.07] | 17 (+0.76), 29 (+1.52) | indeterminate |
| K8 − R | +4.59 | [+2.54, +6.75] | 17 (+4.25), 29 (+4.93) | clear |

Grid limit. The full-test maximum lies at a tested boundary for K8 at 1e-6. Rates beyond the grid remain untested.

### Qwen Instruct · sampled, seed 29

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 65.66 | 1e-5 | 65.66 |
| P | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 70.34 | 3e-6 | 70.34 |
| K8 | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 69.31 | 3e-6 | 69.31 |
| R | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 65.53 | 3e-6 | 65.53 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +4.68 | [+3.53, +5.80] | 29 (+4.68) | threshold met |
| P − K8 | +1.02 | [+0.05, +2.00] | 29 (+1.02) | below threshold |
| P − R | +4.80 | [+3.33, +6.36] | 29 (+4.80) | threshold met |
| L − R | +0.12 | [-1.24, +1.55] | 29 (+0.12) | below threshold |
| K8 − R | +3.78 | [+2.35, +5.26] | 29 (+3.78) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for L at 1e-5. Rates beyond the grid remain untested.

| Arm | Best rate, seed 17 | Best rate, seed 29 | Seed 17 at 3e-5 (%) |
| --- | --- | --- | --- |
| L | 3e-6 | 1e-5 | 51.02 |
| P | 3e-6 | 3e-6 | 57.70 |
| K8 | 3e-6 | 1e-6 | 50.11 |
| R | 3e-6 | 3e-6 | 33.89 |

## Newly trained cells

| Student | Arm and receipt | Rate | Seed | Greedy | Greedy % | Capped | Final 64 loss | Sampled % | Capped draws | GPU and retirement |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama base | [L](../cells/h5_llama_base_gsm8k_p512_k1_e2_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 198/1319 | 15.01 | 51 | 0.45433 | 10.56 | 1311 | [0](../cells/h5_llama_base_gsm8k_p512_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Llama base | [P](../cells/h5_llama_base_gsm8k_p4096_k1_e2_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 398/1319 | 30.17 | 5 | 0.33450 | 24.85 | 27 | [0](../cells/h5_llama_base_gsm8k_p4096_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Llama base | [K8](../cells/h5_llama_base_gsm8k_p512_k8_e2_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 337/1319 | 25.55 | 5 | 0.29875 | 22.63 | 15 | [0](../cells/h5_llama_base_gsm8k_p512_k8_e2_lr3em06_s29/RETIREMENT.json) |
| Llama base | [R](../cells/h5_llama_base_gsm8k_p512_k1_e16_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 188/1319 | 14.25 | 8 | 0.00061 | 13.56 | 55 | [0](../cells/h5_llama_base_gsm8k_p512_k1_e16_lr3em06_s29/RETIREMENT.json) |
| Llama base | [L](../cells/h5_llama_base_gsm8k_p512_k1_e2_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 123/1319 | 9.33 | 273 | 0.61721 | 7.28 | 1725 | [0](../cells/h5_llama_base_gsm8k_p512_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Llama base | [P](../cells/h5_llama_base_gsm8k_p4096_k1_e2_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 291/1319 | 22.06 | 22 | 0.45264 | 17.42 | 374 | [0](../cells/h5_llama_base_gsm8k_p4096_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Llama base | [K8](../cells/h5_llama_base_gsm8k_p512_k8_e2_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 275/1319 | 20.85 | 15 | 0.42027 | 16.42 | 532 | [0](../cells/h5_llama_base_gsm8k_p512_k8_e2_lr1em06_s29/RETIREMENT.json) |
| Llama base | [R](../cells/h5_llama_base_gsm8k_p512_k1_e16_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 136/1319 | 10.31 | 8 | 0.02180 | 9.97 | 585 | [0](../cells/h5_llama_base_gsm8k_p512_k1_e16_lr1em06_s29/RETIREMENT.json) |
| Llama base | [L](../cells/h5_llama_base_gsm8k_p512_k1_e2_s29/VERIFIED.json) | 1e-5 | 29 | 218/1319 | 16.53 | 15 | 0.29430 | 14.07 | 406 | [0](../cells/h5_llama_base_gsm8k_p512_k1_e2_s29/RETIREMENT.json) |
| Llama base | [P](../cells/h5_llama_base_gsm8k_p4096_k1_e2_s29/VERIFIED.json) | 1e-5 | 29 | 421/1319 | 31.92 | 5 | 0.25341 | 28.51 | 16 | [0](../cells/h5_llama_base_gsm8k_p4096_k1_e2_s29/RETIREMENT.json) |
| Llama base | [K8](../cells/h5_llama_base_gsm8k_p512_k8_e2_s29/VERIFIED.json) | 1e-5 | 29 | 340/1319 | 25.78 | 3 | 0.24525 | 23.19 | 17 | [0](../cells/h5_llama_base_gsm8k_p512_k8_e2_s29/RETIREMENT.json) |
| Llama base | [R](../cells/h5_llama_base_gsm8k_p512_k1_e16_s29/VERIFIED.json) | 1e-5 | 29 | 190/1319 | 14.40 | 5 | 0.00020 | 13.85 | 56 | [0](../cells/h5_llama_base_gsm8k_p512_k1_e16_s29/RETIREMENT.json) |
| Qwen Instruct | [L](../cells/h5_qwen_instruct_gsm8k_p512_k1_e2_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 892/1319 | 67.63 | 8 | 0.26615 | 63.77 | 27 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/h5_qwen_instruct_gsm8k_p4096_k1_e2_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 960/1319 | 72.78 | 5 | 0.21957 | 70.34 | 22 | [0](../cells/h5_qwen_instruct_gsm8k_p4096_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Qwen Instruct | [K8](../cells/h5_qwen_instruct_gsm8k_p512_k8_e2_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 925/1319 | 70.13 | 9 | 0.22091 | 69.31 | 24 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k8_e2_lr3em06_s29/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/h5_qwen_instruct_gsm8k_p512_k1_e16_lr3em06_s29/VERIFIED.json) | 3e-6 | 29 | 871/1319 | 66.03 | 0 | 0.00013 | 65.53 | 13 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k1_e16_lr3em06_s29/RETIREMENT.json) |
| Qwen Instruct | [L](../cells/h5_qwen_instruct_gsm8k_p512_k1_e2_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 851/1319 | 64.52 | 21 | 0.33871 | 58.33 | 46 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/h5_qwen_instruct_gsm8k_p4096_k1_e2_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 955/1319 | 72.40 | 4 | 0.28025 | 67.56 | 8 | [0](../cells/h5_qwen_instruct_gsm8k_p4096_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Qwen Instruct | [K8](../cells/h5_qwen_instruct_gsm8k_p512_k8_e2_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 952/1319 | 72.18 | 6 | 0.27365 | 67.21 | 14 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k8_e2_lr1em06_s29/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/h5_qwen_instruct_gsm8k_p512_k1_e16_lr1em06_s29/VERIFIED.json) | 1e-6 | 29 | 797/1319 | 60.42 | 5 | 0.01806 | 59.61 | 19 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k1_e16_lr1em06_s29/RETIREMENT.json) |
| Qwen Instruct | [L](../cells/h5_qwen_instruct_gsm8k_p512_k1_e2_s29/VERIFIED.json) | 1e-5 | 29 | 902/1319 | 68.39 | 5 | 0.15669 | 65.66 | 21 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k1_e2_s29/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/h5_qwen_instruct_gsm8k_p4096_k1_e2_s29/VERIFIED.json) | 1e-5 | 29 | 953/1319 | 72.25 | 13 | 0.15483 | 67.97 | 38 | [0](../cells/h5_qwen_instruct_gsm8k_p4096_k1_e2_s29/RETIREMENT.json) |
| Qwen Instruct | [K8](../cells/h5_qwen_instruct_gsm8k_p512_k8_e2_s29/VERIFIED.json) | 1e-5 | 29 | 896/1319 | 67.93 | 12 | 0.18047 | 65.98 | 46 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k8_e2_s29/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/h5_qwen_instruct_gsm8k_p512_k1_e16_s29/VERIFIED.json) | 1e-5 | 29 | 802/1319 | 60.80 | 8 | 0.00009 | 59.59 | 39 | [0](../cells/h5_qwen_instruct_gsm8k_p512_k1_e16_s29/RETIREMENT.json) |

## First-step checks

Seed 29 has no stop rule for agreement across rates. The three measurements for each arm are shown side by side.

| Student | Arm | 3e-6 | 1e-6 | 1e-5 |
| --- | --- | --- | --- | --- |
| Llama base | L | 1.0469 | 1.0469 | 1.0469 |
| Llama base | P | 1.0386 | 1.0386 | 1.0386 |
| Llama base | K8 | 0.9817 | 0.9817 | 0.9817 |
| Llama base | R | 1.0469 | 1.0469 | 1.0469 |
| Qwen Instruct | L | 0.5310 | 0.5310 | 0.5310 |
| Qwen Instruct | P | 0.5484 | 0.5484 | 0.5484 |
| Qwen Instruct | K8 | 0.4822 | 0.4822 | 0.4822 |
| Qwen Instruct | R | 0.5310 | 0.5310 | 0.5310 |

Two decoded responses at Llama base 1e-6 contained generated directory prefixes. The public text masks these prefixes. The frozen scorer reproduced both extracted answers and labels. Each cell retains all 10,552 draws. See the record and stream hashes for [K8](../cells/h5_llama_base_gsm8k_p512_k8_e2_lr1em06_s29/VERIFIED.json) and [R](../cells/h5_llama_base_gsm8k_p512_k1_e16_lr1em06_s29/VERIFIED.json).

L uses (512, 1, 2), P uses (4096, 1, 2), and R uses (512, 1, 16). K8 uses (512, 8, 2). Coordinates give question count, solutions per question and epochs.
