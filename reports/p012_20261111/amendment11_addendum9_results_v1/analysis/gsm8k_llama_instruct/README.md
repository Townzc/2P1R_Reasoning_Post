# C1 results for Llama Instruct on GSM8K

The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)

| Task | Student | Trained snapshots | Untuned validation | No net gain |
|---|---|---:|---:|---|
| gsm8k | llama_instruct | 66 | 20/500 | False |

**Prompt scope.** The table uses the fixed training prompt. The untuned model scored 20/500 on validation with that prompt. With the [prompt selected on validation](../../note1/rows/base_llama_instruct_gsm8k.json), the untuned model scored 359/500 on validation and 662/1,319 (50.19%) on the test set. This descriptive comparison leaves the registered selections unchanged.

The analysis at efd218fea was independently checked at c0ce9a5db. The [GSM8K comparison](../../README.md#reviewed-gsm8k-results) includes both students and their untuned baselines.
