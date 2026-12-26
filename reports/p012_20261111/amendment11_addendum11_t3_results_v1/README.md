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
| [Thinking L](t3_thinking_l_s17/README.md) | 69.1% | 64.3% | 65.6% | 65.7% | 5.4% | 568a37c94 |

With short rewrites at seed 17, extending training from two epochs (L) to sixteen (R) reduced accuracy by **4.5 percentage points**. The number of registered finishes rose from 962 to 970. Among those finishes, L answered 695/962 correctly (72.2%) and R answered 650/970 correctly (67.0%). The two denominators cover different subsets of questions. The registered T3-c comparison averages the two training seeds.

For the untuned student, a 0% registered finish rate means no response ended with token 200006. All 312 natural stops ended with token 199999. The response format yielded no scored body-only answers.

For thinking L, **343 of 1,000** answers reached the 16,384-token limit. The model answered 644 of the 656 registered finishes correctly. The [first-box audit](../amendment11_addendum11_t3_descriptive_v1/t3_thinking_l_s17/README.md) found 760 empty first boxes, all before the first content marker or in responses without one. The first-box diagnostic therefore reflects formatting as well as solution quality. T3-b and T3-f require both training seeds.

The [step-64 study](../amendment11_addendum11_t3_recovery_v1/service_check/README.md) passed its prespecified tolerance, confirmed at 924f9aec6. Identical batches and training seeds produced different losses from the second update. The [continuation packet](../amendment11_addendum12_review_v2/README.md) was accepted at a5c95fdd2.

The [Note 2 budget and queue](../amendment11_addendum12_review_v3/README.md) passed review at 1fd128390. The original reservations apply until the reconciliation is published. Each subsequent receipt identifies the rules used at admission.
