# Amendment 11 · Addendum 6

All blocks used the approved scientific commit `0b780449f8b186b219151d4c3ec4c64dadb51067`.

The 66 endpoints comprise 54 new training runs, eight retained H1/H2 checkpoints, two untuned models and two reused B0 results. L used 512 questions with one solution each for two epochs. P used 4,096 questions with one solution each, and K8 used 512 questions with eight solutions each, both for two epochs. R repeated L's data for 16 epochs.

## Findings

On Llama Instruct, P and K8 were equivalent after cross-fitted learning-rate selection. Their paired 95% intervals fell inside the registered ±3 percentage-point band for both greedy and sampled accuracy. At a fixed learning rate of 1e-5, P exceeded K8 by 6.48 points in greedy accuracy (95% CI +4.36 to +8.57). Spending the same training budget on new questions also improved greedy accuracy over repeating the same questions. The cross-fitted P − R difference was +6.60 points (+4.51 to +8.72). L − R was indeterminate under greedy scoring and equivalent under sampling. At a fixed 1e-5, the greedy L − R difference reached +11.45 points (+9.36 to +13.53). [H3 results](h3_retained/README.md)

On the other two models, P exceeded K8 by 6.14 points for Llama base and 3.56 points for Qwen Instruct. Both differences reached the single-seed threshold. The two Instruct models therefore gave different decisions for P − K8. On Qwen, P scored 73.46% and K8 scored 69.90% after cross-fitting. K8's odd-question fold selected 1e-6 and its even-question fold selected 3e-6. Each H4 model used seed 17. [Llama base](h4_a/README.md) · [Qwen Instruct](h4_b/README.md)

The untuned greedy baselines were 4.62% for Llama Instruct and 59.44% for Qwen Instruct. Training L at 3e-6 raised Llama Instruct by 44.88 points (+42.00 to +47.76). For T1, the four two-epoch allocations scored 53.90–55.12% at 3e-6. At 1e-5, the 1,024-question, four-solution allocation exceeded K8 by 6.82 points (+4.17 to +9.63). At 3e-6, P exceeded the 1,024-question, one-solution, eight-epoch allocation by 8.72 points (+5.99 to +11.37). T1 used seed 17. [Untuned models](u1/README.md) · [T1 results](t1/README.md)

Only H3 P triggered the lower learning rate of 3e-7, for both seeds. All eight H4 boundary decisions closed within the original four-rate grid. [H3 decisions](h3_x/README.md) · [Llama base decisions](h4_a_x/README.md) · [Qwen decisions](h4_b_x/README.md)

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

A separate CPU pass matched all 411,528 new question/draw records to their labels and checked accuracy, length caps, normal endings and mean output length. Replaying the frozen analysis reproduced the published JSON byte for byte. The A800 rehashed all 88 native archives before shutdown. [Final verification and power state](FINAL_VERIFICATION.json) · [Native archive and volume checks](CLOSEOUT_STORAGE.json)

[Full analysis](ANALYSIS.json) · [Prediction decisions](PREDICTIONS.json) · [Evidence index](INDEX.json) · [Closeout](CLOSEOUT.json)
