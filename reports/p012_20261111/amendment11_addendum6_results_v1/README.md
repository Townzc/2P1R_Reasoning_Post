# Amendment 11 · Addendum 6

All blocks used the approved scientific commit `0b780449f8b186b219151d4c3ec4c64dadb51067`.

## Cross-fitted comparisons

Differences use opposite-fold learning rate selection. Confidence intervals use 10,000 paired resamples of the 1,319 questions.

| Setting | Metric | Contrast | Difference (pp) | Paired 95% interval (pp) | Decision |
|---|---|---|---:|---:|---|
| Llama Instruct, seeds 17 and 29 | greedy | P − L | +4.13 | [+2.01, +6.29] | Clear |
| Llama Instruct, seeds 17 and 29 | greedy | P − K8 | -0.45 | [-2.50, +1.63] | Equivalent |
| Llama Instruct, seeds 17 and 29 | greedy | P − R | +6.60 | [+4.51, +8.72] | Clear |
| Llama Instruct, seeds 17 and 29 | greedy | L − R | +2.46 | [+0.38, +4.59] | Indeterminate |
| Llama Instruct, seeds 17 and 29 | greedy | K8 − R | +7.05 | [+4.93, +9.17] | Clear |
| Llama Instruct, seeds 17 and 29 | sampled | P − L | +5.43 | [+4.50, +6.40] | Clear |
| Llama Instruct, seeds 17 and 29 | sampled | P − K8 | +1.25 | [+0.31, +2.21] | Equivalent |
| Llama Instruct, seeds 17 and 29 | sampled | P − R | +6.30 | [+5.11, +7.52] | Clear |
| Llama Instruct, seeds 17 and 29 | sampled | L − R | +0.87 | [-0.25, +2.01] | Equivalent |
| Llama Instruct, seeds 17 and 29 | sampled | K8 − R | +5.06 | [+3.84, +6.25] | Clear |
| Llama base | greedy | P − L | +15.16 | [+12.59, +17.82] | Threshold met |
| Llama base | greedy | P − K8 | +6.14 | [+3.49, +8.79] | Threshold met |
| Llama base | greedy | P − R | +17.21 | [+14.56, +19.79] | Threshold met |
| Llama base | greedy | L − R | +2.05 | [-0.23, +4.25] | Below threshold |
| Llama base | greedy | K8 − R | +11.07 | [+8.64, +13.42] | Threshold met |
| Qwen Instruct | greedy | P − L | +6.44 | [+4.17, +8.79] | Threshold met |
| Qwen Instruct | greedy | P − K8 | +3.56 | [+1.44, +5.69] | Threshold met |
| Qwen Instruct | greedy | P − R | +7.81 | [+5.16, +10.54] | Threshold met |
| Qwen Instruct | greedy | L − R | +1.36 | [-1.29, +4.02] | Below threshold |
| Qwen Instruct | greedy | K8 − R | +4.25 | [+1.67, +6.90] | Threshold met |

## Registered predictions

| Block | Supported | Unsupported | Pending |
|---|---|---|---|
| H3 | H3-a, H3-c, H3-d, H3-e, H3-f, H3-g, H3-h, H3-i, H3-j, H3-k | H3-b | — |
| U1 | U1-a, U1-b | — | — |
| T1 | T1-a, T1-b | T1-c | — |
| H4 | H4-b, H4-c, H4-d, H4-e, H4-g, H4-h | H4-a, H4-f | — |

## Block evidence

| Block | Registered endpoints executed or reused |
|---|---:|
| [H3-A](h3_a/README.md) | 4 |
| [H3-B](h3_b/README.md) | 12 |
| [H3-X](h3_x/README.md) | 2 |
| [H1/H2 retained checkpoints](h3_retained/README.md) | 8 |
| [U1](u1/README.md) | 2 |
| [T1](t1/README.md) | 6 |
| [H4-A](h4_a/README.md) | 16 |
| [H4-A boundary](h4_a_x/README.md) | 0 |
| [H4-B](h4_b/README.md) | 16 |
| [H4-B boundary](h4_b_x/README.md) | 0 |

The evidence index contains 56 new greedy evaluations and 32 sampled evaluations. The final reconciliation binds 62 checkpoint retirements to their evidence releases.

[Full analysis](ANALYSIS.json) · [Prediction decisions](PREDICTIONS.json) · [Evidence index](INDEX.json) · [Closeout](CLOSEOUT.json)
