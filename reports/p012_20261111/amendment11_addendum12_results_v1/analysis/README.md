# Inkling results pending independent review

Primary accuracy uses the last boxed answer over all 1,000 responses. The registered finish flag requires an SDK stop and token 200006. Natural stop counts any SDK stop. Each conditional accuracy uses its own cell and stop definition.

The [common training set](../../amendment11_addendum11_t3_results_v1/README.md) favors easier questions because long thinking traces can exceed the context limit. The three 512-question training sets use exactly the same parents. The larger short-rewrite arm includes the 187 skipped parents.

| Request | Last box | First box | Body | Boxed | Mean output tokens | Registered finish | Natural stop | Accuracy given finish | Accuracy given natural stop |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [t3_untuned](../../amendment11_addendum11_t3_results_v1/t3_untuned/RESULT.json) | 35.00% | 38.00% | 0.00% | 57.60% | 12,306.73 | 0.00% | 31.20% | undefined | 59.94% |
| [t3_concise_l_s17](../../amendment11_addendum11_t3_results_v1/t3_concise_l_s17/RESULT.json) | 69.50% | 69.50% | 69.50% | 96.00% | 1,072.37 | 96.20% | 96.20% | 72.25% | 72.25% |
| [t3_long_l_s17](../../amendment11_addendum11_t3_results_v1/t3_long_l_s17/RESULT.json) | 82.00% | 82.10% | 82.00% | 90.20% | 2,792.82 | 90.30% | 90.40% | 90.81% | 90.71% |
| [t3_thinking_l_s17](../../amendment11_addendum11_t3_results_v1/t3_thinking_l_s17/RESULT.json) | 69.10% | 5.40% | 64.30% | 70.70% | 9,753.57 | 65.60% | 65.70% | 98.17% | 98.02% |
| [t3_concise_r_s17](../../amendment11_addendum11_t3_results_v1/t3_concise_r_s17/RESULT.json) | 65.00% | 65.00% | 65.00% | 97.00% | 936.34 | 97.00% | 97.00% | 67.01% | 67.01% |
| [t3_long_r_s17](../../amendment11_addendum11_t3_results_v1/t3_long_r_s17/RESULT.json) | 74.10% | 74.00% | 74.10% | 86.70% | 3,033.34 | 86.80% | 86.80% | 85.37% | 85.37% |
| [t3_thinking_r_s17](../../amendment11_addendum11_t3_results_v1/t3_thinking_r_s17/RESULT.json) | 69.50% | 12.10% | 65.60% | 72.30% | 9,459.70 | 68.20% | 69.00% | 96.19% | 95.65% |
| [t3_thinking_l_s29](../../amendment11_addendum11_t3_results_v1/t3_thinking_l_s29/RESULT.json) | 68.60% | 6.60% | 65.50% | 70.30% | 9,589.61 | 66.80% | 66.90% | 98.05% | 97.91% |
| [t3_thinking_r_s29](../../amendment11_addendum11_t3_results_v1/t3_thinking_r_s29/RESULT.json) | 72.30% | 10.30% | 69.70% | 74.30% | 9,093.69 | 71.80% | 71.90% | 97.49% | 97.50% |
| [t3_concise_l_s29](../../amendment11_addendum11_t3_results_v1/t3_concise_l_s29/RESULT.json) | 66.50% | 66.50% | 66.50% | 97.70% | 810.96 | 97.80% | 97.80% | 68.00% | 68.00% |
| [t3_concise_r_s29](../../amendment11_addendum11_t3_results_v1/t3_concise_r_s29/RESULT.json) | 63.60% | 63.60% | 63.60% | 95.80% | 1,098.75 | 96.00% | 96.00% | 66.25% | 66.25% |
| [t6_concise_l_s17](../../amendment11_addendum12_results_v1/t6_concise_l_s17/RESULT.json) | 69.40% | — | 69.40% | 97.80% | 788.23 | 97.80% | — | 70.96% | — |
| [t6_concise_r_s17](../../amendment11_addendum12_results_v1/t6_concise_r_s17/RESULT.json) | 67.20% | — | 67.20% | 96.40% | 921.04 | 97.40% | — | 68.99% | — |
| [t6_concise_l_s29](../../amendment11_addendum12_results_v1/t6_concise_l_s29/RESULT.json) | 68.40% | — | 68.40% | 98.40% | 688.32 | 98.60% | — | 69.37% | — |
| [t6_concise_r_s29](../../amendment11_addendum12_results_v1/t6_concise_r_s29/RESULT.json) | 70.00% | — | 69.90% | 94.00% | 1,336.84 | 94.90% | — | 73.76% | — |
| [t3_concise_p_s17](../../amendment11_addendum11_t3_results_v1/t3_concise_p_s17/RESULT.json) | 67.90% | 67.90% | 67.90% | 98.70% | 718.45 | 98.70% | 98.70% | 68.79% | 68.79% |
| [t3_concise_p_s29](../../amendment11_addendum11_t3_results_v1/t3_concise_p_s29/RESULT.json) | 69.10% | 69.10% | 69.10% | 97.50% | 879.97 | 98.00% | 98.00% | 70.51% | 70.51% |
| [t3_long_l_s29](../../amendment11_addendum11_t3_results_v1/t3_long_l_s29/RESULT.json) | 81.80% | 81.80% | 81.80% | 89.70% | 2,720.97 | 90.20% | 90.40% | 90.69% | 90.49% |
| [t3_long_r_s29](../../amendment11_addendum11_t3_results_v1/t3_long_r_s29/RESULT.json) | 75.20% | 75.20% | 75.20% | 89.20% | 2,688.91 | 89.70% | 89.70% | 83.84% | 83.84% |

The untuned model never ended with token 200006. Its 312 natural stops all ended with token 199999.

The listed cells cost at most USD 122.3044168 before caching discounts, including any separately charged interrupted work.

## Cells without a result

| Request | Reason | Settled USD | Active holds USD | Required USD |
|---|---|---:|---:|---:|
| t6_thinking_r_s17 | not triggered | — | — | — |
| t6_thinking_l_s17 | not triggered | — | — | — |

## Default rate

Gains are R minus L in percentage points unless indicated. A two-seed decision requires both seeds. A zero conditional denominator is undefined.

| Contrast | 17 | 29 | Mean |
|---|---:|---:|---:|
| concise | -4.50 | -2.90 | -3.70 |
| long | -7.90 | -6.60 | -7.25 |
| thinking | +0.40 | +3.70 | +2.05 |
| concise P minus R | +2.90 | +5.50 | +4.20 |

| Prediction | Registered | Natural stop | Body only |
|---|---|---|---|
| T3-a | no | — | no |
| T3-b | yes | yes | — |
| T3-c | yes | — | yes |
| T3-d | no | — | no |
| T3-e | no | — | — |
| T3-f | yes | yes | — |
| T3-g | yes | — | — |
| T3-h | cancelled | — | — |

Under the registered rule, thinking L ended at a mean rate of 66.20%. The mean conditional R minus L difference was -1.27 pp.

Under the natural rule, thinking L ended at a mean rate of 66.30%. The mean conditional R minus L difference was -1.39 pp.

## Learning-rate comparison

The two rates were fixed before the comparisons. Test scores never select the rate.

| Solution and training seeds | 4.725e-4 | 1.575e-4 |
|---|---:|---:|
| Short rewrite, mean over 17 and 29 | -3.70 | -0.30 |
| Short rewrite, 17 | -4.50 | -2.20 |
| Short rewrite, 29 | -2.90 | +1.60 |
| Thinking, 17 | +0.40 | — |

| Prediction | Decision |
|---|---|
| T6-a | yes |
| T6-b | yes |
| T6-c | no |
| T6-d | not triggered |
| T6-e | not triggered |

The [step-64 check](../../amendment11_addendum11_t3_recovery_v1/service_check/ACCEPTANCE.json) passed its prespecified tolerance. The two training traces differed from update 2 onward. A fixed training seed does not guarantee identical losses on this service.

[Exact counts, contrasts, both stop definitions and all source revisions](ANALYSIS.json)
