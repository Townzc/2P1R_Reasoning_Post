# M1 · MATH rate selection on 5,000 questions

Llama Instruct had P − L of +0.38 pp (95% CI -0.80 to +1.54) and L − R of +6.30 pp (95% CI +5.04 to +7.60).

Qwen Instruct had P − L of -0.28 pp (95% CI -1.44 to +0.88) and L − R of +7.06 pp (95% CI +5.74 to +8.38).

Neither student showed a threshold-sized P versus L difference after rate selection. The earlier absence of a detectable benefit from more MATH questions persisted after tuning.

Repetition still reduced Llama Instruct MATH accuracy after rate selection. The interpretation differs by task.

Across both students 8/8 full-test maxima occurred below 1e-5. The strongest trained Qwen endpoint scored 46.04% against the frozen 51.92% untuned reference.

Every trained Qwen endpoint lost at least three points. This student is reported separately and does not support an allocation rule on MATH.

The lower grid stops at 1e-6. Very small updates could move Qwen closer to its untuned accuracy.

Every run for the same student uses one approved scientific commit. Training and greedy evaluation for each cell use the same physical GPU. The GPU column links to the retirement receipt. The first-step checks use all earlier matching references across both devices.

| Student | Packet | Scientific commit | Physical GPUs |
| --- | --- | --- | --- |
| Llama Instruct | C | `fedc82205a8dfcaa3679e8ac7dfd342e4d88125f` | 0 |
| Qwen Instruct | C | `fedc82205a8dfcaa3679e8ac7dfd342e4d88125f` | 0, 1 |

Exploratory results from `fedc82205a8dfcaa3679e8ac7dfd342e4d88125f`. [Frozen analysis](ANALYSIS.json) · [Input index](../M1_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Met |
| --- | --- | --- |
| M1-a | Llama Instruct R improves by at least 3 pp from 1e-5 to 3e-6. | Yes |
| M1-b | Llama Instruct P and L fall below threshold in both directions. | Yes |
| M1-c | Llama Instruct L and R fall below threshold in both directions. | No |
| M1-d | Llama Instruct P − R reaches the positive threshold. | Yes |
| M1-e | Every trained Qwen endpoint falls at least 3 pp below untuned Qwen (51.92%). | Yes |
| M1-f | Qwen Instruct P and L fall below threshold in both directions. | Yes |
| M1-g | The Qwen L − R gap at 3e-6 is at least 4 pp smaller than at 1e-5. | No |
| M1-h | At least six of eight full-test best rates are below 1e-5. | Yes |

## Analysis

Learning rates are selected on odd test questions and scored on even questions, then reversed. Ties select the smaller rate. Full-test maxima are descriptive. Intervals use 10,000 paired bootstrap resamples of questions. The threshold requires an absolute gap of at least 3 percentage points and a 95% interval excluding zero. A directed prediction needs a positive gap.

Two-seed results average each question across seeds before rate selection. A clear difference also requires consistent seed directions. Equivalence requires a 95% interval strictly inside ±3 points. Single-seed results report threshold attainment only.

Each evaluation covers 5,000 MATH questions. The Qwen Instruct L and P cells at 1e-5 reuse the verified B0 endpoints. An arm received one 3e-5 extension only when 1e-5 strictly beat both lower rates.

### Llama Instruct · upper boundary

| Arm | Correct at 1e-6 | At 3e-6 | At 1e-5 | Open 3e-5 |
| --- | --- | --- | --- | --- |
| L | 1397 | 1559 | 1300 | No |
| P | 1601 | 1599 | 1398 | No |
| K8 | 1604 | 1581 | 1266 | No |
| R | 1135 | 1244 | 948 | No |

### Llama Instruct · greedy, seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 31.18 | 3e-6 | 31.18 |
| P | 1e-6, 3e-6, 1e-5 | 3e-6 | 1e-6 | 31.56 | 1e-6 | 32.02 |
| K8 | 1e-6, 3e-6, 1e-5 | 1e-6 | 1e-6 | 32.08 | 1e-6 | 32.08 |
| R | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 24.88 | 3e-6 | 24.88 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | +0.38 | [-0.80, +1.54] | 17 (+0.38) | below threshold |
| P − K8 | -0.52 | [-1.64, +0.60] | 17 (-0.52) | below threshold |
| P − R | +6.68 | [+5.42, +7.94] | 17 (+6.68) | threshold met |
| L − R | +6.30 | [+5.04, +7.60] | 17 (+6.30) | threshold met |
| K8 − R | +7.20 | [+5.96, +8.48] | 17 (+7.20) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for P at 1e-6, K8 at 1e-6. Rates beyond the grid remain untested.

### Qwen Instruct · upper boundary

| Arm | Correct at 1e-6 | At 3e-6 | At 1e-5 | Open 3e-5 |
| --- | --- | --- | --- | --- |
| L | 2218 | 2290 | 2158 | No |
| P | 2286 | 2277 | 2174 | No |
| K8 | 2257 | 2302 | 2023 | No |
| R | 1937 | 1764 | 1635 | No |

### Qwen Instruct · greedy, seed 17

| Arm | Candidate rates | Odd → even | Even → odd | Cross-fitted % | Best on all | Best % |
| --- | --- | --- | --- | --- | --- | --- |
| L | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 45.80 | 3e-6 | 45.80 |
| P | 1e-6, 3e-6, 1e-5 | 1e-6 | 3e-6 | 45.52 | 1e-6 | 45.72 |
| K8 | 1e-6, 3e-6, 1e-5 | 3e-6 | 3e-6 | 46.04 | 3e-6 | 46.04 |
| R | 1e-6, 3e-6, 1e-5 | 1e-6 | 1e-6 | 38.74 | 1e-6 | 38.74 |

| Contrast | Δ pp | 95% CI | Seed (Δ pp) | Decision |
| --- | --- | --- | --- | --- |
| P − L | -0.28 | [-1.44, +0.88] | 17 (-0.28) | below threshold |
| P − K8 | -0.52 | [-1.74, +0.68] | 17 (-0.52) | below threshold |
| P − R | +6.78 | [+5.48, +8.08] | 17 (+6.78) | threshold met |
| L − R | +7.06 | [+5.74, +8.38] | 17 (+7.06) | threshold met |
| K8 − R | +7.30 | [+6.00, +8.62] | 17 (+7.30) | threshold met |

Grid limit. The full-test maximum lies at a tested boundary for P at 1e-6, R at 1e-6. Rates beyond the grid remain untested.

## Newly trained cells

| Student | Arm and receipt | Rate | Seed | Greedy | Greedy % | Capped | Final 64 loss | GPU and retirement |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | [L](../cells/m1_llama_instruct_math_p512_k1_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 1559/5000 | 31.18 | 623 | 0.33195 | [0](../cells/m1_llama_instruct_math_p512_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [P](../cells/m1_llama_instruct_math_p4096_k1_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 1599/5000 | 31.98 | 539 | 0.32318 | [0](../cells/m1_llama_instruct_math_p4096_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [K8](../cells/m1_llama_instruct_math_p512_k8_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 1581/5000 | 31.62 | 486 | 0.30495 | [0](../cells/m1_llama_instruct_math_p512_k8_e2_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [R](../cells/m1_llama_instruct_math_p512_k1_e16_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 1244/5000 | 24.88 | 111 | 0.00040 | [0](../cells/m1_llama_instruct_math_p512_k1_e16_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [L](../cells/m1_llama_instruct_math_p512_k1_e2_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 1397/5000 | 27.94 | 848 | 0.42209 | [0](../cells/m1_llama_instruct_math_p512_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Llama Instruct | [P](../cells/m1_llama_instruct_math_p4096_k1_e2_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 1601/5000 | 32.02 | 669 | 0.39758 | [0](../cells/m1_llama_instruct_math_p4096_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Llama Instruct | [K8](../cells/m1_llama_instruct_math_p512_k8_e2_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 1604/5000 | 32.08 | 657 | 0.37142 | [0](../cells/m1_llama_instruct_math_p512_k8_e2_lr1em06_s17/RETIREMENT.json) |
| Llama Instruct | [R](../cells/m1_llama_instruct_math_p512_k1_e16_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 1135/5000 | 22.70 | 153 | 0.01717 | [0](../cells/m1_llama_instruct_math_p512_k1_e16_lr1em06_s17/RETIREMENT.json) |
| Llama Instruct | [L](../cells/m1_llama_instruct_math_p512_k1_e2_s17/VERIFIED.json) | 1e-5 | 17 | 1300/5000 | 26.00 | 628 | 0.21447 | [0](../cells/m1_llama_instruct_math_p512_k1_e2_s17/RETIREMENT.json) |
| Llama Instruct | [P](../cells/m1_llama_instruct_math_p4096_k1_e2_s17/VERIFIED.json) | 1e-5 | 17 | 1398/5000 | 27.96 | 537 | 0.24847 | [0](../cells/m1_llama_instruct_math_p4096_k1_e2_s17/RETIREMENT.json) |
| Llama Instruct | [K8](../cells/m1_llama_instruct_math_p512_k8_e2_s17/VERIFIED.json) | 1e-5 | 17 | 1266/5000 | 25.32 | 581 | 0.24475 | [0](../cells/m1_llama_instruct_math_p512_k8_e2_s17/RETIREMENT.json) |
| Llama Instruct | [R](../cells/m1_llama_instruct_math_p512_k1_e16_s17/VERIFIED.json) | 1e-5 | 17 | 948/5000 | 18.96 | 305 | 0.00024 | [0](../cells/m1_llama_instruct_math_p512_k1_e16_s17/RETIREMENT.json) |
| Qwen Instruct | [L](../cells/m1_qwen_instruct_math_p512_k1_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 2290/5000 | 45.80 | 528 | 0.36532 | [0](../cells/m1_qwen_instruct_math_p512_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/m1_qwen_instruct_math_p4096_k1_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 2277/5000 | 45.54 | 495 | 0.35490 | [0](../cells/m1_qwen_instruct_math_p4096_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [K8](../cells/m1_qwen_instruct_math_p512_k8_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 2302/5000 | 46.04 | 503 | 0.32374 | [0](../cells/m1_qwen_instruct_math_p512_k8_e2_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/m1_qwen_instruct_math_p512_k1_e16_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 1764/5000 | 35.28 | 32 | 0.00060 | [0](../cells/m1_qwen_instruct_math_p512_k1_e16_lr3em06_s17/RETIREMENT.json) |
| Qwen Instruct | [L](../cells/m1_qwen_instruct_math_p512_k1_e2_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 2218/5000 | 44.36 | 584 | 0.41720 | [0](../cells/m1_qwen_instruct_math_p512_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen Instruct | [P](../cells/m1_qwen_instruct_math_p4096_k1_e2_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 2286/5000 | 45.72 | 596 | 0.40634 | [0](../cells/m1_qwen_instruct_math_p4096_k1_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen Instruct | [K8](../cells/m1_qwen_instruct_math_p512_k8_e2_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 2257/5000 | 45.14 | 595 | 0.37701 | [0](../cells/m1_qwen_instruct_math_p512_k8_e2_lr1em06_s17/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/m1_qwen_instruct_math_p512_k1_e16_lr1em06_s17/VERIFIED.json) | 1e-6 | 17 | 1937/5000 | 38.74 | 187 | 0.15664 | [1](../cells/m1_qwen_instruct_math_p512_k1_e16_lr1em06_s17/RETIREMENT.json) |
| Qwen Instruct | [K8](../cells/m1_qwen_instruct_math_p512_k8_e2_s17/VERIFIED.json) | 1e-5 | 17 | 2023/5000 | 40.46 | 534 | 0.25932 | [1](../cells/m1_qwen_instruct_math_p512_k8_e2_s17/RETIREMENT.json) |
| Qwen Instruct | [R](../cells/m1_qwen_instruct_math_p512_k1_e16_s17/VERIFIED.json) | 1e-5 | 17 | 1635/5000 | 32.70 | 103 | 0.00017 | [1](../cells/m1_qwen_instruct_math_p512_k1_e16_s17/RETIREMENT.json) |

## First-step checks

The maximum allowed absolute difference is 0.0002 across all retained references with identical model, training file and seed. A dash indicates that the observation was recorded without a matching reference.

| Student | Arm | Rate | Seed | Updates | Loss | Reference | Runs | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | L | 3e-6 | 17 | 128 | 0.5924 | — | 0 | Recorded |
| Llama Instruct | P | 3e-6 | 17 | 1024 | 0.6298 | — | 0 | Recorded |
| Llama Instruct | K8 | 3e-6 | 17 | 1024 | 0.5136 | — | 0 | Recorded |
| Llama Instruct | R | 3e-6 | 17 | 1024 | 0.5924 | 0.5924 | 1 | Pass |
| Llama Instruct | L | 1e-6 | 17 | 128 | 0.5924 | 0.5924 | 2 | Pass |
| Llama Instruct | P | 1e-6 | 17 | 1024 | 0.6298 | 0.6298 | 1 | Pass |
| Llama Instruct | K8 | 1e-6 | 17 | 1024 | 0.5136 | 0.5136 | 1 | Pass |
| Llama Instruct | R | 1e-6 | 17 | 1024 | 0.5924 | 0.5924 | 3 | Pass |
| Llama Instruct | L | 1e-5 | 17 | 128 | 0.5924 | 0.5924 | 4 | Pass |
| Llama Instruct | P | 1e-5 | 17 | 1024 | 0.6298 | 0.6298 | 2 | Pass |
| Llama Instruct | K8 | 1e-5 | 17 | 1024 | 0.5136 | 0.5136 | 2 | Pass |
| Llama Instruct | R | 1e-5 | 17 | 1024 | 0.5924 | 0.5924 | 5 | Pass |
| Qwen Instruct | L | 3e-6 | 17 | 128 | 0.5463 | 0.5463 | 5 | Pass |
| Qwen Instruct | P | 3e-6 | 17 | 1024 | 0.5636 | 0.5636 | 1 | Pass |
| Qwen Instruct | K8 | 3e-6 | 17 | 1024 | 0.4479 | — | 0 | Recorded |
| Qwen Instruct | R | 3e-6 | 17 | 1024 | 0.5463 | 0.5463 | 6 | Pass |
| Qwen Instruct | L | 1e-6 | 17 | 128 | 0.5463 | 0.5463 | 7 | Pass |
| Qwen Instruct | P | 1e-6 | 17 | 1024 | 0.5636 | 0.5636 | 2 | Pass |
| Qwen Instruct | K8 | 1e-6 | 17 | 1024 | 0.4479 | 0.4479 | 2 | Pass |
| Qwen Instruct | R | 1e-6 | 17 | 1024 | 0.5463 | 0.5463 | 9 | Pass |
| Qwen Instruct | K8 | 1e-5 | 17 | 1024 | 0.4479 | 0.4479 | 1 | Pass |
| Qwen Instruct | R | 1e-5 | 17 | 1024 | 0.5463 | 0.5463 | 8 | Pass |

L uses (512, 1, 2), P uses (4096, 1, 2), and R uses (512, 1, 16). K8 uses (512, 8, 2). Coordinates give question count, solutions per question and epochs.
