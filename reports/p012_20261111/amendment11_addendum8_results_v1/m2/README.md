# M2 · MATH at two training seeds

Scientific commit `39337ea243bcc2fdee166da827f05172081c2d49`. [Frozen analysis](ANALYSIS.json) · [Input index](../M2_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Supported |
| --- | --- | --- |
| M2-a | Llama L − R is clearly positive | Yes |
| M2-b | Llama P and L are equivalent | Yes |
| M2-c | Llama P and K8 are equivalent | Yes |
| M2-d | Qwen L − R is clearly positive | Yes |
| M2-e | Qwen P and L are equivalent | Yes |
| M2-f | P − R and K8 − R are clearly positive for both students | Yes |
| M2-g | At least 13 of 16 seed pairs are within 2 pp | Yes |
| M2-h | All Qwen seed-29 scores are at least 3 pp below untuned | Yes |

## Analysis

Intervals use 10,000 paired bootstrap resamples of test questions. The threshold requires an absolute gap of at least three percentage points and a 95% interval excluding zero. A directed prediction requires a positive difference.

Rates are selected on odd questions and applied to even questions, then reversed. Ties favor the smaller rate. Full-test maxima are descriptive. L uses 512 questions for two epochs, P uses 4,096 for two epochs and R uses the L file for sixteen epochs. K8 uses 512 questions with eight solutions each for two epochs.

Two-seed comparisons select on per-question averages. A clear difference also requires the same direction for both seeds. Equivalence requires the entire 95% interval to lie strictly inside ±3 points.

The primary comparison averages the two training seeds per question before selecting rates on the opposite fold. Each arm uses 1e-6 and 3e-6 only. Seed 17 at 1e-5 is descriptive.

16/16 seed pairs are within two points. Qwen's best seed-29 score is 45.80% against 51.92% untuned.

## Llama Instruct

| Arm | Rate | Seed 17 % | Seed 29 % | Δ pp |
| --- | --- | --- | --- | --- |
| L | 1e-6 | 27.94 | 27.54 | -0.40 |
| L | 3e-6 | 31.18 | 31.16 | -0.02 |
| L | 1e-5 | 26.00 | — | — |
| P | 1e-6 | 32.02 | 31.90 | -0.12 |
| P | 3e-6 | 31.98 | 31.98 | +0.00 |
| P | 1e-5 | 27.96 | — | — |
| K8 | 1e-6 | 32.08 | 31.96 | -0.12 |
| K8 | 3e-6 | 31.62 | 31.50 | -0.12 |
| K8 | 1e-5 | 25.32 | — | — |
| R | 1e-6 | 22.70 | 21.82 | -0.88 |
| R | 3e-6 | 24.88 | 24.18 | -0.70 |
| R | 1e-5 | 18.96 | — | — |

### Paired greedy comparisons

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6 | 3e-6 | 3e-6 | 31.17 | 3e-6 | 31.17 |
| P | 1e-6, 3e-6 | 3e-6 | 1e-6 | 31.43 | 3e-6 | 31.98 |
| K8 | 1e-6, 3e-6 | 1e-6 | 1e-6 | 32.02 | 1e-6 | 32.02 |
| R | 1e-6, 3e-6 | 3e-6 | 3e-6 | 24.53 | 3e-6 | 24.53 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +0.26 | [-0.68, +1.20] | 17 (+0.38), 29 (+0.14) | equivalent | +0.81 | [-0.13, +1.76] |
| P − K8 | -0.59 | [-1.50, +0.33] | 17 (-0.52), 29 (-0.66) | equivalent | -0.04 | [-0.97, +0.91] |
| P − R | +6.90 | [+5.90, +7.91] | 17 (+6.68), 29 (+7.12) | clear | +7.45 | [+6.47, +8.46] |
| L − R | +6.64 | [+5.64, +7.64] | 17 (+6.30), 29 (+6.98) | clear | +6.64 | [+5.64, +7.64] |
| K8 − R | +7.49 | [+6.47, +8.50] | 17 (+7.20), 29 (+7.78) | clear | +7.49 | [+6.47, +8.50] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 1e-6 | P − L | +4.22 | [+3.18, +5.31] | clear |
| 1e-6 | P − K8 | -0.06 | [-0.95, +0.81] | equivalent |
| 1e-6 | P − R | +9.70 | [+8.64, +10.79] | clear |
| 1e-6 | L − R | +5.48 | [+4.38, +6.59] | clear |
| 1e-6 | K8 − R | +9.76 | [+8.73, +10.84] | clear |
| 3e-6 | P − L | +0.81 | [-0.13, +1.76] | equivalent |
| 3e-6 | P − K8 | +0.42 | [-0.52, +1.36] | equivalent |
| 3e-6 | P − R | +7.45 | [+6.47, +8.46] | clear |
| 3e-6 | L − R | +6.64 | [+5.64, +7.64] | clear |
| 3e-6 | K8 − R | +7.03 | [+6.06, +8.02] | clear |

The full-test maximum lies at a tested boundary for L at 3e-6, P at 3e-6, K8 at 1e-6, R at 3e-6. This limits conclusions about rates outside the grid.

## Qwen 1.5B Instruct

| Arm | Rate | Seed 17 % | Seed 29 % | Δ pp |
| --- | --- | --- | --- | --- |
| L | 1e-6 | 44.36 | 44.76 | +0.40 |
| L | 3e-6 | 45.80 | 44.90 | -0.90 |
| L | 1e-5 | 43.16 | — | — |
| P | 1e-6 | 45.72 | 45.18 | -0.54 |
| P | 3e-6 | 45.54 | 45.52 | -0.02 |
| P | 1e-5 | 43.48 | — | — |
| K8 | 1e-6 | 45.14 | 45.70 | +0.56 |
| K8 | 3e-6 | 46.04 | 45.80 | -0.24 |
| K8 | 1e-5 | 40.46 | — | — |
| R | 1e-6 | 38.74 | 39.62 | +0.88 |
| R | 3e-6 | 35.28 | 35.96 | +0.68 |
| R | 1e-5 | 32.70 | — | — |

### Paired greedy comparisons

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6 | 3e-6 | 3e-6 | 45.35 | 3e-6 | 45.35 |
| P | 1e-6, 3e-6 | 1e-6 | 3e-6 | 45.42 | 3e-6 | 45.53 |
| K8 | 1e-6, 3e-6 | 3e-6 | 3e-6 | 45.92 | 3e-6 | 45.92 |
| R | 1e-6, 3e-6 | 1e-6 | 1e-6 | 39.18 | 1e-6 | 39.18 |

| Contrast | Cross-fit pp | 95% CI | Seed (pp) | Decision | Full-test pp | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| P − L | +0.07 | [-0.88, +1.03] | 17 (-0.28), 29 (+0.42) | equivalent | +0.18 | [-0.78, +1.16] |
| P − K8 | -0.50 | [-1.48, +0.47] | 17 (-0.52), 29 (-0.48) | equivalent | -0.39 | [-1.35, +0.56] |
| P − R | +6.24 | [+5.14, +7.35] | 17 (+6.78), 29 (+5.70) | clear | +6.35 | [+5.28, +7.45] |
| L − R | +6.17 | [+5.07, +7.30] | 17 (+7.06), 29 (+5.28) | clear | +6.17 | [+5.07, +7.30] |
| K8 − R | +6.74 | [+5.66, +7.86] | 17 (+7.30), 29 (+6.18) | clear | +6.74 | [+5.66, +7.86] |

| Fixed rate | Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- | --- |
| 1e-6 | P − L | +0.89 | [-0.17, +1.95] | equivalent |
| 1e-6 | P − K8 | +0.03 | [-0.81, +0.90] | equivalent |
| 1e-6 | P − R | +6.27 | [+5.17, +7.40] | clear |
| 1e-6 | L − R | +5.38 | [+4.27, +6.53] | clear |
| 1e-6 | K8 − R | +6.24 | [+5.15, +7.36] | clear |
| 3e-6 | P − L | +0.18 | [-0.78, +1.16] | equivalent |
| 3e-6 | P − K8 | -0.39 | [-1.35, +0.56] | equivalent |
| 3e-6 | P − R | +9.91 | [+8.85, +10.99] | clear |
| 3e-6 | L − R | +9.73 | [+8.64, +10.83] | clear |
| 3e-6 | K8 − R | +10.30 | [+9.22, +11.40] | clear |

The full-test maximum lies at a tested boundary for L at 3e-6, P at 3e-6, K8 at 3e-6, R at 1e-6. This limits conclusions about rates outside the grid.

## MATH scoring note

The [Qwen R endpoint at 3e-6, seed 29](../cells/m2_qwen_instruct_math_p512_k1_e16_lr3em06_s29/VERIFIED.json) received 1,798/5,000 (35.96%) under the registered scorer. A comparison timeout left one equivalent expression without credit (math/test/4868, 0.02 pp). The predicted numerator simplifies to 2 sin(160°) − sin(80°) = −√3 cos(80°). Dividing by cos(80°) gives the reference −√3. The score remains as recorded.

Both selection folds chose 1e-6 for Qwen R. Pooling the two seeds, 1e-6 led 3e-6 by 101 and 255 correct responses on the respective folds. The affected response therefore has no effect on the primary cross-fitted comparisons.

## Training-seed alignment

The [question-pair checks](RECONCILIATION.json) compare the same 5,000 question IDs at each rate and verify the training-file digest, the two run identities and the response-stream hashes.

Llama Instruct P at 3e-6 had equal total accuracy across the two seeds. On 706 questions the correctness label changed, with 353 gains and 353 losses.

## Execution

Time sums recorded training and evaluation phases. Each endpoint ran on one physical GPU. The evidence index links the files used by the estimator.

| Student | Task | Arm | Rate | Seed | GPU | Minutes | Evidence | Weights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | math | L | 3e-6 | 29 | 0 | 8.24 | [Receipt](../cells/m2_llama_instruct_math_p512_k1_e2_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p512_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Llama Instruct | math | P | 3e-6 | 29 | 0 | 15.81 | [Receipt](../cells/m2_llama_instruct_math_p4096_k1_e2_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p4096_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Llama Instruct | math | K8 | 3e-6 | 29 | 0 | 15.35 | [Receipt](../cells/m2_llama_instruct_math_p512_k8_e2_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p512_k8_e2_lr3em06_s29/RETIREMENT.json) |
| Llama Instruct | math | R | 3e-6 | 29 | 0 | 13.30 | [Receipt](../cells/m2_llama_instruct_math_p512_k1_e16_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p512_k1_e16_lr3em06_s29/RETIREMENT.json) |
| Llama Instruct | math | L | 1e-6 | 29 | 0 | 11.16 | [Receipt](../cells/m2_llama_instruct_math_p512_k1_e2_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p512_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Llama Instruct | math | P | 1e-6 | 29 | 0 | 16.68 | [Receipt](../cells/m2_llama_instruct_math_p4096_k1_e2_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p4096_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Llama Instruct | math | K8 | 1e-6 | 29 | 0 | 16.35 | [Receipt](../cells/m2_llama_instruct_math_p512_k8_e2_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p512_k8_e2_lr1em06_s29/RETIREMENT.json) |
| Llama Instruct | math | R | 1e-6 | 29 | 0 | 13.89 | [Receipt](../cells/m2_llama_instruct_math_p512_k1_e16_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_llama_instruct_math_p512_k1_e16_lr1em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | L | 3e-6 | 29 | 0 | 11.47 | [Receipt](../cells/m2_qwen_instruct_math_p512_k1_e2_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p512_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | P | 3e-6 | 29 | 0 | 20.61 | [Receipt](../cells/m2_qwen_instruct_math_p4096_k1_e2_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p4096_k1_e2_lr3em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | K8 | 3e-6 | 29 | 0 | 18.83 | [Receipt](../cells/m2_qwen_instruct_math_p512_k8_e2_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p512_k8_e2_lr3em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | R | 3e-6 | 29 | 0 | 16.12 | [Receipt](../cells/m2_qwen_instruct_math_p512_k1_e16_lr3em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p512_k1_e16_lr3em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | L | 1e-6 | 29 | 0 | 9.05 | [Receipt](../cells/m2_qwen_instruct_math_p512_k1_e2_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p512_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | P | 1e-6 | 29 | 0 | 19.14 | [Receipt](../cells/m2_qwen_instruct_math_p4096_k1_e2_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p4096_k1_e2_lr1em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | K8 | 1e-6 | 29 | 0 | 18.94 | [Receipt](../cells/m2_qwen_instruct_math_p512_k8_e2_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p512_k8_e2_lr1em06_s29/RETIREMENT.json) |
| Qwen 1.5B Instruct | math | R | 1e-6 | 29 | 1 | 16.99 | [Receipt](../cells/m2_qwen_instruct_math_p512_k1_e16_lr1em06_s29/VERIFIED.json) | [Retired](../cells/m2_qwen_instruct_math_p512_k1_e16_lr1em06_s29/RETIREMENT.json) |

## First-step loss

Each comparison uses all available runs with the same student, training bytes and seed. The maximum allowed difference is 0.0002. Recorded means no earlier match was available.

| Student | Task | Arm | Rate | Seed | GPU | Steps | Loss | References | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | math | L | 3e-6 | 29 | 0 | 128 | 0.7145 | 0 | Recorded |
| Llama Instruct | math | P | 3e-6 | 29 | 0 | 1024 | 0.5373 | 0 | Recorded |
| Llama Instruct | math | K8 | 3e-6 | 29 | 0 | 1024 | 0.6092 | 0 | Recorded |
| Llama Instruct | math | R | 3e-6 | 29 | 0 | 1024 | 0.7145 | 1 | Pass |
| Llama Instruct | math | L | 1e-6 | 29 | 0 | 128 | 0.7145 | 2 | Pass |
| Llama Instruct | math | P | 1e-6 | 29 | 0 | 1024 | 0.5373 | 1 | Pass |
| Llama Instruct | math | K8 | 1e-6 | 29 | 0 | 1024 | 0.6092 | 1 | Pass |
| Llama Instruct | math | R | 1e-6 | 29 | 0 | 1024 | 0.7145 | 3 | Pass |
| Qwen 1.5B Instruct | math | L | 3e-6 | 29 | 0 | 128 | 0.6097 | 1 | Pass |
| Qwen 1.5B Instruct | math | P | 3e-6 | 29 | 0 | 1024 | 0.5050 | 0 | Recorded |
| Qwen 1.5B Instruct | math | K8 | 3e-6 | 29 | 0 | 1024 | 0.5605 | 0 | Recorded |
| Qwen 1.5B Instruct | math | R | 3e-6 | 29 | 0 | 1024 | 0.6097 | 2 | Pass |
| Qwen 1.5B Instruct | math | L | 1e-6 | 29 | 0 | 128 | 0.6097 | 3 | Pass |
| Qwen 1.5B Instruct | math | P | 1e-6 | 29 | 0 | 1024 | 0.5050 | 1 | Pass |
| Qwen 1.5B Instruct | math | K8 | 1e-6 | 29 | 0 | 1024 | 0.5605 | 1 | Pass |
| Qwen 1.5B Instruct | math | R | 1e-6 | 29 | 1 | 1024 | 0.6097 | 0 | Recorded |
