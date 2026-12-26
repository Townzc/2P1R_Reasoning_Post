# T3 results and selection of training questions

The [formal data](../amendment11_addendum11_t3_data_v1/README.md) and [execution program](../amendment11_addendum11_t3_execution_v1/README.md) were independently checked at 7c9ea42d3. Each completed cell has a separate result directory and its own review status. The untuned evaluation uses the same 1,000 test questions and generation settings as the fine-tuned students.

| Training set | Questions | Mean supervised tokens per short rewrite |
|---|---:|---:|
| Common questions in all three 512-question sets | 512 | 240.29 |
| Skipped among the first 699 candidates | 187 | 449.18 |

**Selection affects the population.** The common set favors easier questions. Admission required a correct, normally terminated thinking trace that fit within the 8,192-token training sequence limit. Long traces could therefore exclude a question. The difference in short-rewrite length is evidence of this selection. Length alone does not measure difficulty. All three solution types use the same 512 questions in the same order. The 4,096-question short-rewrite P arm also includes the 187 skipped questions. See the [ordered short-rewrite manifest](../amendment11_addendum11_t3_data_v1/concise_4096.jsonl). The table counts supervised student tokens, including the stop token.

Each cell reports full-output accuracy over all 1,000 questions and a body-only check. Conditional accuracy uses the responses that ended normally within that cell. The [registered sensitivity comparisons](../amendment11_addendum11_t3_scoring_v1/ANALYSIS.md) require both training seeds.
