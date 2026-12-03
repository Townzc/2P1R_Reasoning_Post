# Amendment 11 H1, seed 17

4 of 4 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [llama_instruct_gsm8k_p4096_k1_e2_lr3em05](a11_h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em05_s17_v1_greedy_v1.zip) | 558 / 1,319 | 42.30% | 356.79 | 61.24 | 59,337 / 69,985 |
| [llama_instruct_gsm8k_p4096_k1_e2_lr3em06](a11_h1_llama_instruct_gsm8k_p4096_k1_e2_lr3em06_s17_v1_greedy_v1.zip) | 711 / 1,319 | 53.90% | 358.63 | 67.11 | 59,337 / 69,985 |
| [llama_instruct_gsm8k_p512_k1_e16_lr3em05](a11_h1_llama_instruct_gsm8k_p512_k1_e16_lr3em05_s17_v1_greedy_v1.zip) | 238 / 1,319 | 18.04% | 356.21 | 60.76 | 37,407 / 69,985 |
| [llama_instruct_gsm8k_p512_k1_e16_lr3em06](a11_h1_llama_instruct_gsm8k_p512_k1_e16_lr3em06_s17_v1_greedy_v1.zip) | 628 / 1,319 | 47.61% | 354.80 | 64.65 | 37,407 / 69,985 |

Of the trained endpoints in this report, 0 used the original local data disk and 4 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Registered analysis

[Full calculations](H1_ANALYSIS.json). Intervals use the registered question-paired bootstrap, conditional on training seed 17.

| Learning rate | P (%) | R (%) | P − R (pp, 95% paired interval) | H1 |
|---:|---:|---:|---:|---|
| 3e-6 | 53.90 | 47.61 | +6.29 [+3.56, +9.02] | Met |
| 3e-5 | 42.30 | 18.04 | +24.26 [+21.53, +26.99] | Met |

To reproduce the analysis from the archived test labels and training records, run this command from the repository root in the registered NumPy environment.

```sh
python -m operations.p012.a11_gsm8k_analysis h1
```
