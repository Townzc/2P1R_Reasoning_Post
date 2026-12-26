# t3_long_l_s29 · pending independent review

The registered primary score uses the last boxed answer in the complete output. All 1,000 questions count. Conditional accuracy uses this cell's 902 responses that stopped with token 200006. An empty conditional denominator is undefined.

| Scope | Correct | Accuracy | Boxed answer | Correct among finished | Accuracy among finished |
|---|---:|---:|---:|---:|---:|
| Full output | 818 | 81.80% | 897 | 818 | 90.69% |
| Body only | 818 | 81.80% | 897 | 818 | 90.69% |

The registered finish rate was 90.20%. Mean output length was 2720.97 tokens. The initial learning rate was 0.0004725. Only the final adapter was evaluated. The [common-set selection](../../amendment11_addendum11_t3_results_v1/README.md) favors easier questions because long traces can exceed the training limit.

This job had 0 infrastructure recoveries. Its regular uncached upper charge was USD 1.9109807, plus USD 0 for discarded work. The combined amount was USD 1.9109807. The [recovery log](RECOVERY.json) and [training trace](TRAINING.jsonl) reproduce all counted positions.

[Request](REQUEST.json) · [Admission conditions](GATE.json) · [Observations](OBSERVATIONS.jsonl) · [Receipt](RESULT.json) · [Code and replay](../../amendment11_addendum12_review_v2/README.md)

## Descriptive checks

The primary score uses the last boxed answer in the full output. The first-box check uses the same 1,000 stored answers, with missing or malformed first boxes counted as incorrect. It yields **818/1,000 (81.80%)**.

| Stop definition | Stopped | Rate | Correct among stopped | Accuracy among stopped |
|---|---:|---:|---:|---:|
| SDK stop and final token 200006 | 902 | 90.20% | 818 | 90.69% |
| Any SDK stop | 904 | 90.40% | 818 | 90.49% |

[Definitions](../../amendment11_addendum11_t3_descriptive_v1/README.md) · [Counts](../../amendment11_addendum11_t3_descriptive_v1/t3_long_l_s29/SUMMARY.json) · [Per-question flags](../../amendment11_addendum11_t3_descriptive_v1/t3_long_l_s29/FLAGS.jsonl) · [Common-set selection](../README.md)

These descriptive checks are pending independent review. They made no service requests and did not change the primary scores.
