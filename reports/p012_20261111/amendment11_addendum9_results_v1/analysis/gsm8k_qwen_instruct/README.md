# C1 results for Qwen Instruct on GSM8K

The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)

| Task | Student | Trained snapshots | Untuned validation | No net gain |
|---|---|---:|---:|---|
| gsm8k | qwen_instruct | 69 | 362/500 | False |

**Prompt scope.** The untuned validation count and the “No net gain” flag use the fixed training prompt (omi2). In the separate [M2 prompt comparison](../../note1/rows/base_qwen_instruct_gsm8k.json), the custom prompt won on validation with 436/500. It yielded 968/1,319 (73.39%) on the test set with the untuned model. The four trained arms using the fixed prompt averaged 68.18% (L), 72.15% (P), 72.23% (K8) and 66.87% (R) over the three draws under the primary rule. M2 is descriptive and does not enter model or learning-rate selection.

The C1 analysis at d6bec370b was independently checked in 7c9ea42d3. This note leaves the [recorded analysis](ANALYSIS.json) unchanged.
