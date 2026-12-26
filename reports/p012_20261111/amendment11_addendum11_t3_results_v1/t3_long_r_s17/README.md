# t3_long_r_s17 · T3 results pending independent review

All 1,000 registered questions and seeds were scored. Conditional accuracy uses this cell's 868 finished responses. An empty denominator is undefined.

| Scoring | Correct | Accuracy | Extracted | Correct among finished | Accuracy among finished |
|---|---:|---:|---:|---:|---:|
| Full output | 741 | 74.10% | 867 | 741 | 85.37% |
| Body only | 741 | 74.10% | 867 | 741 | 85.37% |

Finish rate 86.80%. Mean returned length 3033.34 tokens. Uncached upper charge USD 5.7979592. The full-output score is primary. A normal finish requires both SDK stop and terminal token 200006.

[Request](REQUEST.json) · [Per-question records](OBSERVATIONS.jsonl) · [Receipt](RESULT.json) · [Program and replay](../../amendment11_addendum11_t3_execution_v1/README.md)

The [step trace](TRAINING.jsonl) covers all 1,024 optimizer updates. Final sampler weights are retained.

## Descriptive checks

The primary score uses the last boxed answer in the full output. The first-box check uses the same 1,000 stored answers, with missing or malformed first boxes counted as incorrect. It yields **740/1,000 (74.00%)**.

| Stop definition | Stopped | Rate | Correct among stopped | Accuracy among stopped |
|---|---:|---:|---:|---:|
| SDK stop and final token 200006 | 868 | 86.80% | 741 | 85.37% |
| Any SDK stop | 868 | 86.80% | 741 | 85.37% |

[Definitions](../../amendment11_addendum11_t3_descriptive_v1/README.md) · [Counts](../../amendment11_addendum11_t3_descriptive_v1/t3_long_r_s17/SUMMARY.json) · [Per-question flags](../../amendment11_addendum11_t3_descriptive_v1/t3_long_r_s17/FLAGS.jsonl) · [Common-set selection](../README.md)

These descriptive checks are pending independent review. They made no service requests and did not change the primary scores.
