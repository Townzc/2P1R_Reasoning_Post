# V1 sampled evaluation

Thirteen retained checkpoints generated 156,072 responses with temperature 0.7 and top-p 1.0. GSM8K has eight draws per question and MATH has four. The paired unit is one question and its score is the fraction of correct draws.

| Checkpoint | Questions × draws | Sampled | Greedy | Sampled − greedy (pp) |
|---|---|---|---|---|
| [b0_l](a11_v1_b0_l_sampled_v1.zip) | 1,319 × 8 | 64.07% | 65.66% | -1.58 [-3.33, +0.15] |
| [b0_p](a11_v1_b0_p_sampled_v1.zip) | 1,319 × 8 | 69.16% | 70.28% | -1.12 [-2.79, +0.50] |
| [s1_20261203](a11_v1_s1_20261203_sampled_v1.zip) | 1,319 × 8 | 64.82% | 70.05% | -5.23 [-7.02, -3.44] |
| [s1_20261204](a11_v1_s1_20261204_sampled_v1.zip) | 1,319 × 8 | 64.94% | 67.70% | -2.77 [-4.57, -1.01] |
| [s1_20261205](a11_v1_s1_20261205_sampled_v1.zip) | 1,319 × 8 | 65.07% | 67.85% | -2.79 [-4.59, -1.00] |
| [d_g1_512_s17](a11_v1_d_g1_512_s17_sampled_v1.zip) | 1,319 × 8 | 13.29% | 15.92% | -2.63 [-4.26, -1.05] |
| [d_g1_4096_s17](a11_v1_d_g1_4096_s17_sampled_v1.zip) | 1,319 × 8 | 26.21% | 29.72% | -3.51 [-5.40, -1.68] |
| [d_g1_16384_s17](a11_v1_d_g1_16384_s17_sampled_v1.zip) | 1,319 × 8 | 37.39% | 42.30% | -4.92 [-6.82, -2.99] |
| [d_g1_512_s29](a11_v1_d_g1_512_s29_sampled_v1.zip) | 1,319 × 8 | 13.41% | 16.68% | -3.27 [-4.98, -1.61] |
| [d_g1_4096_s29](a11_v1_d_g1_4096_s29_sampled_v1.zip) | 1,319 × 8 | 25.88% | 28.81% | -2.93 [-4.78, -1.12] |
| [d_g1_16384_s29](a11_v1_d_g1_16384_s29_sampled_v1.zip) | 1,319 × 8 | 37.11% | 40.41% | -3.30 [-5.18, -1.38] |
| [d_m1_512](a11_v1_d_m1_512_sampled_v1.zip) | 5,000 × 4 | 40.23% | 43.00% | -2.77 [-3.77, -1.76] |
| [d_m1_65536](a11_v1_d_m1_65536_sampled_v1.zip) | 5,000 × 4 | 42.95% | 45.36% | -2.42 [-3.38, -1.47] |

| Paired contrast | Sampled (pp) | Greedy (pp) |
|---|---|---|
| B0 P − L | +5.09 [+3.84, +6.33] | +4.62 [+2.12, +7.20] |
| MATH 65536 − 512 | +2.71 [+1.97, +3.45] | +2.36 [+1.06, +3.68] |

| Measure | Sampled (pp) | Greedy (pp) |
|---|---|---|
| Range across four Qwen L subsets | 1.00 | 4.40 |
| B0 P − L interval half-width | 1.25 | 2.54 |

| Llama base, D-G1 comparison | Sampled (pp) | Greedy (pp) |
|---|---|---|
| 4096 − 512, seed 17 | +12.93 [+11.67, +14.20] | +13.80 [+11.22, +16.38] |
| 16384 − 4096, seed 17 | +11.17 [+9.98, +12.37] | +12.59 [+9.86, +15.31] |
| 16384 − 512, seed 17 | +24.10 [+22.57, +25.69] | +26.38 [+23.65, +29.11] |
| 4096 − 512, seed 29 | +12.47 [+11.27, +13.68] | +12.13 [+9.63, +14.71] |
| 16384 − 4096, seed 29 | +11.23 [+10.06, +12.45] | +11.60 [+8.87, +14.33] |
| 16384 − 512, seed 29 | +23.70 [+22.19, +25.25] | +23.73 [+21.00, +26.46] |
| seed 29 − seed 17, 512 questions | +0.12 [-0.76, +1.01] | +0.76 [-1.44, +2.96] |
| seed 29 − seed 17, 4,096 questions | -0.33 [-1.30, +0.63] | -0.91 [-3.41, +1.52] |
| seed 29 − seed 17, 16,384 questions | -0.27 [-1.31, +0.75] | -1.90 [-4.47, +0.68] |

Sampled accuracy was below greedy accuracy at 13 of the 13 checkpoints. The JSON reports both seed ladders, the seed differences at each problem count, and the P − L interval half-widths.

## Registered predictions

| Prediction | Result |
|---|---|
| V1-a · The sampled range across four Qwen L subsets is at least 3 points | Unmet |
| V1-b · At least 10 of 13 sampled accuracies are below greedy | Met |
| V1-c · Sampling reduces the B0 P − L interval half-width by at least 20% | Met |
| V1-d · Sampled MATH 65,536 minus 512 is at least 1 point with an interval excluding zero | Met |

[Complete analysis](V1_ANALYSIS.json) · [Preregistered protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9775e6ed/audit/claude/20261203e/P012_AMENDMENT_11_ADDENDUM_4.md).
