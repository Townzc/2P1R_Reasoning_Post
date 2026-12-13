# L2-4 · Second-seed confirmation on LogiQA

Scientific commit `12deec33d9f83ca4728e2a2dca2770f439f60644`. [Frozen analysis](ANALYSIS.json) · [Input index](../L2_4_INDEX.json) · [Reconciliation](RECONCILIATION.json)

This cumulative snapshot includes Llama endpoints through L2-4. The execution table covers this step. The continuation decision uses only the [P gate](../l2_1/GATE.json).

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

Two-seed comparisons select on per-question averages. A clear difference also requires the same direction for both seeds. Equivalence requires the entire 95% interval to lie strictly inside ±3 points.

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
| L | 29 | 1e-5 | 36.32 | 36.32 | 39 | 1514 | 854.1 |
| P | 29 | 1e-5 | 38.74 | 38.74 | 24 | 1547 | 864.1 |
| R | 29 | 1e-5 | 34.48 | 34.54 | 21 | 1538 | 1086.2 |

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

### Strict · both seeds

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-5 | 1e-5 | 1e-5 | 36.01 | 1e-5 | 36.01 |
| P | 1e-5 | 1e-5 | 1e-5 | 38.74 | 1e-5 | 38.74 |
| R | 1e-5 | 1e-5 | 1e-5 | 34.80 | 1e-5 | 34.80 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +2.74 | [+0.54, +4.87] | 17 (+3.05), 29 (+2.42) | indeterminate | +2.74 | [+0.54, +4.87] |
| P − R | +3.94 | [+1.78, +6.08] | 17 (+3.63), 29 (+4.26) | clear | +3.94 | [+1.78, +6.08] |
| R − L | -1.21 | [-3.34, +0.95] | 17 (-0.57), 29 (-1.84) | indeterminate | -1.21 | [-3.34, +0.95] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 1e-5 | P − L | +2.74 | [+0.54, +4.87] | indeterminate |
| 1e-5 | P − R | +3.94 | [+1.78, +6.08] | clear |
| 1e-5 | R − L | -1.21 | [-3.34, +0.95] | indeterminate |

The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5, R at 1e-5. This limits conclusions about rates outside the grid.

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

### Tolerant · both seeds

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-5 | 1e-5 | 1e-5 | 36.01 | 1e-5 | 36.01 |
| P | 1e-5 | 1e-5 | 1e-5 | 38.74 | 1e-5 | 38.74 |
| R | 1e-5 | 1e-5 | 1e-5 | 34.83 | 1e-5 | 34.83 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +2.74 | [+0.54, +4.87] | 17 (+3.05), 29 (+2.42) | indeterminate | +2.74 | [+0.54, +4.87] |
| P − R | +3.91 | [+1.75, +6.04] | 17 (+3.63), 29 (+4.20) | clear | +3.91 | [+1.75, +6.04] |
| R − L | -1.18 | [-3.31, +0.99] | 17 (-0.57), 29 (-1.78) | indeterminate | -1.18 | [-3.31, +0.99] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 1e-5 | P − L | +2.74 | [+0.54, +4.87] | indeterminate |
| 1e-5 | P − R | +3.91 | [+1.75, +6.04] | clear |
| 1e-5 | R − L | -1.18 | [-3.31, +0.99] | indeterminate |

The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5, R at 1e-5. This limits conclusions about rates outside the grid.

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

## Training-seed alignment

The [pair checks](RECONCILIATION.json) align the same 1,572 test IDs and gold letters, confirm matching training data and verify distinct checkpoints and response records. Gains and losses count changes in strict correctness from seed 17 to seed 29.

| Arm | Rate | Seed 17 correct | Seed 29 correct | Gains | Losses |
| --- | --- | --- | --- | --- | --- |
| L | 1e-5 | 561 | 571 | 254 | 244 |
| P | 1e-5 | 609 | 609 | 225 | 225 |
| R | 1e-5 | 552 | 542 | 265 | 275 |

P had the same total at both seeds. The correctness label differed on 450 questions.

## Execution

Time sums recorded training and evaluation phases. Each endpoint ran on one physical GPU. The evidence index links the files used by the estimator.

| Student | Task | Arm | Rate | Seed | GPU | Minutes | Evidence | Weights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | LogiQA | L | 1e-5 | 29 | 1 | 15.43 | [Receipt](../cells/l2_llama3_logiqa_l_lr1em05_s29/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_l_lr1em05_s29/RETIREMENT.json) |
| Llama Instruct | LogiQA | P | 1e-5 | 29 | 1 | 71.92 | [Receipt](../cells/l2_llama3_logiqa_p_lr1em05_s29/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_p_lr1em05_s29/RETIREMENT.json) |
| Llama Instruct | LogiQA | R | 1e-5 | 29 | 1 | 96.39 | [Receipt](../cells/l2_llama3_logiqa_r_lr1em05_s29/VERIFIED.json) | [Retired](../cells/l2_llama3_logiqa_r_lr1em05_s29/RETIREMENT.json) |

## First-step loss

Each comparison uses all available runs with the same student, training bytes and seed. The maximum allowed difference is 0.0002. Recorded means no earlier match was available.

| Student | Task | Arm | Rate | Seed | GPU | Steps | Loss | References | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | LogiQA | L | 1e-5 | 29 | 1 | 128 | 1.6083 | 0 | Recorded |
| Llama Instruct | LogiQA | P | 1e-5 | 29 | 1 | 1024 | 1.5942 | 0 | Recorded |
| Llama Instruct | LogiQA | R | 1e-5 | 29 | 1 | 1024 | 1.6083 | 1 | Pass |
