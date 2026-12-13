# Amendment 11 Addendum 8 · Results in progress

[Protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9a5e80486c38bc9c796adfd2612bea408f902f61/audit/claude/20261212h/P012_AMENDMENT_11_ADDENDUM_8.md) · [Review A](../amendment11_addendum8_review_a_v1/README.md) · [Review B](../amendment11_addendum8_review_b_v1/README.md) · [Review C](../amendment11_addendum8_review_c_v1/README.md)

Each published endpoint records its review target, physical device, training identity where applicable and evaluation hashes. New weights are retired only after matching the host files and the published Git objects. The raw LogiQA text stays private. Only cleared rows enter the analysis. Reports and reconciliation records follow as each block finishes.

## Review and reproduction

| Packet | Scientific commit | Verdict | CPU tests | Native checks across both GPUs |
| --- | --- | --- | --- | --- |
| [A](../amendment11_addendum8_review_a_v1/README.md) | 39337ea243bc | [Accepted](https://github.com/Townzc/2P1R_Reasoning_Post/blob/2f1923614147681d77ee98eb0a2752a61938ddbb/audit/claude/20261212i/VERDICT_ADDENDUM8_A.json) | 139 | 52 |
| [B](../amendment11_addendum8_review_b_v1/README.md) | 12deec33d9f8 | [Accepted](https://github.com/Townzc/2P1R_Reasoning_Post/blob/71439ff56a04af4491169591e963485b2f535422/audit/claude/20261212j/VERDICT_ADDENDUM8_B.json) | 148 | 40 |
| [C](../amendment11_addendum8_review_c_v1/README.md) | 4b02471d4dc3 | [Accepted](https://github.com/Townzc/2P1R_Reasoning_Post/blob/45f031c3269a6b582e9d90c3b165904bd24f14c0/audit/claude/20261212k/VERDICT_ADDENDUM8_C.json) | 155 | 60 |

Each packet runs at its own accepted commit. The [CPU recount](verification/recount.py) checks the per-cell evidence, including GPU identity, phase ordering, first loss, data and scoring hashes, and retirement records. The [numeric label replay](verification/rescore.py) regenerates labels from response text. [Independent comparison checks](verification/check_tables.py) reconstruct selections, bootstrap draws and predictions after the block reports appear.

Built with Qwen. Qwen2.5-3B-Instruct is used under the [Qwen Research License Agreement](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/aa8e72537993ba99e69dfaafa59ed015b17504d1/LICENSE) for noncommercial research and evaluation. This release excludes weights and optimizer states.

## Published analyses

[E2 across all three tasks](e2_combined/README.md) · [Six four-point tables](e2_combined/ANALYSIS.json)

| Completed block | Estimates | Audit |
| --- | --- | --- |
| [M2 · MATH at two training seeds](m2/README.md) | [Analysis](m2/ANALYSIS.json) | [Reconciliation](m2/RECONCILIATION.json) |
| [E2 · Numeric epoch ladders](e2/README.md) | [Analysis](e2/ANALYSIS.json) | [Reconciliation](e2/RECONCILIATION.json) |
| [E2 · LogiQA epoch ladder](logiqa/e2_logiqa/README.md) | [Analysis](logiqa/e2_logiqa/ANALYSIS.json) | [Reconciliation](logiqa/e2_logiqa/RECONCILIATION.json) |
| [L2-1 · LogiQA continuation decision](logiqa/l2_1/README.md) | [Analysis](logiqa/l2_1/ANALYSIS.json) | [Reconciliation](logiqa/l2_1/RECONCILIATION.json) |
| [L2-2 · Llama on LogiQA at two rates](logiqa/l2_2/README.md) | [Analysis](logiqa/l2_2/ANALYSIS.json) | [Reconciliation](logiqa/l2_2/RECONCILIATION.json) |
| [L2-3 · Llama on LogiQA at three rates](logiqa/l2_3/README.md) | [Analysis](logiqa/l2_3/ANALYSIS.json) | [Reconciliation](logiqa/l2_3/RECONCILIATION.json) |
| [L2-4 · Second-seed confirmation on LogiQA](logiqa/l2_4/README.md) | [Analysis](logiqa/l2_4/ANALYSIS.json) | [Reconciliation](logiqa/l2_4/RECONCILIATION.json) |
| [S5 · Qwen model size on GSM8K](s5/README.md) | [Analysis](s5/ANALYSIS.json) | [Reconciliation](s5/RECONCILIATION.json) |

## Per-cell evidence

[GSM8K and MATH](INDEX.json) · [LogiQA](logiqa/INDEX.json)
