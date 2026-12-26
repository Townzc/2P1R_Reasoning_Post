# t3_long_r_s29 · pending independent review

The registered primary score uses the last boxed answer in the complete output. All 1,000 questions count. Conditional accuracy uses this cell's 897 responses that stopped with token 200006. An empty conditional denominator is undefined.

| Scope | Correct | Accuracy | Boxed answer | Correct among finished | Accuracy among finished |
|---|---:|---:|---:|---:|---:|
| Full output | 752 | 75.20% | 892 | 752 | 83.84% |
| Body only | 752 | 75.20% | 892 | 752 | 83.84% |

The registered finish rate was 89.70%. Mean output length was 2688.91 tokens. The initial learning rate was 0.0004725. Only the final adapter was evaluated. The [common-set selection](../../amendment11_addendum11_t3_results_v1/README.md) favors easier questions because long traces can exceed the training limit.

This job had 0 infrastructure recoveries. Its regular uncached upper charge was USD 5.6257437, plus USD 0 for discarded work. The combined amount was USD 5.6257437. The [recovery log](RECOVERY.json) and [training trace](TRAINING.jsonl) reproduce all counted positions.

[Request](REQUEST.json) · [Admission conditions](GATE.json) · [Observations](OBSERVATIONS.jsonl) · [Receipt](RESULT.json) · [Code and replay](../../amendment11_addendum12_review_v2/README.md)

## Descriptive checks

The primary score uses the last boxed answer in the full output. The first-box check uses the same 1,000 stored answers, with missing or malformed first boxes counted as incorrect. It yields **752/1,000 (75.20%)**.

| Stop definition | Stopped | Rate | Correct among stopped | Accuracy among stopped |
|---|---:|---:|---:|---:|
| SDK stop and final token 200006 | 897 | 89.70% | 752 | 83.84% |
| Any SDK stop | 897 | 89.70% | 752 | 83.84% |

[Definitions](../../amendment11_addendum11_t3_descriptive_v1/README.md) · [Counts](../../amendment11_addendum11_t3_descriptive_v1/t3_long_r_s29/SUMMARY.json) · [Per-question flags](../../amendment11_addendum11_t3_descriptive_v1/t3_long_r_s29/FLAGS.jsonl) · [Common-set selection](../README.md)

These descriptive checks are pending independent review. They made no service requests and did not change the primary scores.
