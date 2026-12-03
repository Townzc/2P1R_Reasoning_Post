# Amendment 11 D-M2, seed 17

1 of 4 registered endpoints have complete public evidence. Accuracy uses one greedy output per test question. Evaluation time includes scoring. Memory is the physical A800 device peak sampled every 200 ms.

The augmented pool requires at least two eligible distinct solutions per problem. The original main grid requires eight. Each packet binds its training data by SHA-256 to the [shared D0 data](../amendment11_d0_data_v1/INDEX.json).

| Endpoint | Correct / total | Accuracy | Train (s) | Eval (s) | Train / eval peak (MiB) |
|---|---:|---:|---:|---:|---:|
| [llama_instruct_math_p512_k1_e2](a11_d_m2_llama_instruct_math_p512_k1_e2_s17_v1_greedy_v1.zip) | 1,409 / 5,000 | 28.18% | 142.99 | 397.61 | 75,097 / 69,985 |

Of the trained endpoints in this report, 0 used the original local data disk and 1 used the existing private mounted volume. [Per-run storage record](../amendment11_weight_storage.json).

## Single-card routing

The single-A800 dispatcher used physical ordinal 0 for both phases. The links preserve the exact JSON lines written to standard error. Each public endpoint archive contains the same two files under `routing/`. [Accepted host preflight](../amendment11_single_gpu_review_v1/README.md).

| Training problems | Training | Evaluation |
|---:|---|---|
| 512 | [Receipt](routing/512_train.json) | [Receipt](routing/512_eval.json) |
