# F1 · Held-out formula check at 3e-6

The frozen formula hit 6 of six targets within ±4 pp. Its RMSE was 1.38 pp, compared with 2.09 pp for the nearest anchor. For the three cells with multiple solutions the corresponding formula and repetition errors were 1.46 and 5.41 pp.

At 4,096 questions the sampled four-solution arm minus P was +3.39 pp (95% CI +2.30 to +4.46).

Adding solutions after exhausting the question pool improved sampled accuracy at 3e-6 in this seed.

Exploratory results from `ffc0c32fc8fbe6e51270bd3164952d3b7ff54567`. [Frozen analysis](ANALYSIS.json) · [Input index](../F1_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Met |
| --- | --- | --- |
| F1-a | At least five frozen formula targets fall within ±4 pp. | Yes |
| F1-b | The single-epoch target falls within ±4 pp. | Yes |
| F1-c | The formula beats the nearest anchor on six-cell RMSE. | Yes |
| F1-d | The formula beats the repetition control on RMSE for K > 1. | Yes |
| F1-e | The sampled (4096, 4, 2) score exceeds P with an interval excluding zero. | Yes |

## Analysis

The formula uses the frozen two-seed anchors at 3e-6. The three targets per cell come from the registered table. The rounded coefficients give the descriptive expression below.

`accuracy (%) = 49.697 + 1.567 log₂(P/512) + 1.529 log₂(K) − 0.821 log₂(E/2)`

| (P, K, E) | Greedy % | Sampled % | Formula % | Repeat % | Nearest % | Actual − formula (pp) | ±4 pp |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (2048, 1, 2) | 54.74 | 50.86 | 52.83 | 52.83 | 54.40 | +1.91 | Yes |
| (512, 4, 2) | 54.81 | 50.57 | 52.75 | 48.05 | 54.28 | +2.06 | Yes |
| (4096, 1, 1) | 54.89 | 49.05 | 55.22 | 55.22 | 54.40 | -0.33 | Yes |
| (4096, 1, 4) | 52.46 | 51.66 | 53.58 | 53.58 | 54.40 | -1.12 | Yes |
| (4096, 2, 2) | 55.65 | 54.22 | 55.93 | 53.58 | 54.40 | -0.28 | Yes |
| (4096, 4, 2) | 58.91 | 56.03 | 57.46 | 52.75 | 54.40 | +1.45 | Yes |

| RMSE (pp) | Formula | Repeat | Nearest |
| --- | --- | --- | --- |
| All six | 1.380 | 3.936 | 2.092 |
| K > 1 | 1.465 | 5.415 | 2.718 |

F1-c, F1-d and F1-e are the primary tests because the ±4 point band is wide relative to this range. F1-e uses the positive paired difference and exclusion of zero, with no 3-point requirement. The sampled comparison reuses seed 17 of P at 3e-6.

## Newly trained cells

| Student | Arm and receipt | Rate | Seed | Greedy | Greedy % | Capped | Final 64 loss | Sampled % | Capped draws | GPU and retirement |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | [(4096, 1, 1)](../cells/f1_llama_instruct_gsm8k_p4096_k1_e1_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 724/1319 | 54.89 | 15 | 0.33502 | 49.05 | 28 | [0](../cells/f1_llama_instruct_gsm8k_p4096_k1_e1_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [(2048, 1, 2)](../cells/f1_llama_instruct_gsm8k_p2048_k1_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 722/1319 | 54.74 | 13 | 0.21163 | 50.86 | 52 | [0](../cells/f1_llama_instruct_gsm8k_p2048_k1_e2_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [(512, 4, 2)](../cells/f1_llama_instruct_gsm8k_p512_k4_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 723/1319 | 54.81 | 12 | 0.22791 | 50.57 | 49 | [0](../cells/f1_llama_instruct_gsm8k_p512_k4_e2_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [(4096, 1, 4)](../cells/f1_llama_instruct_gsm8k_p4096_k1_e4_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 692/1319 | 52.46 | 13 | 0.05779 | 51.66 | 70 | [0](../cells/f1_llama_instruct_gsm8k_p4096_k1_e4_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [(4096, 2, 2)](../cells/f1_llama_instruct_gsm8k_p4096_k2_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 734/1319 | 55.65 | 15 | 0.21100 | 54.22 | 36 | [0](../cells/f1_llama_instruct_gsm8k_p4096_k2_e2_lr3em06_s17/RETIREMENT.json) |
| Llama Instruct | [(4096, 4, 2)](../cells/f1_llama_instruct_gsm8k_p4096_k4_e2_lr3em06_s17/VERIFIED.json) | 3e-6 | 17 | 777/1319 | 58.91 | 12 | 0.21332 | 56.03 | 44 | [0](../cells/f1_llama_instruct_gsm8k_p4096_k4_e2_lr3em06_s17/RETIREMENT.json) |

## First-step checks

The maximum allowed absolute difference is 0.0002 across all retained references with identical model, training file and seed. A dash indicates that the observation was recorded without a matching reference.

| Student | Arm | Rate | Seed | Updates | Loss | Reference | Runs | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | (4096, 1, 1) | 3e-6 | 17 | 512 | 0.4926 | 0.4926 | 5 | Pass |
| Llama Instruct | (2048, 1, 2) | 3e-6 | 17 | 512 | 0.6648 | 0.6648 | 2 | Pass |
| Llama Instruct | (512, 4, 2) | 3e-6 | 17 | 512 | 0.7384 | — | 0 | Recorded |
| Llama Instruct | (4096, 1, 4) | 3e-6 | 17 | 2048 | 0.4926 | 0.4926 | 6 | Pass |
| Llama Instruct | (4096, 2, 2) | 3e-6 | 17 | 2048 | 0.6647 | — | 0 | Recorded |
| Llama Instruct | (4096, 4, 2) | 3e-6 | 17 | 4096 | 0.5477 | — | 0 | Recorded |
