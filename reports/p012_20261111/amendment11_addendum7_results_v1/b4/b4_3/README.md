# B4-3 · LogiQA rate selection on Qwen Instruct

This cumulative snapshot covers completed steps through B4-3. Later steps may expand the candidate sets. Pending predictions lack one or more registered endpoints.

The strict seed-17 differences on the rates available at this step were P − L of +8.52 pp (95% CI +5.73 to +11.39), P − R of +3.88 pp (95% CI +1.02 to +6.68) and R − L of +4.64 pp (95% CI +1.91 to +7.38).

More questions still improved LogiQA accuracy after learning-rate selection in seed 17.

Exploratory results from `ac69f89b9192043998736c4c16b0ef2594337c6e`. [Frozen analysis](ANALYSIS.json) · [Input index](../B4_3_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Met |
| --- | --- | --- |
| B4-a | The strict P maximum occurs at 3e-6 or 1e-5. | No |
| B4-b | P − L reaches the positive threshold. | Yes |
| B4-c | P − R reaches the positive threshold. | Yes |
| B4-d | R − L reaches the positive threshold. | Yes |
| B4-e | S4 and P fall below threshold in both directions. | Yes |
| B4-f | P at 3e-5 trails P at 1e-5 by at least 3 pp. | No |
| B4-g | L at 3e-6 has fewer than 132 capped outputs. | No |

## Analysis

Learning rates are selected on odd test questions and scored on even questions, then reversed. Ties select the smaller rate. Full-test maxima are descriptive. Intervals use 10,000 paired bootstrap resamples of questions. The threshold requires an absolute gap of at least 3 percentage points and a 95% interval excluding zero. A directed prediction needs a positive gap.

Two-seed results average each question across seeds before rate selection. A clear difference also requires consistent seed directions. Equivalence requires a 95% interval strictly inside ±3 points. Single-seed results report threshold attainment only.

The strict boxed-letter outcome is primary. Tolerant extraction is reported alongside it. Each evaluation uses the same ordered 1,572 test questions. Published B3 results at 1e-5 are reused. Each two-seed arm uses only rates observed for both seeds. A single shared rate leaves no room for selection.

### Seed-29 selection by strict correct count

| Arm | 1e-6 | 3e-6 | 1e-5 | 3e-5 | Additional rate |
| --- | --- | --- | --- | --- | --- |
| L | 622 | 630 | 675 | 677 | 3e-5 |
| P | 670 | 730 | 761 | 790 | 3e-5 |
| R | 670 | 701 | 729 | 637 | Reuse B3 only |

### Strict · seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 41.73 | 3e-5 | 43.07 |
| P | 1e-6, 3e-6, 1e-5, 3e-5 | 3e-5 | 3e-5 | 50.25 | 3e-5 | 50.25 |
| R | 1e-6, 3e-6, 1e-5, 3e-5 | 1e-5 | 1e-5 | 46.37 | 1e-5 | 46.37 |
| S4 | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 48.66 | 1e-5 | 48.66 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +8.52 | [+5.73, +11.39] | 17 (+8.52) | threshold met |
| P − R | +3.88 | [+1.02, +6.68] | 17 (+3.88) | threshold met |
| R − L | +4.64 | [+1.91, +7.38] | 17 (+4.64) | threshold met |
| S4 − P | -1.59 | [-4.20, +1.08] | 17 (-1.59) | below threshold |
| S4 − L | +6.93 | [+4.20, +9.61] | 17 (+6.93) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for L at 3e-5, P at 3e-5, S4 at 1e-5. Rates beyond the grid remain untested.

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
| L | 1e-6, 3e-6, 1e-5, 3e-5 | 1e-5 | 3e-5 | 41.73 | 3e-5 | 43.07 |
| P | 1e-6, 3e-6, 1e-5, 3e-5 | 3e-5 | 3e-5 | 50.25 | 3e-5 | 50.25 |
| R | 1e-6, 3e-6, 1e-5, 3e-5 | 1e-5 | 1e-5 | 46.44 | 1e-5 | 46.44 |
| S4 | 1e-6, 3e-6, 1e-5 | 1e-5 | 1e-5 | 48.66 | 1e-5 | 48.66 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +8.52 | [+5.73, +11.39] | 17 (+8.52) | threshold met |
| P − R | +3.82 | [+0.95, +6.62] | 17 (+3.82) | threshold met |
| R − L | +4.71 | [+1.97, +7.44] | 17 (+4.71) | threshold met |
| S4 − P | -1.59 | [-4.20, +1.08] | 17 (-1.59) | below threshold |
| S4 − L | +6.93 | [+4.20, +9.61] | 17 (+6.93) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for L at 3e-5, P at 3e-5, S4 at 1e-5. Rates beyond the grid remain untested.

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
| Qwen Instruct | [L](../cells/b4_qwen_l_lr3em05_s17/VERIFIED.json) | 3e-5 | 17 | 677/1572 | 43.07 | 43.07 | 100 | 1040.4 | [1](../cells/b4_qwen_l_lr3em05_s17/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/b4_qwen_p_lr3em05_s17/VERIFIED.json) | 3e-5 | 17 | 790/1572 | 50.25 | 50.25 | 49 | 1021.6 | [1](../cells/b4_qwen_p_lr3em05_s17/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/b4_qwen_r_lr3em05_s17/VERIFIED.json) | 3e-5 | 17 | 637/1572 | 40.52 | 40.52 | 29 | 1061.7 | [1](../cells/b4_qwen_r_lr3em05_s17/RETIREMENT.json) |

## First-step checks

The maximum allowed absolute difference is 0.0002 across all retained references with identical model, training file and seed. A dash indicates that the observation was recorded without a matching reference.

| Student | Arm | Rate | Seed | Updates | Loss | Reference | Runs | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen Instruct | L | 3e-5 | 17 | 128 | 1.1939 | 1.1939 | 7 | Pass |
| Qwen Instruct | P | 3e-5 | 17 | 1024 | 1.2560 | 1.2560 | 3 | Pass |
| Qwen Instruct | R | 3e-5 | 17 | 1024 | 1.1939 | 1.1939 | 8 | Pass |

Public choice records contain question IDs, the draw index, letters, recognition category and token counts. Input text, generations and token sequences remain on the host.

L uses (512, 1, 2), P uses (4096, 1, 2), and R uses (512, 1, 16). B4 S4 uses (1024, 4, 2). Coordinates give question count, solutions per question and epochs.
