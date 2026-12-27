# C1 results for Llama Instruct on MATH

The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)

| Task | Student | Trained snapshots | Untuned validation | No net gain |
|---|---|---:|---:|---|
| math | llama_instruct | 81 | 151/500 | False |

## Untuned prompt comparison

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

## Fixed learning rates and the untuned reference

At 3e-7, repeating the same questions for 16 epochs improved accuracy by 11.29 points over two epochs. At 1e-6, repetition reduced accuracy by 6.63 points. When L and R each used their own validation-selected rate, L led by 0.19 points [−0.47, +0.82]. The direction of the fixed-rate effect depends on the rate.

| Contrast | 3e-7 | 1e-6 | 3e-6 |
|---|---:|---:|---:|
| L − R | −11.29 [−12.30, −10.27] | +6.63 [+5.71, +7.52] | +6.81 [+6.00, +7.63] |
| P − R | −0.14 [−0.90, +0.64] | +9.71 [+8.83, +10.58] | +7.88 [+7.05, +8.72] |
| K8 − R | +0.08 [−0.65, +0.81] | +9.19 [+8.35, +10.00] | +6.51 [+5.72, +7.32] |

The following descriptive comparisons pair each selected model with the untuned response to the same question, using the M2 validation winner. The interval for each difference includes zero.

| Allocation | Difference from untuned, pp [95% interval] |
|---|---:|
| L | −0.20 [−1.27, +0.87] |
| P | +0.63 [−0.43, +1.69] |
| K8 | −0.19 [−1.24, +0.85] |
| R | −0.39 [−1.43, +0.65] |

Both tables use the three published draws and the paired question resampling procedure above. These additional contrasts leave the registered choices and prediction tests unchanged.

## Registered predictions and compute

C1-g and C1-h met their registered criteria.
C1-f missed the registered criterion.
Predictions that require both MATH students are assessed in the combined analysis.

This block used 16.2380 C1 GPU hours and 1.2945 Note 1 GPU hours, for 17.5325 GPU hours over 18.9998 instance hours. Cumulative totals at the block boundary were 37.9287 GPU hours and 41.2713 instance hours, including scoring and publication waits in the latter.

The [numerical report](ANALYSIS.json) was published at `b0bc3e006`. Independent review of the numerical analysis and the summary at `0395c3c9c` passed at `860ec9543`.
