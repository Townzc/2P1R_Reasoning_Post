# t3_untuned · T3 untuned baseline

Under our prompt format and registered last-box scoring rule, the untuned student answered **350 of 1,000 questions correctly (35.0%)**. The primary counts were independently verified at 8a32ae916.

| Scoring | Correct | Accuracy | Extracted | Correct among finished | Accuracy among finished |
|---|---:|---:|---:|---:|---:|
| Full output | 350 | 35.00% | 576 | 0 | undefined |
| Body only | 0 | 0.00% | 0 | 0 | undefined |

Finish rate 0.00%. Mean returned length 12306.73 tokens. Uncached upper charge USD 6.1708887. The full-output score is primary. A normal finish requires both SDK stop and terminal token 200006.

[Request](REQUEST.json) · [Per-question records](OBSERVATIONS.jsonl) · [Receipt](RESULT.json) · [Program and replay](../../amendment11_addendum11_t3_execution_v1/README.md)

## Descriptive checks

The primary score uses the last boxed answer in the full output. The first-box check uses the same 1,000 stored answers, with missing or malformed first boxes counted as incorrect. It yields **380/1,000 (38.00%)**.

| Stop definition | Stopped | Rate | Correct among stopped | Accuracy among stopped |
|---|---:|---:|---:|---:|
| SDK stop and final token 200006 | 0 | 0.00% | 0 | undefined |
| Any SDK stop | 312 | 31.20% | 187 | 59.94% |

**The registered 0% finish rate means no response ended with token 200006.** The SDK reported a natural stop for 312 answers. All 312 ended with token 199999, the end-of-text marker. The other 688 responses reached the 16,384-token cap. With no registered finishes, accuracy conditional on a registered finish is undefined.

| Final token ID among SDK stops | Responses |
|---|---:|
| 199999 | 312 |

[Definitions](../../amendment11_addendum11_t3_descriptive_v1/README.md) · [Counts](../../amendment11_addendum11_t3_descriptive_v1/t3_untuned/SUMMARY.json) · [Per-question flags](../../amendment11_addendum11_t3_descriptive_v1/t3_untuned/FLAGS.jsonl) · [Common-set selection](../README.md)

These descriptive checks are pending independent review. They made no service requests and did not change the primary scores.
