# B3 corrected screen for LogiQA

The original registered screen failed for both students (B3-0). Addendum 3 changed the screening rule after those results were known. With the corrected rule, Qwen2.5-1.5B-Instruct qualifies for L, P and R. Llama-3.2-1B-Instruct fails the test accuracy threshold. Both untrained students used their frozen training-family chat templates. [Addendum 3](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7baaf2eb/audit/claude/20261203c/P012_AMENDMENT_11_ADDENDUM_3.md), [original screen](../amendment11_b3_s17_v1/README.md).

| Student | Strict test correct | Corrected test correct (a′) | Strict teacher lead (b′) | Student below 4 of 8 on teacher-majority pilot problems (c′) | Corrected screen |
|---|---:|---:|---:|---:|---|
| Qwen Instruct | 330/1,572 | 676/1,572 (43.00%) | 36.77 pp | 118/235 (50.21%) | Pass |
| Llama Instruct | 114/1,572 | 204/1,572 (12.98%) | 66.79 pp | 212/235 (90.21%) | Fail (a′) |

Each file contains only the question ID, draw index, gold letter, original strict prediction, recognition category and recognized letter. The test files each contain 1,572 greedy responses. The pilot files each contain 2,400 responses to 300 questions. The teacher scored at least four out of eight on 235 of them.

| Student | Test | Pilot | Bound receipt |
|---|---|---|---|
| Qwen | [1,572 rows](qwen/test.jsonl) | [2,400 rows](qwen/pilot.jsonl) | [Screen](qwen/SCREEN.json) |
| Llama | [1,572 rows](llama3/test.jsonl) | [2,400 rows](llama3/pilot.jsonl) | [Screen](llama3/SCREEN.json) |

`length_limit` takes precedence over any letter. For other rows the strict scorer accepts a valid boxed gold letter. A finished unboxed response can also earn credit if the frozen classifier returns `explicit_letter` or `exact_option_text` and the recognized letter equals the gold letter. Each denominator includes every response. The classifier file is byte-identical to the source frozen at `78a478d9`, SHA-256 `d6c29b5d2c3a35dd68c7f58935354505e6c141437c7618894e25ac20229a24a1`. [Frozen classifier](../amendment11_b3_s17_v1/count_unboxed.py).

The screen and receipt check are the only changes to the scientific launcher. Before a training run it requires the stored Qwen Addendum 3 receipt, recomputes it from the private frozen outputs and verifies both six-field files. The registered strict scorer supplies the primary endpoint metric. Generation and training use their original code paths. The extension decision follows sections 3 and 4 of Addendum 3 after L, P and R. [Scientific diff 085f5ffc](https://github.com/Townzc/2P1R_Reasoning_Post/commit/085f5ffcce3604ed25d5574d0760fc6c6021a50d).

The public verifier checks all 7,944 rows against the published strict labels and reconstructs both corrected decisions, including the teacher-majority subset. Run `python3 reports/p012_20261111/amendment11_b3_addendum3_screen_v1/verify.py` from the repository root. The private response text and prompts stay on the execution host. [Verifier](verify.py).
