# L2-3 · Llama on LogiQA at three rates

Scientific commit `12deec33d9f83ca4728e2a2dca2770f439f60644`. [Frozen analysis](ANALYSIS.json) · [Input index](../L2_3_INDEX.json) · [Reconciliation](RECONCILIATION.json)

This cumulative snapshot includes Llama endpoints through L2-3. The execution table covers this step. The continuation decision uses only the [P gate](../l2_1/GATE.json).

## Frozen predictions

| ID | Prediction | Supported |
| --- | --- | --- |
| L2-0 | All four P checks pass | Yes |
| L2-a | P − L meets the positive threshold | Yes |
| L2-b | P − R meets the positive threshold | Yes |
| L2-c | R − L has a positive estimate | No |
| L2-d | P selects 1e-5 or 3e-5 | Yes |
| L2-e | Llama trails Qwen at every shared setting | Yes |
| L2-f | L reaches the length cap at least as often as P at 1e-5 | Yes |

## Analysis

Intervals use 10,000 paired bootstrap resamples of test questions. The threshold requires an absolute gap of at least three percentage points and a 95% interval excluding zero. A directed prediction requires a positive difference.

Rates are selected on odd questions and applied to even questions, then reversed. Ties favor the smaller rate. Full-test maxima are descriptive. L uses 512 questions for two epochs, P uses 4,096 for two epochs and R uses the L file for sixteen epochs.

## P-only continuation rule

All four checks passed. L2 continues.

| Measure | Count | Percent | Criterion | Pass |
| --- | --- | --- | --- | --- |
| Finished | 1554/1572 | 98.85 | ≥80% | Yes |
| Valid box among finished | 1554/1554 | 100.00 | ≥95% | Yes |
| Strict accuracy | 609/1572 | 38.74 | ≥30% | Yes |
| Most frequent valid letter | 551/1554 | 35.46 | ≤45% | Yes |

Valid boxed letters by count are A 331, B 310, C 362, D 551. The gate does not use the P versus L difference.

## LogiQA scores

The strict column requires a valid boxed letter. The tolerant column also credits the frozen recognition rules. Both mark length-capped responses wrong. The input text, generated text and raw token sequences stay on the host.

| Arm | Seed | Rate | Strict % | Tolerant % | Capped | Valid finished | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L | 17 | 1e-5 | 35.69 | 35.69 | 38 | 1515 | 866.6 |
| P | 17 | 1e-5 | 38.74 | 38.74 | 18 | 1554 | 849.9 |
| R | 17 | 1e-5 | 35.11 | 35.11 | 21 | 1545 | 1107.7 |
| L | 17 | 3e-6 | 34.67 | 34.67 | 74 | 1490 | 867.3 |
| P | 17 | 3e-6 | 34.99 | 34.99 | 41 | 1527 | 846.3 |
| R | 17 | 3e-6 | 34.92 | 34.99 | 106 | 1449 | 1438.5 |
| L | 17 | 3e-5 | 34.67 | 34.67 | 30 | 1535 | 886.2 |
| P | 17 | 3e-5 | 38.23 | 38.23 | 16 | 1556 | 876.1 |
| R | 17 | 3e-5 | 34.48 | 34.48 | 4 | 1559 | 898.3 |

### Strict · seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 34.41 | 1e-5 | 35.69 |
| P | 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 37.79 | 1e-5 | 38.74 |
| R | 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 33.52 | 1e-5 | 35.11 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +3.37 | [+0.51, +6.23] | 17 (+3.37) | threshold met | +3.05 | [+0.19, +5.92] |
| P − R | +4.26 | [+1.21, +7.25] | 17 (+4.26) | threshold met | +3.63 | [+0.64, +6.55] |
| R − L | -0.89 | [-3.82, +2.04] | 17 (-0.89) | below threshold | -0.57 | [-3.56, +2.48] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 3e-6 | P − L | +0.32 | [-2.54, +3.12] | below threshold |
| 3e-6 | P − R | +0.06 | [-2.80, +2.86] | below threshold |
| 3e-6 | R − L | +0.25 | [-2.74, +3.18] | below threshold |
| 1e-5 | P − L | +3.05 | [+0.19, +5.92] | threshold met |
| 1e-5 | P − R | +3.63 | [+0.64, +6.55] | threshold met |
| 1e-5 | R − L | -0.57 | [-3.56, +2.48] | below threshold |
| 3e-5 | P − L | +3.56 | [+0.64, +6.55] | threshold met |
| 3e-5 | P − R | +3.75 | [+0.64, +6.87] | threshold met |
| 3e-5 | R − L | -0.19 | [-2.99, +2.74] | below threshold |

### Tolerant · seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 34.41 | 1e-5 | 35.69 |
| P | 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 37.79 | 1e-5 | 38.74 |
| R | 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 33.52 | 1e-5 | 35.11 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +3.37 | [+0.51, +6.23] | 17 (+3.37) | threshold met | +3.05 | [+0.19, +5.92] |
| P − R | +4.26 | [+1.21, +7.25] | 17 (+4.26) | threshold met | +3.63 | [+0.64, +6.55] |
| R − L | -0.89 | [-3.82, +2.04] | 17 (-0.89) | below threshold | -0.57 | [-3.56, +2.48] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 3e-6 | P − L | +0.32 | [-2.54, +3.12] | below threshold |
| 3e-6 | P − R | +0.00 | [-2.86, +2.86] | below threshold |
| 3e-6 | R − L | +0.32 | [-2.67, +3.24] | below threshold |
| 1e-5 | P − L | +3.05 | [+0.19, +5.92] | threshold met |
| 1e-5 | P − R | +3.63 | [+0.64, +6.55] | threshold met |
| 1e-5 | R − L | -0.57 | [-3.56, +2.48] | below threshold |
| 3e-5 | P − L | +3.56 | [+0.64, +6.55] | threshold met |
| 3e-5 | P − R | +3.75 | [+0.64, +6.87] | threshold met |
| 3e-5 | R − L | -0.19 | [-2.99, +2.74] | below threshold |

Seed 29 uses the full-test strict seed-17 winner for each arm. Ties take the smaller learning rate.

| Arm | Selected rate | Strict correct at selection |
| --- | --- | --- |
| L | 1e-5 | 561 |
| P | 1e-5 | 609 |
| R | 1e-5 | 552 |

### Shared seed-17 settings

| Arm | Rate | Llama % | Qwen % | Llama − Qwen pp |
| --- | --- | --- | --- | --- |
| L | 1e-5 | 35.69 | 42.94 | -7.25 |
| L | 3e-6 | 34.67 | 40.08 | -5.41 |
| L | 3e-5 | 34.67 | 43.07 | -8.40 |
| P | 1e-5 | 38.74 | 48.41 | -9.67 |
| P | 3e-6 | 34.99 | 46.44 | -11.45 |
| P | 3e-5 | 38.23 | 50.25 | -12.02 |
| R | 1e-5 | 35.11 | 46.37 | -11.26 |
| R | 3e-6 | 34.92 | 44.59 | -9.67 |
| R | 3e-5 | 34.48 | 40.52 | -6.04 |

The public LogiQA record includes only identifiers, draw indices, answer letters, recognition categories and token counts for each response. Private text stays on the training host.

## Execution

Time sums recorded training and evaluation phases. Each endpoint ran on one physical GPU. The evidence index links the files used by the estimator.

| Student | Task | Arm | Rate | Seed | GPU | Minutes | Evidence | Weights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | LogiQA | L | 3e-5 | 17 | 1 | 12.64 | [Receipt](../cells/l2_llama3_logiqa_l_lr3em05_s17/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_l_lr3em05_s17/RETIREMENT.json) |
| Llama Instruct | LogiQA | P | 3e-5 | 17 | 1 | 89.79 | [Receipt](../cells/l2_llama3_logiqa_p_lr3em05_s17/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_p_lr3em05_s17/RETIREMENT.json) |
| Llama Instruct | LogiQA | R | 3e-5 | 17 | 1 | 63.41 | [Receipt](../cells/l2_llama3_logiqa_r_lr3em05_s17/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_r_lr3em05_s17/RETIREMENT.json) |

## First-step loss

Each comparison uses all available runs with the same student, training bytes and seed. The maximum allowed difference is 0.0002. Recorded means no earlier match was available.

| Student | Task | Arm | Rate | Seed | GPU | Steps | Loss | References | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | LogiQA | L | 3e-5 | 17 | 1 | 128 | 1.3302 | 4 | Pass |
| Llama Instruct | LogiQA | P | 3e-5 | 17 | 1 | 1024 | 1.4303 | 2 | Pass |
| Llama Instruct | LogiQA | R | 3e-5 | 17 | 1 | 1024 | 1.3302 | 5 | Pass |
