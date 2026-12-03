# Amendment 11 S1, seed 17

6 of 6 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [qwen_instruct_gsm8k_p512_k1_e2_draw20261203](a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261203_s17_v1_greedy_v1.zip) | 924 / 1,319 | 70.05% | 128.39 | 78.66 | 57,887 / 70,399 |
| [qwen_instruct_gsm8k_p512_k1_e2_draw20261204](a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261204_s17_v1_greedy_v1.zip) | 893 / 1,319 | 67.70% | 126.93 | 79.37 | 76,787 / 70,399 |
| [qwen_instruct_gsm8k_p512_k1_e2_draw20261205](a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261205_s17_v2_greedy_v1.zip) | 895 / 1,319 | 67.85% | 128.41 | 79.15 | 79,197 / 70,399 |
| [llama_base_gsm8k_p512_k1_e2_draw20261203](a11_s1_llama_base_gsm8k_p512_k1_e2_draw20261203_s17_v1_greedy_v1.zip) | 253 / 1,319 | 19.18% | 101.13 | 67.15 | 44,973 / 69,985 |
| [llama_base_gsm8k_p512_k1_e2_draw20261204](a11_s1_llama_base_gsm8k_p512_k1_e2_draw20261204_s17_v1_greedy_v1.zip) | 241 / 1,319 | 18.27% | 104.24 | 61.53 | 56,153 / 69,985 |
| [llama_base_gsm8k_p512_k1_e2_draw20261205](a11_s1_llama_base_gsm8k_p512_k1_e2_draw20261205_s17_v1_greedy_v1.zip) | 225 / 1,319 | 17.06% | 102.28 | 67.03 | 65,215 / 69,985 |

Of the trained endpoints in this report, 0 used the original local data disk and 6 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Checkpoint-save interruption

The first training attempt for Qwen redraw 20261205 logged all 128 updates. The trainer then received SIGKILL while saving its checkpoint. Its wall time was 65.13 s and its sampled peak was 79,197 MiB. It produced no model or test outputs. The original failure directory is retained. [Failure record and file hashes](S1_INFRA_ATTEMPT1.json).

The table reports training attempt 2 and its first evaluation. Total training time across the failed and successful attempts was 193.54 s. The retry used the registered data, seed, software and recipe.

Both attempts used the same training-file hash. Only the input and output directory names differed in their effective configurations. Across 128 recorded optimizer steps, the largest absolute difference in logged loss was 0.0021. [Attempt comparison](S1_INFRA_ATTEMPT2.json) and [first-attempt trainer log](S1_FAILED_TRAINER_LOG.jsonl).

## Registered analysis

[Full calculations](S1_ANALYSIS.json). Intervals use the registered question-paired bootstrap, conditional on training seed 17.

| Student | Original, redraw 1 / 2 / 3 accuracy (%) | Range (pp) | Redraw overlaps with original (of 512) | S1 |
|---|---|---:|---|---|
| Llama base | 16.22 / 19.18 / 18.27 / 17.06 | 2.96 | 30 / 45 / 38 | Met |
| Qwen Instruct | 65.58 / 70.05 / 67.70 / 67.85 | 4.47 | 30 / 45 / 38 | Unmet |

To reproduce the analysis from the archived test labels and training records, run this command from the repository root in the registered NumPy environment.

```sh
python -m operations.p012.a11_gsm8k_analysis s1
```
