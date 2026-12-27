# C1 results pending independent review

The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)

| Task | Student | Trained snapshots | Untuned validation | No net gain |
|---|---|---:|---:|---|
| math | llama_instruct | 81 | 151/500 | False |

## Llama Instruct on MATH

The “No net gain” flag uses validation with the fixed training prompt. Under the [separate M2 comparison](../../note1/rows/base_llama_instruct_math.json), the untuned model scored 151/500 with `omi2`, 245/500 with `li_release_math`, 287/500 with `custom`. The validation winner, `custom`, scored **1,576/5,000 (31.52%)** on the test set. M2 has no role in selecting trained models.

## Validation choices and greedy test accuracy

The three columns show learning rate, selected epoch and test accuracy. Each draw uses the same 5,000 test questions. R uses the final checkpoint. R\* selects both epoch and rate on validation. R@2 uses the second epoch at the rate chosen for the final R checkpoint.

| Allocation | 20261203 | 20261204 | 20261205 | Mean |
|---|---:|---:|---:|---:|
| L | 3e-6, 2, 31.18% | 3e-6, 2, 30.92% | 3e-6, 2, 31.86% | 31.32% |
| P | 3e-6, 2, 32.42% | 3e-6, 2, 32.54% | 1e-6, 2, 31.48% | 32.15% |
| K8 | 1e-6, 2, 31.40% | 1e-6, 2, 30.90% | 1e-6, 2, 31.68% | 31.33% |
| R | 3e-7, 16, 30.96% | 3e-7, 16, 30.74% | 3e-7, 16, 31.70% | 31.13% |
| R\* | 3e-7, 16, 30.96% | 3e-7, 16, 30.74% | 1e-6, 4, 31.38% | 31.03% |
| R@2 | 3e-7, 2, 24.40% | 3e-7, 2, 24.98% | 3e-7, 2, 25.16% | 24.85% |

## Paired differences

Each 95% interval uses 10,000 paired question resamples, averaging the three draws within each question. The three training draws share seed 17. Equivalence requires both limits strictly inside ±3 percentage points. A clear difference requires a consistent direction across draws, an absolute mean difference of at least 3 points and an interval excluding zero.

| Contrast | Difference, pp [95% interval] | Classification |
|---|---:|---|
| P − R | +1.01 [+0.29, +1.74] | equivalent |
| L − R | +0.19 [−0.47, +0.82] | equivalent |
| P − L | +0.83 [+0.12, +1.54] | equivalent |
| K8 − R | +0.19 [−0.50, +0.87] | equivalent |
| P − K8 | +0.82 [+0.14, +1.50] | equivalent |
| L − R\* | +0.29 [−0.35, +0.91] | equivalent |
| P − R\* | +1.12 [+0.41, +1.83] | equivalent |
| L − R@2 | +6.47 [+5.59, +7.38] | clear |

## Registered predictions and compute

C1-g and C1-h met their registered criteria.
C1-f missed the registered criterion.
Predictions that require both MATH students are assessed in the combined analysis.

This block used 16.2380 C1 GPU hours and 1.2945 Note 1 GPU hours, for 17.5325 GPU hours over 18.9998 instance hours. Cumulative totals at the block boundary were 37.9287 GPU hours and 41.2713 instance hours, including scoring and publication waits in the latter.

The [numerical report](ANALYSIS.json) was published at `b0bc3e006`. Independent review is pending.
