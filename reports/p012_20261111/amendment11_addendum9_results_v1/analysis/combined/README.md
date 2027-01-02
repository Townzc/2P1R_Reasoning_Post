# C1 · Combined results

**[Independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/REVIEW_C1_QWEN_MATH_AND_CLOSEOUT.md) passed.** The [verdict](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/VERDICT_C1_QWEN_MATH.json) covers the results at `091e729c6`.

The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)

| Task | Student | Trained snapshots | Untuned validation | No net gain |
|---|---|---:|---:|---|
| gsm8k | llama_instruct | 66 | 20/500 | False |
| gsm8k | qwen_instruct | 69 | 362/500 | False |
| math | llama_instruct | 81 | 151/500 | False |
| math | qwen_instruct | 72 | 307/500 | True |

**Prompt scope.** “No net gain: False” for Qwen Instruct on GSM8K refers only to the fixed training prompt (omi2). With the [prompt selected on validation](../../note1/rows/base_qwen_instruct_gsm8k.json), the untuned student answered **968/1319 (73.4%)** correctly on the test set. This descriptive comparison did not enter C1 selection.

The [closeout checks](../../CLOSEOUT.json) cover training runs, raw answers, published files, storage receipts and protected prior work.

## Accuracy after validation selection

L uses 512 questions with one solution each for two passes. P uses 4,096 questions with one solution each for two passes. K8 uses eight solutions for each of the same 512 questions for two passes. R repeats the L file for 16 passes. Each allocation uses its own validation-selected rate on each draw. The [initial loss checks](../../note1/FIRST_LOSSES.json) cover all 171 fits.

These are greedy test accuracies averaged over the three draws. Differences are in percentage points with paired 95% intervals. We averaged the three differences for each question before resampling questions 10,000 times. These intervals condition on the draws and training seed 17. The original GSM8K comparisons below precede the [two additional rates](../../../amendment11_addendum14_review_v1/README.md).

| Task and student | L | P | K8 | R | P − R | L − R |
|---|---:|---:|---:|---:|---:|---:|
| GSM8K · Llama Instruct | 51.23% | 55.77% | 54.18% | 46.85% | +8.92 [+7.23, +10.64] | +4.37 [+2.68, +6.09] |
| GSM8K · Qwen Instruct | 68.18% | 72.15% | 72.23% | 66.87% | +5.28 [+3.66, +6.92] | +1.31 [−0.23, +2.91] |
| MATH · Llama Instruct | 31.32% | 32.15% | 31.33% | 31.13% | +1.01 [+0.29, +1.74] | +0.19 [−0.47, +0.82] |
| MATH · Qwen Instruct | 45.92% | 45.54% | 45.05% | 45.86% | −0.32 [−1.15, +0.48] | +0.06 [−0.57, +0.69] |

## Frozen predictions

9 of 15 criteria were met. The following table uses the original C1 selection and thresholds. The [Note 1 measurements](../../note1/README.md) and later additional rates are separate.

| Outcome | Predictions |
|---|---|
| Met | C1-a, C1-b, C1-c, C1-g, C1-h, C1-j, C1-m, C1-n, C1-o |
| Missed | C1-d, C1-e, C1-f, C1-i, C1-k, C1-l |

Seven of the eight [additional MATH predictions](../../../amendment11_addendum14_results_v1/analysis/MATH_N.json) were met. N-c required P minus R at 1e-6 to reach 5 points on each of five draws. Qwen Instruct on draw 20261203 missed that cutoff at 4.96 points. These checks cover the MATH portion of Addendum 14. The GSM8K expansion has a separate review.

## Recorded hours

| Phase | GPU processes | Failed | GPU hours |
|---|---:|---:|---:|
| C1 | 472 | 3 | 51.8926 |
| Note 1 | 334 | 1 | 4.5140 |
| Total | 806 | 4 | 56.4066 |

The GPU ledger counts controls, retries and the transfer checks. The original failed control is excluded from analysis. The interrupted measurement on 27 December contributes its observed 0.4 seconds. Recorded instance time was 61.6263 hours through C1 closeout. This includes scoring and waiting for receipts. The first lease contributed 48.0606 hours, the December 29 session contributed 5.9988, and the current session contributed 7.5669. Additional boot periods without a usable connection are unmeasured. The [accounting file](HOURS.json) separates these clocks.

[Qwen GSM8K](../gsm8k_qwen_instruct/README.md) · [Llama GSM8K](../gsm8k_llama_instruct/README.md) · [Llama MATH](../math_llama_instruct/README.md) · [Qwen MATH](../math_qwen_instruct/README.md)
