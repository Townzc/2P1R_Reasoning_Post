# L2-1 · LogiQA continuation decision

Scientific commit `12deec33d9f83ca4728e2a2dca2770f439f60644`. [Frozen analysis](ANALYSIS.json) · [Input index](../L2_1_INDEX.json) · [Reconciliation](RECONCILIATION.json)

This cumulative snapshot includes Llama endpoints through L2-1. The execution table covers this step. The continuation decision uses only the [P gate](../l2_1/GATE.json).

## Frozen predictions

| ID | Prediction | Supported |
| --- | --- | --- |
| L2-0 | All four P checks pass | Yes |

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

### Strict · seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-5 | 1e-5 | 1e-5 | 35.69 | 1e-5 | 35.69 |
| P | 1e-5 | 1e-5 | 1e-5 | 38.74 | 1e-5 | 38.74 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +3.05 | [+0.19, +5.92] | 17 (+3.05) | threshold met | +3.05 | [+0.19, +5.92] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 1e-5 | P − L | +3.05 | [+0.19, +5.92] | threshold met |

The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5. This limits conclusions about rates outside the grid.

### Tolerant · seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-5 | 1e-5 | 1e-5 | 35.69 | 1e-5 | 35.69 |
| P | 1e-5 | 1e-5 | 1e-5 | 38.74 | 1e-5 | 38.74 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +3.05 | [+0.19, +5.92] | 17 (+3.05) | threshold met | +3.05 | [+0.19, +5.92] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 1e-5 | P − L | +3.05 | [+0.19, +5.92] | threshold met |

The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5. This limits conclusions about rates outside the grid.

The public LogiQA record includes only identifiers, draw indices, answer letters, recognition categories and token counts for each response. Private text stays on the training host.

## Execution

Time sums recorded training and evaluation phases. Each endpoint ran on one physical GPU. The evidence index links the files used by the estimator.

| Student | Task | Arm | Rate | Seed | GPU | Minutes | Evidence | Weights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | LogiQA | L | 1e-5 | 17 | 1 | 11.86 | [Receipt](../cells/l2_llama3_logiqa_l_lr1em05_s17/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_l_lr1em05_s17/RETIREMENT.json) |
| Llama Instruct | LogiQA | P | 1e-5 | 17 | 1 | 82.56 | [Receipt](../cells/l2_llama3_logiqa_p_lr1em05_s17/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_p_lr1em05_s17/RETIREMENT.json) |

## First-step loss

Each comparison uses all available runs with the same student, training bytes and seed. The maximum allowed difference is 0.0002. Recorded means no earlier match was available.

| Student | Task | Arm | Rate | Seed | GPU | Steps | Loss | References | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | LogiQA | L | 1e-5 | 17 | 1 | 128 | 1.3302 | 0 | Recorded |
| Llama Instruct | LogiQA | P | 1e-5 | 17 | 1 | 1024 | 1.4303 | 0 | Recorded |
