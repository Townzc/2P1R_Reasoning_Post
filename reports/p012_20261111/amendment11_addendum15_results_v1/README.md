# T8 · Qwen3.5-4B on MATH and GSM8K

[Estimates and decisions](analysis/README.md) · [Numerical results](analysis/ANALYSIS.json) · [Original registration](../amendment11_addendum15_review_v1/README.md) · [Extension and recovery rules](../amendment11_addendum16_review_v1/README.md)

**Pending independent review.** With Qwen3.5-4B LoRA, the validation set selected 4.905e-6 for the repeated examples on both tasks, about one hundredth of the default rate. The original grid stopped at 1.635e-5. At that boundary, the larger set of questions led by 7.13 points on GSM8K and 10.22 on MATH at the same rate. Extending the grid changed the comparison.

## Two-seed results

L trains on 512 questions for two passes. R trains on the same 512 questions for 16 passes. P trains on 4,096 questions for two passes. R and P each see 8,192 examples. All three use short solutions.

| Task | L | R | P | L minus R, 95% interval | P minus R, 95% interval |
|---|---:|---:|---:|---:|---:|
| GSM8K | 89.58% | 89.69% | 91.74% | −0.11 [−1.40, +1.21] | +2.05 [+0.80, +3.37] |
| MATH | 67.12% | 66.68% | 66.92% | +0.44 [−0.44, +1.31] | +0.24 [−0.71, +1.15] |

Differences are in percentage points. After averaging the paired differences across seeds 17 and 29 for each question, we resampled questions 10,000 times. Both L minus R intervals lie inside the prespecified ±3-point equivalence margin. On GSM8K, P leads R by 2.05 points. That meets the X-f criterion on the point estimate, but the interval extends to 3.37 points, leaving equivalence unresolved. On MATH the full P minus R interval is inside the margin.

All seven follow-up predictions were met. The original T8-a through T8-d failed. The newly added R rate won on both tasks, so the original four-rate comparison has only seed 17 and T8-e and T8-f have no paired two-seed decision. We did not run long-solution R. T8-g and T8-h remain unevaluated.

## Execution records

The loss-based extension was registered after the first GSM8K results. Each task could add a second rate only if the target-token-weighted loss on pass 16 fell below half its value on pass 2 at 4.905e-6. Seed 17 holdout counts determined the learning rates for seed 29. Ties favored the lower rate. Each seed 29 run used test questions only.

| Phase | Task | Arm | Seed | Initial rate | Holdout correct | Test correct | Completed USD | Discarded USD |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Original | GSM8K | [R](a11_15_t8_4b_gsm8k_r_low_s17/RESULT.json) | 17 | 1.635e-05 | 435/500 | 1,099/1,319 | 1.6533 | 0.0000 |
| Original | MATH | [R](a11_15_t8_4b_math_r_low_s17/RESULT.json) | 17 | 1.635e-05 | 270/500 | 2,769/5,000 | 3.7828 | 2.4965 |
| Original | GSM8K | [P](a11_15_t8_4b_gsm8k_p_low_s17/RESULT.json) | 17 | 1.635e-05 | 468/500 | 1,193/1,319 | 1.6984 | 0.0000 |
| Original | MATH | [P](a11_15_t8_4b_math_p_low_s17/RESULT.json) | 17 | 1.635e-05 | 338/500 | 3,280/5,000 | 4.3080 | 2.5817 |
| Extension | GSM8K | [R](a11_16_t8_4b_gsm8k_r_lr4905em9_s17/RESULT.json) | 17 | 4.905e-06 | 460/500 | 1,186/1,319 | 1.6528 | 0.0000 |
| Extension | MATH | [R](a11_16_t8_4b_math_r_lr4905em9_s17/RESULT.json) | 17 | 4.905e-06 | 337/500 | 3,312/5,000 | 4.1654 | 0.0000 |
| Extension | GSM8K | R | 17 | 1.635e-06 | — | Did not trigger | — | — |
| Extension | MATH | R | 17 | 1.635e-06 | — | Did not trigger | — | — |
| Confirmation | MATH | [R](a11_15_t8_4b_math_r_selected_s29/RESULT.json) | 29 | 4.905e-06 | — | 3,356/5,000 | 3.9700 | 0.0000 |
| Confirmation | MATH | [P](a11_15_t8_4b_math_p_selected_s29/RESULT.json) | 29 | 4.905e-05 | — | 3,350/5,000 | 4.0891 | 0.0000 |
| Confirmation | MATH | [L](a11_15_t8_4b_math_l_selected_s29/RESULT.json) | 29 | 0.0001635 | — | 3,375/5,000 | 1.7844 | 0.0000 |
| Confirmation | GSM8K | [R](a11_15_t8_4b_gsm8k_r_selected_s29/RESULT.json) | 29 | 4.905e-06 | — | 1,180/1,319 | 1.6153 | 0.0000 |
| Confirmation | GSM8K | [P](a11_15_t8_4b_gsm8k_p_selected_s29/RESULT.json) | 29 | 0.0001635 | — | 1,200/1,319 | 1.6487 | 0.0000 |
| Confirmation | GSM8K | [L](a11_15_t8_4b_gsm8k_l_selected_s29/RESULT.json) | 29 | 0.0001635 | — | 1,175/1,319 | 0.3124 | 0.0000 |

At uncached token prices the T8 runs cost at most USD 35.7588, including USD 5.0781 for discarded work. Storage is billed separately. Totals use the unrounded data in the receipts.

## Untuned comparisons

On GSM8K, the untuned model answered 868 of 1,319 questions correctly with zero examples (65.8%) and 1,216 with four examples (92.2%). The [prompt audit](../tinker_lora_qwen3_5_4b_gsm8k_pre_baseline0_v1/INTERPRETATION.json) counted 543 answer-only outputs with zero examples. The comparison depends on the prompt.

The untuned MATH references used a 500-question subset. The model answered 409 questions correctly with zero examples (81.8%) and 442 with four (88.4%). T8 used 5,000 MATH test questions. Compare training allocations on the common T8 test set. [Reference counts and source digests](BASELINES.json) document both denominators.
