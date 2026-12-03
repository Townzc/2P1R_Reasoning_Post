# Amendment 11 G1, seed 17

4 of 4 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [llama_base_gsm8k_p1024_k2_e2](a11_g1_llama_base_gsm8k_p1024_k2_e2_s17_v1_greedy_v1.zip) | 322 / 1,319 | 24.41% | 207.05 | 63.14 | 60,043 / 69,983 |
| [llama_base_gsm8k_p1024_k8_e2](a11_g1_llama_base_gsm8k_p1024_k8_e2_s17_v1_greedy_v1.zip) | 412 / 1,319 | 31.24% | 651.05 | 61.75 | 74,245 / 69,985 |
| [llama_base_gsm8k_p2048_k4_e2](a11_g1_llama_base_gsm8k_p2048_k4_e2_s17_v1_greedy_v1.zip) | 448 / 1,319 | 33.97% | 654.33 | 64.29 | 60,635 / 69,985 |
| [llama_base_gsm8k_p2048_k8_e2](a11_g1_llama_base_gsm8k_p2048_k8_e2_s17_v1_greedy_v1.zip) | 511 / 1,319 | 38.74% | 1262.01 | 64.98 | 67,755 / 69,985 |

Of the trained endpoints in this report, 0 used the original local data disk and 4 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Registered analysis

[Full calculations](G1_ANALYSIS.json). Intervals use the registered question-paired bootstrap, conditional on training seed 17.

| Predictor | MAE (pp) | RMSE (pp) | Absolute error >5 pp | Within ±4 pp |
|---|---:|---:|---:|---:|
| First formula | 1.64 | 2.02 | 0/4 | 4/4 |
| New solution equals new problem | 2.84 | 3.11 | 0/4 | 3/4 |
| Second formula | 1.01 | 1.12 | 0/4 | 4/4 |

G1-a was met. G1-b was met.

To reproduce the analysis from the archived test labels and training records, run this command from the repository root in the registered NumPy environment.

```sh
python -m operations.p012.a11_gsm8k_analysis g1
```
