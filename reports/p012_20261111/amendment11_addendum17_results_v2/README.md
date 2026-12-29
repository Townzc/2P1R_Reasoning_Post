# Qwen3.5-4B on GSM8K · two training draws

**The two draws together meet the three-point equivalence criterion. The second draw alone leaves equivalence unresolved.** The [independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/33c3a43cd639504b09eed56998895601bebee087/audit/claude/20261229g/REVIEW_A17_V2_RESULTS.md) accepted both runs and the paired analysis. The reviewer checked the logs for all 1,152 updates, recounted 2,638 test outcomes and independently reproduced the three confidence intervals.

| Training draw | L, 2 passes | R, 16 passes | L − R (points) | Paired 95% interval | Within ±3 points? |
|---|---:|---:|---:|---:|---|
| First, seeds 17 and 29 | 89.58% | 89.69% | -0.11 | [-1.40, +1.21] | Yes |
| Second, seed 17 | 91.28% | 89.23% | +2.05 | [+0.45, +3.64] | Unresolved |
| Equal draw weights | 90.43% | 89.46% | +0.97 | [-0.11, +2.05] | Yes |

On the second draw, [L](a11_17_t8_4b_gsm8k_l_d20261203_s17/RESULT.json) answered 1,204 of 1,319 questions correctly and [R](a11_17_t8_4b_gsm8k_r_d20261203_s17/RESULT.json) answered 1,177. L alone got 72 right and R alone got 45 right. The interval excludes zero in favor of L. Its upper bound exceeds three points, so the second draw fails the prespecified equivalence test.

## What changed between draws

Both arms used the same 512 questions within each draw. The [second draw](../amendment11_addendum17_review_v2/DATA.json) shared 30 questions with the first. We carried forward the learning rates selected on the [first draw](../amendment11_addendum15_results_v1/analysis/README.md), 1.635e-4 for L and 4.905e-6 for R. We did no further rate selection. For context, at the common default rate on the **first draw with seed 17 only**, [L](../tinker_lora_qwen3_5_4b_gsm8k_l_s17_v1/RESULTS.json) led [R](../tinker_lora_qwen3_5_4b_gsm8k_r_s17_v1/RESULTS.json) by 16.68 points (1,175 versus 955 correct).

We resampled the same 1,319 test questions in pairs 10,000 times using seed 20261217. For each question, we averaged the two seeds on the first draw, then gave each draw half the weight. The intervals describe test-question uncertainty conditional on these training draws and seeds.

## Predictions and records

R's loss per supervised token on the second draw was 0.3499 on pass 2 and 0.2347 on pass 16. The ratio of 0.6707 exceeded the 0.5 threshold (D-a), yet R still trailed L by 2.05 points. The absolute point estimate met D-b. The interval failed F-e. The [interrupted MATH run](../amendment11_addendum17_results_v1/diagnostics/MATH_R_PREFIX.md) stopped at update 862 without a test result. The remaining MATH and 9B predictions have no outcome.

[Registration](../amendment11_addendum17_review_v2/README.md) · [Paired statistics and hashes](analysis/ANALYSIS.json) · [Review record](REVIEW_STATUS.json) · [Verdict](https://github.com/Townzc/2P1R_Reasoning_Post/blob/33c3a43cd639504b09eed56998895601bebee087/audit/claude/20261229g/VERDICT_A17_V2_RESULTS.json)

The [original analysis](analysis/README.md) preserves its submission-time review label for exact replay. The verdict above records its subsequent acceptance.
