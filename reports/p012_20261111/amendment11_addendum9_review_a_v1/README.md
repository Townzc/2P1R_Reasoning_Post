# Amendment 11 Addendum 9 · Review A · C1 redraws

[Protocol §2.2](https://github.com/Townzc/2P1R_Reasoning_Post/blob/29c90cacc67c09bf7a72e7457857d9a206b43e03/audit/claude/20261217a/P012_AMENDMENT_11_ADDENDUM_9.md) · [Diff](CODE_AND_ENTRY.diff) · [Source hashes](BINDINGS.json) · [Checksums](SHA256SUMS)

All three GSM8K short files match the released S1 inputs byte for byte. All 18 training files exclude the 500 validation questions and four examples for their task. For each draw the short file matches the first 512 rows of the wide file and every eighth row of the multiple-solution file starting at row one.

| Task | Eligible after holdout | Shared questions across pairs of 512-question draws | Shared questions across pairs of 4,096-question draws | Maximum tokens, Qwen / Llama |
|---|---:|---:|---:|---:|
| GSM8K | 6,897 | 28–40 | 2,416–2,468 | 1,093 / 990 |
| MATH | 6,123 | 35–39 | 2,703–2,767 | 2,143 / 2,012 |

Large overlap between the wide draws limits how much their observed range can tell us about independent training sets. The analysis treats the original grid separately.

## Evidence

- [Data manifest](DATA.json) binds the two read-only C5 databases, C6 orders, holdout files, all three S1 references, file sizes, digests, pairwise overlaps and nearest-rank token quantiles. The builder takes the C6 eligible set, removes the holdout, sorts by question key and shuffles separately with seeds 20261203, 20261204 and 20261205. It replays the C6 solution selection for every parent, including the 73,536 previously frozen rows across both tasks. Any difference stops the build. The original C5 decontamination remains in force.
- [CPU checks](CHECKS.json) cover 48 student, task, draw and allocation combinations. All rates use the same data for a combination. L and R share the short file. L runs for 128 updates, P, K8 and R for 1,024 each. Training seed is 17. Package B covers the actual training configurations, conditional rates and analysis. This packet changes no recipe.
- Both Instruct tokenizers independently reproduce all 52,224 serialized training lengths each using the exported templates. The 1,000 original C6 validation inputs retain their raw problem and gold fields. Each tokenizer renders all 1,000 with the original OMI-2 evaluator. The longest prompt takes 538 tokens, leaving room for 4,096 generated tokens in an 8,192-token context.
- [CPU tests](CPU_TESTS.json) record 147 passes, a second byte-identical build of all 20 private inputs and a matching public manifest. Only metadata is included here. These checks used no training or generation.

## Reproduction

Run at the repository root. PRIVATE contains the original C5, C6, S1 and model assets. SCRATCH is a fresh private working directory. Both commands refuse to overwrite their output files.

```sh
export HF_HUB_OFFLINE=1 CUDA_VISIBLE_DEVICES=""
python -B -m experiments.p012.a11_addendum9_data "$PRIVATE" "$SCRATCH/data" "$SCRATCH/DATA.json"
python -B -m operations.p012.a11_addendum9_data_review "$PRIVATE" "$SCRATCH/data" "$SCRATCH/DATA.json" "$SCRATCH/CHECKS.json"
cmp "$SCRATCH/DATA.json" reports/p012_20261111/amendment11_addendum9_review_a_v1/DATA.json
cmp "$SCRATCH/CHECKS.json" reports/p012_20261111/amendment11_addendum9_review_a_v1/CHECKS.json
```
