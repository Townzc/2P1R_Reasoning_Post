# Addendum 12 · Inkling learning-rate comparison

The [default-rate runs](../amendment11_addendum11_t3_results_v1/README.md) and the lower-rate T6 runs use the same 512 training questions within each solution type. Each fit uses seed 17 or 29. L trains for two epochs and R for sixteen. Every evaluation samples one answer per test question. The primary score uses the last boxed answer in the full output.

## Reviewed two-epoch results

The four new L runs passed independent review at 0a6792a13. Earlier decisions cover the seed 17 defaults. Each cell keeps its original submission label.

| Solution | Initial learning rate | Seed 17 | Seed 29 | Mean accuracy |
|---|---:|---:|---:|---:|
| Short rewrite | 4.725e-4 | [695/1,000](../amendment11_addendum11_t3_results_v1/t3_concise_l_s17/README.md) | [665/1,000](../amendment11_addendum11_t3_results_v1/t3_concise_l_s29/README.md) | 68.00% |
| Short rewrite | 1.575e-4 | [694/1,000](t6_concise_l_s17/README.md) | [684/1,000](t6_concise_l_s29/README.md) | 68.90% |
| Thinking trace | 4.725e-4 | [691/1,000](../amendment11_addendum11_t3_results_v1/t3_thinking_l_s17/README.md) | [686/1,000](../amendment11_addendum11_t3_results_v1/t3_thinking_l_s29/README.md) | 68.85% |

The two short-rewrite means differ by 0.9 percentage points. These scores describe the two-epoch reference for the registered **R − L** comparisons. Both learning rates remain in the analysis. The [predictions](../amendment11_addendum12_review_v3/PREDICTIONS.json) specify which comparisons require both seeds.

## Repetition at both learning rates

The lower-rate R run at seed 17 passed review at c0ce9a5db. The seed 29 run, T6-a through T6-c and the decision on the conditional pair passed review at db4974c63. Counts in each pair follow seed order 17 / 29. Each run covers 1,000 questions.

| Initial rate | L correct | R correct | Mean L | Mean R | R − L by seed (pp) | Mean R − L (pp) [95% interval] |
|---|---:|---:|---:|---:|---:|---:|
| 4.725e-4 | [695](../amendment11_addendum11_t3_results_v1/t3_concise_l_s17/README.md) / [665](../amendment11_addendum11_t3_results_v1/t3_concise_l_s29/README.md) | [650](../amendment11_addendum11_t3_results_v1/t3_concise_r_s17/README.md) / [636](../amendment11_addendum11_t3_results_v1/t3_concise_r_s29/README.md) | 68.00% | 64.30% | −4.50 / −2.90 | −3.70 [−5.85, −1.55] |
| 1.575e-4 | [694](t6_concise_l_s17/README.md) / [684](t6_concise_l_s29/README.md) | [672](t6_concise_r_s17/README.md) / [700](t6_concise_r_s29/README.md) | 68.90% | 68.60% | −2.20 / +1.60 | −0.30 [−2.30, +1.70] |

The mean accuracy change from two to sixteen epochs rose by **3.40 percentage points** [0.65, 6.25] at the lower rate. At that rate the two seeds gave opposite signs, and the interval for the mean change of −0.30 points includes zero. T6-a tests the sign of the observed mean.

| Prediction | Criterion | Observed (pp) | Result |
|---|---|---:|---|
| T6-a | Lower-rate gain < 0 | −0.30 | Met |
| T6-b | Lower-rate gain minus default-rate gain ≥ 3 | +3.40 | Met |
| T6-c | Lower-rate gain ≤ −3 | −0.30 | Missed |

The intervals describe variation over questions for these two training seeds. For each question, average the R − L correctness differences across seeds. For the change between rates, subtract the default-rate average from the lower-rate average on the same question. Draw 10,000 samples of 1,000 questions with replacement in evaluation order using NumPy PCG64 with seed 20261217. Report the 2.5th and 97.5th percentiles of the resampled means. The registered thresholds apply to the observed means.

## Conditional thinking runs

**Positions 16 and 17 were not triggered.** The registered comparison uses only seed 17 at the default learning rate. Thinking traces gained 4 correct answers (695 − 691) and short rewrites lost 45 (650 − 695). The absolute gap was 49 out of 1,000, or **4.9 percentage points**. The inclusive threshold was 50 answers. No T6 thinking request was issued, and predictions T6-d and T6-e are inapplicable. The two-seed mean has no role in this condition.

[Thinking L](../amendment11_addendum11_t3_results_v1/t3_thinking_l_s17/RESULT.json) · [Thinking R](../amendment11_addendum11_t3_results_v1/t3_thinking_r_s17/RESULT.json) · [Short L](../amendment11_addendum11_t3_results_v1/t3_concise_l_s17/RESULT.json) · [Short R](../amendment11_addendum11_t3_results_v1/t3_concise_r_s17/RESULT.json) · [Eligibility code](../../../operations/p012/a11_addendum12_plan.py)

## Completed comparisons

The [joint T3 and T6 analysis](analysis/README.md) covers the untuned baseline, 14 default-rate fits and four lower-rate fits. The [T3 analysis](t3_analysis/README.md) reports both stop definitions and the body-only sensitivity check. The [comparison by solution type](../amendment11_addendum11_t3_results_v1/README.md#long-solutions-and-the-larger-short-rewrite-set) reports the paired intervals. Positions 18–20 passed independent review at 10847bf74. **Position 21 and both analyses passed independent review at 85f378548.** The review reproduced the counts and recorded charges for all 19 cells at 3d450bac8. All prediction decisions agreed. The analysis files retain their submission-time labels. The review used public per-question records. Provider billing and private response text were outside its scope.

Positions 18–21 used USD 13.4960103 at uncached rates. All 19 formal cells together used USD 122.3044168 on that basis. These figures include any interrupted work recorded in the cell receipts and exclude data preparation, the pilot and the separate recovery check.

## Execution order

[Order](../amendment11_addendum12_review_v2/ORDER.json) · [Requests](../amendment11_addendum12_review_v2/REQUESTS.json) · [Recovery and spending rules](../amendment11_addendum12_review_v2/README.md)

On December 26, before position 18, the project owner authorized the four remaining requests under the existing USD 280 ceiling. This replaced the switch deadline in Note 3. The [alternative reservation rules](../amendment11_addendum12_review_v3/README.md) passed review but never took effect. No new requests were added.

The four admissions used revision d17cb6e6f in the published order. Each reservation covers training and the full generation limit for all 1,000 questions. The four reservations totaled USD 42.7598588. With USD 226.166002221 already recorded, the total committed at the last admission reached USD 268.925861021. Each result reports its own usage separately.

| Position | Solution | Training seed | Reservation (USD) |
|---:|---|---:|---:|
| 18 | Short rewrite P | 17 | 10.7720372 |
| 19 | Short rewrite P | 29 | 10.7720372 |
| 20 | Long solution L | 29 | 8.7424937 |
| 21 | Long solution R | 29 | 12.4732907 |
