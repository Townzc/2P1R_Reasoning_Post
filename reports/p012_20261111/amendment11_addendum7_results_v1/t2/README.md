# T2 · GSM8K questions and solutions at fixed exposure

Llama base had P − S2 of +2.43 pp (95% CI -0.23 to +5.08), P − S4 of +1.59 pp (95% CI -0.99 to +4.09) and S4 − K8 of +4.55 pp (95% CI +2.12 to +6.98).

Qwen Instruct had P − S2 of +1.82 pp (95% CI -0.23 to +3.94), P − S4 of +1.82 pp (95% CI -0.30 to +3.94) and S4 − K8 of +0.76 pp (95% CI -1.29 to +2.81).

Exploratory results from `ffc0c32fc8fbe6e51270bd3164952d3b7ff54567`. [Frozen analysis](ANALYSIS.json) · [Input index](../T2_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Met |
| --- | --- | --- |
| T2-a | Llama base S2 and P fall below threshold in both directions. | Yes |
| T2-b | The Llama base S4 point estimate is at least K8. | Yes |
| T2-c | Qwen Instruct S2 and P fall below threshold in both directions. | Yes |
| T2-d | Qwen Instruct P − S4 reaches the positive threshold. | No |

## Analysis

Learning rates are selected on odd test questions and scored on even questions, then reversed. Ties select the smaller rate. Full-test maxima are descriptive. Intervals use 10,000 paired bootstrap resamples of questions. The threshold requires an absolute gap of at least 3 percentage points and a 95% interval excluding zero. A directed prediction needs a positive gap.

Two-seed results average each question across seeds before rate selection. A clear difference also requires consistent seed directions. Equivalence requires a 95% interval strictly inside ±3 points. Single-seed results report threshold attainment only.

S2 uses (2048, 2, 2) and S4 uses (1024, 4, 2). The H4 P and K8 anchors are restricted to the same two rates, 3e-6 and 1e-5. Every full-test choice is necessarily at a grid edge.

### Llama base · greedy, seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| P | 3e-6, 1e-5 | 1e-5 | 1e-5 | 30.63 | 1e-5 | 30.63 |
| S2 | 3e-6, 1e-5 | 3e-6 | 1e-5 | 28.20 | 1e-5 | 28.81 |
| S4 | 3e-6, 1e-5 | 1e-5 | 1e-5 | 29.04 | 1e-5 | 29.04 |
| K8 | 3e-6, 1e-5 | 1e-5 | 3e-6 | 24.49 | 3e-6 | 25.85 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − S2 | +2.43 | [-0.23, +5.08] | 17 (+2.43) | below threshold |
| P − S4 | +1.59 | [-0.99, +4.09] | 17 (+1.59) | below threshold |
| P − K8 | +6.14 | [+3.49, +8.79] | 17 (+6.14) | threshold met |
| S2 − S4 | -0.83 | [-3.41, +1.67] | 17 (-0.83) | below threshold |
| S2 − K8 | +3.71 | [+1.29, +6.22] | 17 (+3.71) | threshold met |
| S4 − K8 | +4.55 | [+2.12, +6.98] | 17 (+4.55) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for P at 1e-5, S2 at 1e-5, S4 at 1e-5, K8 at 3e-6. Rates beyond the grid remain untested.

### Qwen Instruct · greedy, seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| P | 3e-6, 1e-5 | 3e-6 | 3e-6 | 73.46 | 3e-6 | 73.46 |
| S2 | 3e-6, 1e-5 | 3e-6 | 3e-6 | 71.65 | 3e-6 | 71.65 |
| S4 | 3e-6, 1e-5 | 3e-6 | 3e-6 | 71.65 | 3e-6 | 71.65 |
| K8 | 3e-6, 1e-5 | 3e-6 | 3e-6 | 70.89 | 3e-6 | 70.89 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − S2 | +1.82 | [-0.23, +3.94] | 17 (+1.82) | below threshold |
| P − S4 | +1.82 | [-0.30, +3.94] | 17 (+1.82) | below threshold |
| P − K8 | +2.58 | [+0.38, +4.78] | 17 (+2.58) | below threshold |
| S2 − S4 | +0.00 | [-2.05, +1.97] | 17 (+0.00) | below threshold |
| S2 − K8 | +0.76 | [-1.44, +2.88] | 17 (+0.76) | below threshold |
| S4 − K8 | +0.76 | [-1.29, +2.81] | 17 (+0.76) | below threshold |

Grid limit. The full-test maximum lies at a tested boundary for P at 3e-6, S2 at 3e-6, S4 at 3e-6, K8 at 3e-6. Rates beyond the grid remain untested.

## Newly trained cells

| Student | Arm and receipt | Rate | Seed | Greedy | Greedy % | Capped | Final 64 loss | GPU and retirement |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama base | [S2](../cells/t2_llama_base_gsm8k_p2048_k2_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 375/1319 | 28.43 | 5 | 0.30804 | [0](../cells/t2_llama_base_gsm8k_p2048_k2_e2_lr3em06_s17/RETIREMENT.json) |
| Llama base | [S4](../cells/t2_llama_base_gsm8k_p1024_k4_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 360/1319 | 27.29 | 9 | 0.29983 | [0](../cells/t2_llama_base_gsm8k_p1024_k4_e2_lr3em06_s17/RETIREMENT.json) |
| Llama base | [S2](../cells/t2_llama_base_gsm8k_p2048_k2_e2_s17/VERIFIED.json) | 1e-5 | 17 | 380/1319 | 28.81 | 8 | 0.23646 | [0](../cells/t2_llama_base_gsm8k_p2048_k2_e2_s17/RETIREMENT.json) |
| Llama base | [S4](../cells/t2_llama_base_gsm8k_p1024_k4_e2_s17/VERIFIED.json) | 1e-5 | 17 | 383/1319 | 29.04 | 8 | 0.23966 | [0](../cells/t2_llama_base_gsm8k_p1024_k4_e2_s17/RETIREMENT.json) |
| Qwen Instruct | [S2](../cells/t2_qwen_instruct_gsm8k_p2048_k2_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 945/1319 | 71.65 | 8 | 0.21284 | [0](../cells/t2_qwen_instruct_gsm8k_p2048_k2_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [S4](../cells/t2_qwen_instruct_gsm8k_p1024_k4_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 945/1319 | 71.65 | 9 | 0.21470 | [0](../cells/t2_qwen_instruct_gsm8k_p1024_k4_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [S2](../cells/t2_qwen_instruct_gsm8k_p2048_k2_e2_s17/VERIFIED.json) | 1e-5 | 17 | 933/1319 | 70.74 | 5 | 0.16342 | [0](../cells/t2_qwen_instruct_gsm8k_p2048_k2_e2_s17/RETIREMENT.json) |
| Qwen Instruct | [S4](../cells/t2_qwen_instruct_gsm8k_p1024_k4_e2_s17/VERIFIED.json) | 1e-5 | 17 | 911/1319 | 69.07 | 19 | 0.17271 | [0](../cells/t2_qwen_instruct_gsm8k_p1024_k4_e2_s17/RETIREMENT.json) |

## First-step checks

The maximum allowed absolute difference is 0.0002 across all retained references with identical model, training file and seed. A dash indicates that the observation was recorded without a matching reference.

| Student | Arm | Rate | Seed | Updates | Loss | Reference | Runs | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama base | S2 | 3e-6 | 17 | 1024 | 1.1247 | — | 0 | Recorded |
| Llama base | S4 | 3e-6 | 17 | 1024 | 1.0247 | — | 0 | Recorded |
| Llama base | S2 | 1e-5 | 17 | 1024 | 1.1247 | 1.1247 | 1 | Pass |
| Llama base | S4 | 1e-5 | 17 | 1024 | 1.0247 | 1.0247 | 1 | Pass |
| Qwen Instruct | S2 | 3e-6 | 17 | 1024 | 0.6117 | — | 0 | Recorded |
| Qwen Instruct | S4 | 3e-6 | 17 | 1024 | 0.5589 | — | 0 | Recorded |
| Qwen Instruct | S2 | 1e-5 | 17 | 1024 | 0.6117 | 0.6117 | 1 | Pass |
| Qwen Instruct | S4 | 1e-5 | 17 | 1024 | 0.5589 | 0.5589 | 1 | Pass |

P uses (4096, 1, 2) and K8 uses (512, 8, 2). Coordinates give question count, solutions per question and epochs.
