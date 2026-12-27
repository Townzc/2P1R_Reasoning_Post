# Qwen3.5-4B with repeated short solutions

**Pending independent review.** The adaptive extension was proposed after the GSM8K comparison at 1.635e-5. The [original predictions](../../amendment11_addendum15_review_v1/PREDICTIONS.json) remain separate from the [extension predictions](../../amendment11_addendum16_review_v1/PREDICTIONS.json).

The optimizer, rank, data and scoring follow T8. Comparing loss on pass 16 with half the loss on pass 2 determines whether to add another R rate. Validation counts select a rate. Seed 29 uses that choice without reselection.

## Original four-rate R grid, seed 17

| Task | R loss at 1.635e-5 | R at 1.635e-5 | P at 1.635e-5 | R gain over 4.905e-5 | P minus R at 1.635e-5 |
|---|---:|---:|---:|---:|---:|
| GSM8K | 0.005194 | 1099/1319 (83.32%) | 1193/1319 (90.45%) | -1.29 [-3.49, +0.91] | +7.13 [+5.16, +9.10] |
| MATH | 0.085349 | 2769/5000 (55.38%) | 3280/5000 (65.60%) | -3.56 [-4.86, -2.20] | +10.22 [+8.90, +11.56] |

| Task | Original R winner | Selected P minus R | Selected L minus R |
|---|---:|---:|---:|
| GSM8K | 0.0001635 | +5.08 [+3.49, +6.67] | +2.65 [+0.91, +4.40] |
| MATH | 4.905e-05 | +7.90 [+6.62, +9.20] | +7.80 [+6.50, +9.10] |

An added R rate won validation. The original comparison for that task has only seed 17. T8-e and T8-f cannot be evaluated as two-seed predictions.

## Loss-based extension, seed 17

| Task | R rate | Pass 2 loss | Pass 16 loss | Below half | Validation correct of 500 | Test | Next rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| GSM8K | 1.635e-05 | 0.288587 | 0.005194 | True | 435 | 1099/1319 (83.32%) | 4.905e-06 |
| GSM8K | 4.905e-06 | 0.345646 | 0.226097 | False | 460 | 1186/1319 (89.92%) | stop |
| MATH | 1.635e-05 | 0.360237 | 0.085349 | True | 270 | 2769/5000 (55.38%) | 4.905e-06 |
| MATH | 4.905e-06 | 0.397322 | 0.325227 | False | 337 | 3312/5000 (66.24%) | stop |

| Task | R reference rate | Lowest R gain | Lowest R minus selected L |
|---|---:|---:|---:|
| GSM8K | 1.635e-05 | +6.60 [+4.70, +8.49] | -0.15 [-1.67, +1.36] |
| MATH | 4.905e-05 | +7.30 [+6.00, +8.62] | -0.50 [-1.58, +0.60] |

## Selected rates

| Task | Arm | Rate | Holdout correct of 500 | Seed 17 test | Seed 29 test | Pooled |
|---|---|---:|---:|---:|---:|---:|
| GSM8K | R | 4.905e-06 | 460 | 1186/1319 (89.92%) | 1180/1319 (89.46%) | 2366/2638 (89.69%) |
| GSM8K | P | 0.0001635 | 471 | 1220/1319 (92.49%) | 1200/1319 (90.98%) | 2420/2638 (91.74%) |
| GSM8K | L | 0.0001635 | 465 | 1188/1319 (90.07%) | 1175/1319 (89.08%) | 2363/2638 (89.58%) |
| MATH | R | 4.905e-06 | 337 | 3312/5000 (66.24%) | 3356/5000 (67.12%) | 6668/10000 (66.68%) |
| MATH | P | 4.905e-05 | 347 | 3342/5000 (66.84%) | 3350/5000 (67.00%) | 6692/10000 (66.92%) |
| MATH | L | 0.0001635 | 337 | 3337/5000 (66.74%) | 3375/5000 (67.50%) | 6712/10000 (67.12%) |

| Task | P minus R | L minus R | P minus L |
|---|---:|---:|---:|
| GSM8K | +2.05 [+0.80, +3.37] indeterminate | -0.11 [-1.40, +1.21] equivalent | +2.16 [+0.95, +3.41] indeterminate |
| MATH | +0.24 [-0.71, +1.15] equivalent | +0.44 [-0.44, +1.31] equivalent | -0.20 [-1.08, +0.68] equivalent |

Differences use percentage points. Paired 95% intervals resample questions 10,000 times after averaging within each question over available matched seeds. Only full two-seed comparisons receive classifications.

## Predictions

| Prediction | Met |
|---|---|
| T8-a | False |
| T8-b | False |
| T8-c | False |
| T8-d | False |
| T8-e | unavailable |
| T8-f | unavailable |
| T8-g | unavailable |
| T8-h | unavailable |
| X-a | True |
| X-b | True |
| X-c | True |
| X-d | True |
| X-e | True |
| X-f | True |
| X-g | True |

Long R was not executed. It requires a separate owner decision. T8-g and T8-h remain unavailable.

The summed-rate interpretation is limited to full fine-tuning. On MATH, the untuned zero-shot 4B model scored 409/500. Use that comparison only to assess how the training allocations differ. The untuned GSM8K results were 868/1,319 zero-shot and 1,216/1,319 four-shot. T7 was cancelled, so the comparison with more questions does not cover thinking traces.

T8 training and sampling cost USD 35.758800626, including USD 5.078148152 for interrupted work. The [numeric report](ANALYSIS.json) contains each validation panel, source hash, decision and interval.
