# Addendum 11 · LoRA evidence

This track reports exploratory Tinker runs separately from full fine-tuning. Each released directory pairs the exact request with verification of data, seeds, token counts, scores and costs. Positions in the response tables follow the hashed evaluation file. Raw samples, service identifiers and adapter paths are excluded. The frozen analyses preserve their original submission labels. The following review decisions supersede those labels.

## Reviewed comparisons

[**T1 · Long and concise solutions**](analysis/T1/README.md) passed independent review at 568a37c94. All 12 Qwen3.5-4B fits used the default learning rate of approximately 4.905e-4. The [request](a11_9_t1_long_l_s17/REQUEST.json) records the exact value. L and R use 512 questions for 2 and 16 epochs respectively. P uses 4,096 questions for 2 epochs.

| Solution | L | P | R | L − R in percentage points, 95% interval |
|---|---:|---:|---:|---:|
| Long | 88.33% | 85.82% | 81.19% | +7.14 [6.41, 7.88] |
| Concise | 74.03% | 70.84% | 60.12% | +13.91 [12.88, 14.91] |

At this rate, longer solutions reduced the penalty for repetition by **6.77 percentage points** [5.54, 7.97]. Both training seeds showed the same direction. T1-c remains **indeterminate**. The long-solution P − L interval of [−3.15, −1.88] crosses the −3 point equivalence boundary. T1 did not test lower learning rates.

[**T4 and T5 · Learning rates and a second seed**](analysis/T4_T5/README.md) passed review at 7c9ea42d3. On a different MATH training set, T4 found a P − L difference of −5.54 points at the 4B default rate and +2.22 at 1.635e-4. The sign depends on the rate in that comparison.

[**T3 · Inkling**](../amendment11_addendum11_t3_results_v1/README.md) uses a separate base model and one sampled answer per question. The [T6 protocol](../amendment11_addendum12_review_v2/README.md) compares a second learning rate on the same training parents.

## Prior learning rate

All six original 4B adapters were available for the 500-question validation supplement at seed 17. These calls used the original samplers without updates. The original full test scores remain attached to their original archives.

| Task | Allocation | Correct | Accuracy | Request | Result |
|---|---|---:|---:|---|---|
| MATH | L | 330/500 | 66.0% | [Request](a11_11_t4_4b_math_l_prior_s17/REQUEST.json) | [Result](a11_11_t4_4b_math_l_prior_s17/RESULT.json) |
| MATH | P | 317/500 | 63.4% | [Request](a11_11_t4_4b_math_p_prior_s17/REQUEST.json) | [Result](a11_11_t4_4b_math_p_prior_s17/RESULT.json) |
| MATH | R | 227/500 | 45.4% | [Request](a11_11_t4_4b_math_r_prior_s17/REQUEST.json) | [Result](a11_11_t4_4b_math_r_prior_s17/RESULT.json) |
| GSM8K | L | 462/500 | 92.4% | [Request](a11_11_t4_4b_gsm8k_l_prior_s17/REQUEST.json) | [Result](a11_11_t4_4b_gsm8k_l_prior_s17/RESULT.json) |
| GSM8K | P | 451/500 | 90.2% | [Request](a11_11_t4_4b_gsm8k_p_prior_s17/REQUEST.json) | [Result](a11_11_t4_4b_gsm8k_p_prior_s17/RESULT.json) |
| GSM8K | R | 377/500 | 75.4% | [Request](a11_11_t4_4b_gsm8k_r_prior_s17/REQUEST.json) | [Result](a11_11_t4_4b_gsm8k_r_prior_s17/RESULT.json) |

The uncached cost bound for these six evaluations is USD 0.4989966. Each allocation uses its best validation accuracy across three rates. Test accuracy does not enter the selection.

## Registered runs

- **T1** compares long and concise solutions on the identical 512 frozen parents with L and R at seeds 17 and 29. The four P fits used the two [reviewed 4,096-row files](../amendment11_addendum9_t0_v1/REPORT.json).
- **T4** evaluates L, P and R on MATH and GSM8K with 4B at 1.635e-4 and 4.905e-5. Each new fit receives a full greedy test and the validation split. The table above covers the prior rate.
- **T5** adds GSM8K seed 29 with the original 4B and 9B schedules.
- **T2** was cancelled. The archived 8B tokenizer is used only in the T0 offline audit. The Inkling pilot has a separate environment and review.

The registered trainer and scorer are unchanged. The lower-rate adapter passes the cookbook default only to the tokenizer compatibility check. The optimizer receives the registered rate. All archived training steps are checked against their cosine schedules and seeded example order.

## Accounting

Protocol `27effac9a` sets a shared ceiling of USD 280. The ledger adds settled charges, outstanding reservations and the next hold. T1, T4, T5, the initial six Inkling cells and interruption debits use 1.5 times their forecast. Under the [revised order](../amendment11_addendum12_review_v2/ORDER.json), Inkling positions 7–21 reserve the full training and evaluation ceiling once. The T0 allowance covers the remaining candidate pool at four attempts and maximum lengths until each stage closes. An unknown provider outcome keeps its reservation. Each result reports the uncached token cost separately from delayed provider charges and storage.

[Pricing](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) · [Ledger](../../../operations/p012/a11_addendum11_ledger.py) · [Runner](../../../operations/p012/a11_addendum11_tinker.py) · [Replay](../../../operations/p012/a11_addendum11_release.py)
