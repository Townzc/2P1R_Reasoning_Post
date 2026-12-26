# T3 results and selection of training questions

The [formal data](../amendment11_addendum11_t3_data_v1/README.md) and [execution program](../amendment11_addendum11_t3_execution_v1/README.md) were independently checked at 7c9ea42d3. Individual directories retain their submission-time labels. Independent decisions are recorded below. The untuned evaluation uses the same 1,000 test questions and generation settings as the fine-tuned students.

| Training set | Questions | Mean supervised tokens per short rewrite |
|---|---:|---:|
| Common questions in all three 512-question sets | 512 | 240.29 |
| Skipped among the first 699 candidates | 187 | 449.18 |

**Selection affects the population.** The common set favors easier questions. Admission required a correct, normally terminated thinking trace that fit within the 8,192-token training sequence limit. Long traces could therefore exclude a question. The difference in short-rewrite length is evidence of this selection. Length alone does not measure difficulty. All three solution types use the same 512 questions in the same order. The 4,096-question short-rewrite P arm also includes the 187 skipped questions. See the [ordered short-rewrite manifest](../amendment11_addendum11_t3_data_v1/concise_4096.jsonl). The table counts supervised student tokens, including the stop token.

Each cell reports full-output accuracy over all 1,000 questions and a body-only check. Conditional accuracy uses the responses that ended normally within that cell. The [registered sensitivity comparisons](../amendment11_addendum11_t3_scoring_v1/ANALYSIS.md) require both training seeds.

## Reviewed seed 17 results and untuned baseline

The full-output last box is primary. The [descriptive checks](../amendment11_addendum11_t3_descriptive_v1/README.md) count any SDK stop as a natural stop and score the first boxed expression on the same 1,000 responses. The baseline has no training seed.

| Model or solution | Last box | Body only | Registered finish | Natural stop | First box | Review |
|---|---:|---:|---:|---:|---:|---|
| [Untuned](t3_untuned/README.md) | 35.0% | 0.0% | 0.0% | 31.2% | 38.0% | 8a32ae916 |
| [Concise L](t3_concise_l_s17/README.md) | 69.5% | 69.5% | 96.2% | 96.2% | 69.5% | 924f9aec6 |
| [Concise R](t3_concise_r_s17/README.md) | 65.0% | 65.0% | 97.0% | 97.0% | 65.0% | 1fd128390 |
| [Long L](t3_long_l_s17/README.md) | 82.0% | 82.0% | 90.3% | 90.4% | 82.1% | a5c95fdd2 |
| [Long R](t3_long_r_s17/README.md) | 74.1% | 74.1% | 86.8% | 86.8% | 74.0% | 6b7bbf8a4 |
| [Thinking L](t3_thinking_l_s17/README.md) | 69.1% | 64.3% | 65.6% | 65.7% | 5.4% | 568a37c94 |

### What changed with repetition at seed 17

The first six results passed review at 6b7bbf8a4. The L and R students trained on the same 512 questions for two and sixteen epochs, respectively. The comparison below uses the same 1,000 test questions for every cell.

| Solution | Correct only with L | Correct only with R | R − L, percentage points [95% interval] | Correct among registered finishes, L → R |
|---|---:|---:|---:|---:|
| Short rewrite | 133 | 88 | −4.5 [−7.5, −1.6] | 695/962 → 650/970 |
| Long solution | 125 | 46 | −7.9 [−10.4, −5.5] | 820/903 → 741/868 |

**Both solution types lost accuracy with repetition.** The long-solution change minus the short-rewrite change was −3.4 points [−7.2, +0.5]. This interval includes zero. The seed 17 results on Inkling give no clear ordering of the two losses. The [Qwen3.5-4B comparison](../amendment11_addendum11_results_v1/analysis/T1/README.md) used a different student and evaluation protocol.

The intervals are descriptive. For each question, subtract the L correctness flag from the R flag. For the difference between solution types, subtract the short-rewrite change from the long-solution change on that question. Resample 1,000 question indices with replacement 10,000 times in evaluation order using NumPy PCG64 seeded with 20261217. The interval uses the 2.5th and 97.5th percentiles of the resampled means. These intervals measure question variation at one training seed. Conditional accuracies use each cell’s own set of registered finishes. The registered two-seed comparisons of repetition use both R runs for each solution type.

For the untuned student, a 0% registered finish rate means no response ended with token 200006. All 312 natural stops ended with token 199999. The response format yielded no scored body-only answers.

For thinking L, **343 of 1,000** answers reached the 16,384-token limit. The model answered 644 of the 656 registered finishes correctly. The [first-box audit](../amendment11_addendum11_t3_descriptive_v1/t3_thinking_l_s17/README.md) found 760 empty first boxes, all before the first content marker or in responses without one. The first-box diagnostic therefore reflects formatting as well as solution quality. T3-b and T3-f require both training seeds.

## Seed 29 and the two-seed stopping check

The [short-rewrite learning-rate comparison](../amendment11_addendum12_results_v1/README.md) and these two default-rate L runs passed review at 0a6792a13.

| Solution, seed 29 | Last box | Body only | Registered finish | Natural stop | First box |
|---|---:|---:|---:|---:|---:|
| [Concise L](t3_concise_l_s29/README.md) | 66.5% | 66.5% | 97.8% | 97.8% | 66.5% |
| [Thinking L](t3_thinking_l_s29/README.md) | 68.6% | 65.5% | 66.8% | 66.9% | 6.6% |

**T3-b held under both stopping definitions.** Thinking L had 66.2% registered finishes across the two seeds (656 and 668 out of 1,000). Counting every SDK stop gives 66.3% (657 and 669). Both means fall below the registered 70% threshold. The [paired stopping analysis](../amendment11_addendum11_t3_descriptive_v1/README.md) also requires the corresponding R outputs for T3-f.

### Short rewrites across both seeds

**T3-c held.** At the default learning rate, L averaged 68.0% and R averaged 64.3%. The R − L differences were −4.5 points at seed 17 and −2.9 at [seed 29](t3_concise_r_s29/README.md). Their mean was −3.70 points [−5.85, −1.55], meeting the registered criterion of at most −3 points. The interval resamples questions after averaging the two changes within each question. This comparison passed review at c0ce9a5db.

## Thinking traces and repetition

The two R runs and the two-seed decisions passed independent review at db4974c63. All columns below use the same 1,000 questions per row. The last box in the full answer determines the registered score.

| Allocation | Last box | Body only | First box | Registered finish | Natural stop |
|---|---:|---:|---:|---:|---:|
| [L, seed 17](t3_thinking_l_s17/README.md) | 69.1% | 64.3% | 5.4% | 65.6% | 65.7% |
| [R, seed 17](t3_thinking_r_s17/README.md) | 69.5% | 65.6% | 12.1% | 68.2% | 69.0% |
| [L, seed 29](t3_thinking_l_s29/README.md) | 68.6% | 65.5% | 6.6% | 66.8% | 66.9% |
| [R, seed 29](t3_thinking_r_s29/README.md) | 72.3% | 69.7% | 10.3% | 71.8% | 71.9% |

The thinking-trace R − L changes were +0.4 and +3.7 percentage points at seeds 17 and 29. Their mean was **+2.05 points** [0.00, +4.10]. The two-seed mean for short rewrites was −3.70 points. The difference between these changes was +5.75 points [+2.75, +8.80]. The intervals use the same paired question resampling as the two-seed short-rewrite comparison.

Neither the +3 point threshold for the thinking-trace change (T3-a) nor the +8 point threshold for its difference from the short-rewrite change (T3-d) was reached. Body-only scoring yielded +2.75 and +6.45 points respectively, leaving these decisions and T3-c unchanged.

Conditional on each cell’s own registered finishes, the mean R − L change was −1.27 points. Counting every natural stop gave −1.39 points. Both met T3-f (at most +3 points). Repetition increased the registered finish rate by 3.80 points [1.60, 6.00] and the natural stop rate by 4.15 points [1.95, 6.35]. These conditional means compare different subsets of questions. The [T6 execution condition](../amendment11_addendum12_results_v1/README.md#conditional-thinking-runs) uses seed 17 alone.

At the default rate, the difference in repetition gains between thinking traces and short rewrites was positive for each seed (+4.9 and +6.6 points). The pooled interval for thinking traces alone reaches zero, so these results leave the direction of the thinking-trace effect unresolved. The [lower learning rate](../amendment11_addendum12_results_v1/README.md#repetition-at-both-learning-rates) also reduced the loss on short rewrites.

## Long solutions and the larger short-rewrite set

Positions 18–20 and T3-g passed independent review at 10847bf74. The seed 29 long-solution R result and the [complete T3 analysis](../amendment11_addendum12_results_v1/t3_analysis/README.md) passed review at 85f378548. All applicable decisions stayed the same under the registered sensitivity checks. The analysis files retain their submission-time labels. Each row uses the same 1,000 test questions.

| Allocation | Last box | Body only | First box | Registered finish | Natural stop |
|---|---:|---:|---:|---:|---:|
| [Short rewrite P, seed 17](t3_concise_p_s17/README.md) | 67.9% | 67.9% | 67.9% | 98.7% | 98.7% |
| [Short rewrite P, seed 29](t3_concise_p_s29/README.md) | 69.1% | 69.1% | 69.1% | 98.0% | 98.0% |
| [Long solution L, seed 29](t3_long_l_s29/README.md) | 81.8% | 81.8% | 81.8% | 90.2% | 90.4% |
| [Long solution R, seed 29](t3_long_r_s29/README.md) | 75.2% | 75.2% | 75.2% | 89.7% | 89.7% |

| Contrast at 4.725e-4 | Seed 17 | Seed 29 | Mean, percentage points [95% interval] |
|---|---:|---:|---:|
| Short rewrite, R − L | −4.50 | −2.90 | −3.70 [−5.85, −1.55] |
| Long solution, R − L | −7.90 | −6.60 | −7.25 [−9.10, −5.45] |
| Thinking trace, R − L | +0.40 | +3.70 | +2.05 [0.00, +4.10] |
| Short rewrite, P − R | +2.90 | +5.50 | +4.20 [+2.00, +6.35] |

**Long solutions.** L averaged 81.90% and R averaged 74.65%. Their R − L change of −7.25 points fell outside the inclusive range from −3.70 to +2.05 points defined by the short-rewrite and thinking-trace changes (T3-e).

**More distinct short rewrites.** P averaged 68.50% across seeds, compared with 64.30% for R. The P − R difference of +4.20 percentage points met the three-point threshold (T3-g). In an additional descriptive comparison, P − L was +0.50 points [−1.70, +2.65]. This interval includes zero. Most of the P − R gap at the default rate came from R’s 3.70-point drop relative to L. The [lower-rate runs](../amendment11_addendum12_results_v1/README.md#repetition-at-both-learning-rates) compared L and R only.

P and R each used 1,024 updates and 8,192 example presentations. P used 4,096 questions twice and R used 512 questions sixteen times. P included the 187 questions omitted from the common set. Its training sequences contained 3,416,686 tokens per run, 28.4% more than R’s 2,660,560. The comparison matches updates and example counts. It also changes the question mix and token count.

The intervals resample questions after averaging the two paired correctness differences for each question. Each contrast uses 10,000 draws of 1,000 indices with replacement in evaluation order, NumPy PCG64 seed 20261217 and the 2.5th and 97.5th percentiles. They describe question variation for these two training seeds. The registered decisions use the observed means. T3-h was cancelled.

## Execution checks

The [step-64 study](../amendment11_addendum11_t3_recovery_v1/service_check/README.md) passed its prespecified tolerance, confirmed at 924f9aec6. Identical batches and training seeds produced different losses from the second update. The [continuation packet](../amendment11_addendum12_review_v2/README.md) was accepted at a5c95fdd2.

The [final four T3 requests](../amendment11_addendum12_results_v1/README.md#execution-order) used full reservations under the original USD 280 ceiling. The [alternative Note 2 rules](../amendment11_addendum12_review_v3/README.md) passed review at 1fd128390 and remained inactive.
