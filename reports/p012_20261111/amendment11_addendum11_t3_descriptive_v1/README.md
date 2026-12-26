# T3 descriptive checks · frozen before the first tuned result

Review 8a32ae916 requests two checks using only the existing 1,000 saved answers in each formal T3 cell. The [primary scores](../amendment11_addendum11_t3_scoring_v1/README.md) and [decision correction](../amendment11_addendum11_t3_scoring_v1/ANALYSIS.md) are unchanged. The untuned primary result was already public at dd8529647 when these checks were specified. No tuned result had been published.

- **Natural stop** counts the SDK stop reason on any terminal token. Report the count out of all 1,000 and the primary full-output last-box accuracy among those answers. The registered finish definition additionally requires a final token of 200006. Both conditional accuracies use their own denominator in each cell. An empty denominator is undefined.
- **First-box accuracy** uses the first occurrence of the same boxed-answer opener in the complete decoded response. Apply the original nested and escaped brace handling to that occurrence. A missing, empty or unterminated first box fails. Do not scan forward for a more favorable answer. Apply the same MATH equivalence scorer over all 1,000 questions. This is descriptive only.
- Report T3-b under both stop definitions. Each uses the average thinking L stop rate over seeds 17 and 29 and the strict threshold below 70%.
- Report T3-f under both stop definitions. Each uses the mean of the two seedwise R minus L differences in primary accuracy conditional on that stop definition. The threshold is at most 3 percentage points. A missing denominator makes that decision undefined. No pooling across different conditional denominators.
- For the untuned student publish the exact histogram of final token IDs among the 312 SDK stops. The registered 0% finish rate means that none of these ends with 200006.

Neither check affects model selection, training, admission, the T6 trigger or the generation settings. The [selection note](../amendment11_addendum11_t3_results_v1/README.md) applies throughout.
