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

## Reviewed short-rewrite R results

At the lower rate and seed 17, [R](t6_concise_r_s17/README.md) answered 672/1,000 correctly, compared with 694/1,000 for L. The change was −2.2 points [−5.0, +0.6]. This run passed review at c0ce9a5db. The two-seed comparison requires the corresponding seed 29 run.

## Conditional thinking runs

**Positions 16 and 17 were not triggered.** The registered comparison uses only seed 17 at the default learning rate. Thinking traces gained 4 correct answers (695 − 691) and short rewrites lost 45 (650 − 695). The absolute gap was 49 out of 1,000, or **4.9 percentage points**. The inclusive threshold was 50 answers. No T6 thinking request was issued, and predictions T6-d and T6-e are inapplicable. The two-seed mean has no role in this condition.

[Thinking L](../amendment11_addendum11_t3_results_v1/t3_thinking_l_s17/RESULT.json) · [Thinking R](../amendment11_addendum11_t3_results_v1/t3_thinking_r_s17/RESULT.json) · [Short L](../amendment11_addendum11_t3_results_v1/t3_concise_l_s17/RESULT.json) · [Short R](../amendment11_addendum11_t3_results_v1/t3_concise_r_s17/RESULT.json) · [Eligibility code](../../../operations/p012/a11_addendum12_plan.py)

## Execution order

[Order](../amendment11_addendum12_review_v3/ORDER.json) · [Requests](../amendment11_addendum12_review_v3/REQUESTS.json) · [Recovery and spending rules](../amendment11_addendum12_review_v3/README.md)

The owner approved Note 3 at 22:53 Pacific on December 25 (protocol revision 0a6792a13). It moves the latest switch to the reconciled limit to **before position 18**. At positions 16 and 17, the default-rate seed 17 difference in repetition gains must still reach five percentage points in absolute value. If triggered, the lower-rate thinking R run precedes L. Both may use revision d17cb6e6f while the sum of settled use and all reservations stays within USD 280. A shortfall before reconciliation leaves a request pending. Only the last four positions use the revised initial hold of training plus USD 3 for sampling. Each result records its execution revision.
