# C1 · Qwen Instruct on MATH

**[Independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/REVIEW_C1_QWEN_MATH_AND_CLOSEOUT.md) passed.** The [verdict](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/VERDICT_C1_QWEN_MATH.json) covers the results at `091e729c6`.

The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)

| Task | Student | Trained snapshots | Untuned validation | No net gain |
|---|---|---:|---:|---|
| math | qwen_instruct | 72 | 307/500 | True |

## Untuned prompt comparison

The “No net gain” flag uses validation under the training prompt. In [M2](../../note1/rows/base_qwen_instruct_math.json), the untuned model scored 307/500 with `omi2`, 292/500 with `li_release_math`, 331/500 with `custom`. The selected prompt, `custom`, scored **2,725/5,000 (54.50%)** on the test set. These measurements had no role in selecting trained models.

Rule E applied on the first draw. The untuned validation count was 307/500 versus a maximum of 275/500 across the 12 final checkpoints. R therefore had no 1e-7 extension. The 1e-5 extensions for L, P and K8 were evaluated on all three draws.

## Validation choices and greedy test accuracy

Each cell lists the selected rate, epoch and greedy test accuracy. R uses the last epoch. R\* selects rate and epoch jointly on validation. R@2 uses epoch two at the rate selected for final R. Each draw has the same 5,000 test questions.

| Allocation | 20261203 | 20261204 | 20261205 | Mean |
|---|---:|---:|---:|---:|
| L | 3e-6, 2, 46.38% | 3e-6, 2, 45.36% | 3e-6, 2, 46.02% | 45.92% |
| P | 3e-6, 2, 44.70% | 3e-6, 2, 46.18% | 3e-6, 2, 45.74% | 45.54% |
| K8 | 3e-6, 2, 45.14% | 3e-6, 2, 45.44% | 3e-6, 2, 44.56% | 45.05% |
| R | 3e-7, 16, 46.30% | 3e-7, 16, 46.14% | 3e-7, 16, 45.14% | 45.86% |
| R\* | 1e-6, 8, 43.94% | 1e-6, 4, 45.76% | 1e-6, 4, 46.30% | 45.33% |
| R@2 | 3e-7, 2, 43.04% | 3e-7, 2, 44.50% | 3e-7, 2, 43.12% | 43.55% |

## Paired differences

Average each question’s differences over the three draws, then resample question IDs 10,000 times with PCG64 seed 20261217. Each 95% interval conditions on these training draws and seed 17. Equivalence requires both endpoints strictly inside ±3 percentage points. A clear difference requires a common direction across draws, an absolute difference of at least 3 points and an interval excluding zero.

| Contrast | Difference, pp [95% interval] | Classification |
|---|---:|---|
| P − R | −0.32 [−1.15, +0.48] | equivalent |
| L − R | +0.06 [−0.57, +0.69] | equivalent |
| P − L | −0.38 [−1.17, +0.41] | equivalent |
| K8 − R | −0.81 [−1.63, −0.02] | equivalent |
| P − K8 | +0.49 [−0.25, +1.23] | equivalent |
| L − R\* | +0.59 [−0.08, +1.25] | equivalent |
| P − R\* | +0.21 [−0.55, +0.96] | equivalent |
| L − R@2 | +2.37 [+1.46, +3.27] | indeterminate |

## Descriptive comparisons

The first column compares each final allocation with the untuned model under the validation-selected M2 prompt. The other columns hold the rate fixed for both arms and subtract R at that rate. Each entry is a percentage-point difference with its paired 95% interval.

| Allocation | Minus untuned (M2) | Minus R at 3e-7 | Minus R at 1e-6 | Minus R at 3e-6 |
|---|---:|---:|---:|---:|
| L | −8.58 [−9.68, −7.47] | −2.48 [−3.51, −1.48] | +5.59 [+4.63, +6.55] | +10.01 [+9.09, +10.93] |
| P | −8.96 [−10.07, −7.87] | −0.56 [−1.26, +0.13] | +6.21 [+5.31, +7.14] | +9.63 [+8.75, +10.50] |
| K8 | −9.45 [−10.54, −8.37] | −0.13 [−0.83, +0.55] | +6.52 [+5.65, +7.43] | +9.14 [+8.28, +9.97] |
| R | −8.64 [−9.76, −7.49] | — | — | — |

## Registered predictions

| Prediction | Criterion met |
|---|---|
| C1-i | No |
| C1-j | Yes |
| C1-k | No |
| C1-l | No |

The [combined analysis](../combined/README.md) resolves the predictions requiring multiple blocks.

## Compute for this block

Qwen Instruct on MATH used 17.1598 C1 GPU hours and 1.3180 Note 1 GPU hours. The total was 18.4778 GPU hours over 20.3551 recorded instance hours across the three leases. The [combined table](../combined/README.md) accounts for failed processes and the transfer checks.
