# T1 · Qwen3.5-4B on MATH

**Pending independent review.** Each row uses 5,000 greedy evaluations at the registered learning rate. Conditional accuracy uses that row's normal terminations. Both seeds use the same 500 baseline questions.

| Answers | Arm | Seed | Correct | Accuracy | Normal | Normal rate | Accuracy when normal | MATH-500 correct |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [long](../../a11_9_t1_long_l_s17/RESULT.json) | L | 17 | 4395 | 87.90% | 4598 | 91.96% | 95.41% | 432 |
| [long](../../a11_9_t1_long_l_s29/RESULT.json) | L | 29 | 4438 | 88.76% | 4585 | 91.70% | 96.64% | 442 |
| [long](../../a11_9_t1_long_p_s17/RESULT.json) | P | 17 | 4287 | 85.74% | 4539 | 90.78% | 94.36% | 436 |
| [long](../../a11_9_t1_long_p_s29/RESULT.json) | P | 29 | 4295 | 85.90% | 4558 | 91.16% | 94.19% | 434 |
| [long](../../a11_9_t1_long_r_s17/RESULT.json) | R | 17 | 4026 | 80.52% | 4367 | 87.34% | 92.12% | 399 |
| [long](../../a11_9_t1_long_r_s29/RESULT.json) | R | 29 | 4093 | 81.86% | 4413 | 88.26% | 92.70% | 407 |
| [concise](../../a11_9_t1_concise_l_s17/RESULT.json) | L | 17 | 3677 | 73.54% | 4825 | 96.50% | 76.21% | 370 |
| [concise](../../a11_9_t1_concise_l_s29/RESULT.json) | L | 29 | 3726 | 74.52% | 4777 | 95.54% | 78.00% | 388 |
| [concise](../../a11_9_t1_concise_p_s17/RESULT.json) | P | 17 | 3567 | 71.34% | 4799 | 95.98% | 74.33% | 353 |
| [concise](../../a11_9_t1_concise_p_s29/RESULT.json) | P | 29 | 3517 | 70.34% | 4806 | 96.12% | 73.18% | 356 |
| [concise](../../a11_9_t1_concise_r_s17/RESULT.json) | R | 17 | 2953 | 59.06% | 4928 | 98.56% | 59.92% | 294 |
| [concise](../../a11_9_t1_concise_r_s29/RESULT.json) | R | 29 | 3059 | 61.18% | 4859 | 97.18% | 62.96% | 309 |

## Paired differences in percentage points

Within each question the two training seeds are averaged before 10,000 paired question resamples using PCG64 with seed 20261217. Intervals cover question sampling variability conditional on the observed seeds. A clear difference requires at least 3 points in magnitude, a 95% interval excluding zero and agreement in sign between seeds. Equivalence requires an interval strictly inside (−3, +3).

| Answers | Contrast | Seed 17 | Seed 29 | Mean [95% interval] | Classification |
|---|---|---:|---:|---:|---|
| long | L − R | +7.38 | +6.90 | +7.14 [+6.41, +7.88] | clear |
| long | P − L | -2.16 | -2.86 | -2.51 [-3.15, -1.88] | indeterminate |
| long | P − R | +5.22 | +4.04 | +4.63 [+3.90, +5.37] | clear |
| concise | L − R | +14.48 | +13.34 | +13.91 [+12.88, +14.91] | clear |
| concise | P − L | -2.20 | -4.18 | -3.19 [-4.12, -2.26] | clear |
| concise | P − R | +12.28 | +9.16 | +10.72 [+9.75, +11.70] | clear |

The concise minus long difference in L − R is +6.77 [+5.54, +7.97] percentage points.

## Paired MATH-500 comparison

The untuned checkpoint scored 409/500. Each comparison uses exactly those question IDs and the matching OMI2 prompt token sequences. The untuned responses are shared by both seed comparisons. The historical runner and the T1 runner have different source hashes. The [private prompt check receipt](PROMPT_CHECKS.json) binds all 6,000 comparisons to their raw file hashes.

| Answers | L − untuned | P − untuned | R − untuned |
|---|---:|---:|---:|
| long | +5.60 [+2.40, +8.80] | +5.20 [+2.00, +8.40] | -1.20 [-4.80, +2.50] |
| concise | -6.00 [-9.80, -2.30] | -10.90 [-14.80, -7.00] | -21.50 [-26.00, -17.20] |

## Registered predictions

T1-a and T1-e test the clear-difference criterion. T1-b tests a reduction in L − R of at least 5 percentage points. T1-c tests long P − L for equivalence. T1-d requires both long L and long P to exceed the untuned accuracy on MATH-500, averaging over the two training seeds.

T1-a met · T1-b met · T1-c unmet · T1-d met · T1-e met

The 12 T1 cells cost at most USD 58.854971320 at uncached token rates. The T0 construction cost is separate. T2 was cancelled. See the [analysis](ANALYSIS.json) for all counts and unrounded comparisons.

Reproduce offline with the following command.

~~~sh
python -B -m operations.p012.a11_addendum11_t1_analysis --verify
~~~
