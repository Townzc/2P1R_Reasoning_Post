# B4-1 · LogiQA rate selection on Qwen Instruct

This cumulative snapshot covers completed steps through B4-1. Later steps may expand the candidate sets. Pending predictions lack one or more registered endpoints.

The strict seed-17 differences on the rates available at this step were P − L of +5.47 pp (95% CI +2.74 to +8.21), P − R of +2.04 pp (95% CI -0.76 to +4.83) and R − L of +3.44 pp (95% CI +0.64 to +6.30).

Exploratory results from `ac69f89b9192043998736c4c16b0ef2594337c6e`. [Frozen analysis](ANALYSIS.json) · [Input index](../B4_1_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Met |
| --- | --- | --- |
| B4-a | The strict P maximum occurs at 3e-6 or 1e-5. | Pending |
| B4-b | P − L reaches the positive threshold. | Pending |
| B4-c | P − R reaches the positive threshold. | Pending |
| B4-d | R − L reaches the positive threshold. | Pending |
| B4-e | S4 and P fall below threshold in both directions. | Pending |
| B4-f | P at 3e-5 trails P at 1e-5 by at least 3 pp. | Pending |
| B4-g | L at 3e-6 has fewer than 132 capped outputs. | No |

## Analysis

Learning rates are selected on odd test questions and scored on even questions, then reversed. Ties select the smaller rate. Full-test maxima are descriptive. Intervals use 10,000 paired bootstrap resamples of questions. The threshold requires an absolute gap of at least 3 percentage points and a 95% interval excluding zero. A directed prediction needs a positive gap.

Two-seed results average each question across seeds before rate selection. A clear difference also requires consistent seed directions. Equivalence requires a 95% interval strictly inside ±3 points. Single-seed results report threshold attainment only.

The strict boxed-letter outcome is primary. Tolerant extraction is reported alongside it. Each evaluation uses the same ordered 1,572 test questions. Published B3 results at 1e-5 are reused. Each two-seed arm uses only rates observed for both seeds. A single shared rate leaves no room for selection.

### Strict · seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 42.94 | 1e-5 | 42.94 |
| P | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 48.41 | 1e-5 | 48.41 |
| R | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 46.37 | 1e-5 | 46.37 |
| S4 | 1e-5 | 1e-5 | 1e-5 | 48.66 | 1e-5 | 48.66 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +5.47 | [+2.74, +8.21] | 17 (+5.47) | threshold met |
| P − R | +2.04 | [-0.76, +4.83] | 17 (+2.04) | below threshold |
| R − L | +3.44 | [+0.64, +6.30] | 17 (+3.44) | threshold met |
| S4 − P | +0.25 | [-2.29, +2.80] | 17 (+0.25) | below threshold |
| S4 − L | +5.73 | [+3.12, +8.46] | 17 (+5.73) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5, R at 1e-5, S4 at 1e-5. Rates beyond the grid remain untested.

### Strict · seeds 17 and 29

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-5 | 1e-5 | 1e-5 | 42.65 | 1e-5 | 42.65 |
| P | 1e-5 | 1e-5 | 1e-5 | 49.30 | 1e-5 | 49.30 |
| R | 1e-5 | 1e-5 | 1e-5 | 44.91 | 1e-5 | 44.91 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +6.65 | [+4.61, +8.72] | 17 (+5.47), 29 (+7.82) | clear |
| P − R | +4.39 | [+2.32, +6.42] | 17 (+2.04), 29 (+6.74) | clear |
| R − L | +2.26 | [+0.22, +4.36] | 17 (+3.44), 29 (+1.08) | indeterminate |

Grid limit. The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5, R at 1e-5. Rates beyond the grid remain untested.

### Tolerant · seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 42.94 | 1e-5 | 42.94 |
| P | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 48.41 | 1e-5 | 48.41 |
| R | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 46.44 | 1e-5 | 46.44 |
| S4 | 1e-5 | 1e-5 | 1e-5 | 48.66 | 1e-5 | 48.66 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +5.47 | [+2.74, +8.21] | 17 (+5.47) | threshold met |
| P − R | +1.97 | [-0.83, +4.77] | 17 (+1.97) | below threshold |
| R − L | +3.50 | [+0.70, +6.36] | 17 (+3.50) | threshold met |
| S4 − P | +0.25 | [-2.29, +2.80] | 17 (+0.25) | below threshold |
| S4 − L | +5.73 | [+3.12, +8.46] | 17 (+5.73) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5, R at 1e-5, S4 at 1e-5. Rates beyond the grid remain untested.

### Tolerant · seeds 17 and 29

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-5 | 1e-5 | 1e-5 | 42.65 | 1e-5 | 42.65 |
| P | 1e-5 | 1e-5 | 1e-5 | 49.30 | 1e-5 | 49.30 |
| R | 1e-5 | 1e-5 | 1e-5 | 44.94 | 1e-5 | 44.94 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +6.65 | [+4.61, +8.72] | 17 (+5.47), 29 (+7.82) | clear |
| P − R | +4.36 | [+2.29, +6.39] | 17 (+1.97), 29 (+6.74) | clear |
| R − L | +2.29 | [+0.25, +4.39] | 17 (+3.50), 29 (+1.08) | indeterminate |

Grid limit. The full-test maximum lies at a tested boundary for L at 1e-5, P at 1e-5, R at 1e-5. Rates beyond the grid remain untested.

## Newly trained cells

| Student | Arm and receipt | Rate | Seed | Strict | Strict % | Tolerant % | Capped | Mean tokens | GPU and retirement |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen Instruct | [L](../cells/b4_qwen_l_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 630/1572 | 40.08 | 40.08 | 142 | 1027.0 | [1](../cells/b4_qwen_l_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/b4_qwen_p_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 730/1572 | 46.44 | 46.44 | 76 | 944.4 | [1](../cells/b4_qwen_p_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/b4_qwen_r_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 701/1572 | 44.59 | 44.59 | 87 | 1420.2 | [1](../cells/b4_qwen_r_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [L](../cells/b4_qwen_l_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 622/1572 | 39.57 | 39.89 | 66 | 864.8 | [1](../cells/b4_qwen_l_lr1em06_s17/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/b4_qwen_p_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 670/1572 | 42.62 | 42.62 | 112 | 983.3 | [1](../cells/b4_qwen_p_lr1em06_s17/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/b4_qwen_r_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 670/1572 | 42.62 | 42.62 | 115 | 1070.4 | [1](../cells/b4_qwen_r_lr1em06_s17/RETIREMENT.json) |

## First-step checks

The maximum allowed absolute difference is 0.0002 across all retained references with identical model, training file and seed. A dash indicates that the observation was recorded without a matching reference.

| Student | Arm | Rate | Seed | Updates | Loss | Reference | Runs | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen Instruct | L | 3e-6 | 17 | 128 | 1.1939 | 1.1939 | 3 | Pass |
| Qwen Instruct | P | 3e-6 | 17 | 1024 | 1.2560 | 1.2560 | 1 | Pass |
| Qwen Instruct | R | 3e-6 | 17 | 1024 | 1.1939 | 1.1939 | 4 | Pass |
| Qwen Instruct | L | 1e-6 | 17 | 128 | 1.1939 | 1.1939 | 5 | Pass |
| Qwen Instruct | P | 1e-6 | 17 | 1024 | 1.2560 | 1.2560 | 2 | Pass |
| Qwen Instruct | R | 1e-6 | 17 | 1024 | 1.1939 | 1.1939 | 6 | Pass |

Public choice records contain question IDs, the draw index, letters, recognition category and token counts. Input text, generations and token sequences remain on the host.

L uses (512, 1, 2), P uses (4096, 1, 2), and R uses (512, 1, 16). B4 S4 uses (1024, 4, 2). Coordinates give question count, solutions per question and epochs.
