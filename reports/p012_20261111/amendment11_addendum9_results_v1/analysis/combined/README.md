# C1 results pending independent review

The validation split determines learning rates and early stopping. Greedy contrasts average the three new draws before paired resampling. [Analysis and predictions](ANALYSIS.json)

| Task | Student | Trained snapshots | Untuned validation | No net gain |
|---|---|---:|---:|---|
| gsm8k | llama_instruct | 66 | 20/500 | False |
| gsm8k | qwen_instruct | 69 | 362/500 | False |
| math | llama_instruct | 81 | 151/500 | False |
| math | qwen_instruct | 72 | 307/500 | True |

The [closeout checks](../../CLOSEOUT.json) cover training runs, raw answers, published files, storage receipts and protected prior work.
