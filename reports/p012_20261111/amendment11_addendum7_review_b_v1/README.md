# Amendment 11 Addendum 7 · Review B

This packet extends [review A](../amendment11_addendum7_review_a_v1/README.md) under `e1002b92`, revision 1. It contains CPU checks and replays of existing evidence. [Source diff](CODE_AND_ENTRY.diff) · [Base and file hashes](BINDINGS.json) · [Test receipt](CPU_TESTS.json) · [Checksums](SHA256SUMS)

| Block | Students | Training seeds | New fixed fits | Possible extra fits | Reused |
|---|---|---|---:|---:|---|
| M1 | Llama Instruct, Qwen Instruct | 17 | 22 | 0–8 | Qwen B0 L and P at 1e-5 |
| B4-1 | Qwen Instruct | 17 | 6 | 0 | B3 L, P and R at 1e-5 |
| B4-2 | Qwen Instruct | 17 | 2 | 0 | B3 S4 at 1e-5 |
| B4-3 | Qwen Instruct | 17 | 3 | 0 | Same L, P and R |
| B4-4 | Qwen Instruct | 29 | 0 | 0–3 | B3 L, P and R at seed 29 |

## M1

The [native receipt](DATA.json) checks the three MATH inputs. [Sources](SOURCES.json) bind the eight original main-grid recipes and both seed-17 B0 archives. [CLI checks](CHECKS.json) cover 22 fixed fits, eight conditional fits and two read-only B0 endpoints. Each check reports the input digest, optimizer dose, original manifest, full configuration and actual differences. Model and data are compared with the same student and allocation. Only learning rate changes in new M1 recipes. Evaluation uses the original main-grid greedy scorer on all 5,000 questions. Qwen B0 L and P reproduced 2,158 and 2,174 correct.

Each allocation opens 3e-5 once if its seed-17 count at 1e-5 is strictly above both 1e-6 and 3e-6. The entry rechecks all three complete, scored archives before admitting this rate. An upper tie never opens the boundary. Lower boundaries stay fixed. Qwen's untuned benchmark is 51.92%. A maximum at the edge of a tested grid constrains interpretation.

## B4

[Native LogiQA inputs](LOGIQA_DATA.json) bind all three private files to B3 row identities, full token lengths, model revision and the 1,572-question test hash. The longest examples have 4,080, 4,220 and 4,227 tokens. Training retains the B3 cutoff of 4,352 and greedy generation retains 4,096. [B3 sources](LOGIQA_SOURCES.json) bind the archived references. [All 20 CLI checks](LOGIQA_CHECKS.json) cover 11 fixed and nine possible conditional configurations. At most one of the three conditional rates may launch per arm. Both training seed fields change together for seed 29.

The Qwen entry accepts L, P and R at 3e-6, 1e-6 and 3e-5, and S4 at 3e-6 and 1e-6 for seed 17. For each L, P and R, B4-4 selects the full-test strict seed-17 maximum over the four rates, resolving ties toward the lower rate. A selected rate of 1e-5 reuses B3 without a new fit. The entry verifies the original raw digest and all three new identities and strict counts. The CPU check path enumerates candidate rates without authorizing a run.

The adapter reuses the original synchronous AdamW moment hooks and allocator. The [CPU parity test](ADAM_CPU.json) matched all 66 tensor comparisons. Each B4 training admission checks both disk volumes, requires 32 GiB available host RAM and runs the same synthetic CUDA parity probe. The original model, tokenizer, input handling, classification, engine and sampling calls have matching syntax-tree digests. The strict boxed letter is primary. Tolerant scores appear alongside it.

The public choice file contains only the question ID, draw index, gold letter, strict letter, recognition category, recognized letter and output token count. The public exporter validates these fields, checks all per-question seeds and re-extracts strict letters on the host. Original text, prompts, token-ID lists, private generation logs and raw labels remain on that host. The [host export replay](B3_EXPORT_REPLAY.json) matched all seven historical choice streams, 11,004 responses in total.

The [B3 replay](B3_REPLAY.json) reproduces the published two-seed analysis including the finished-subset contrasts. Running the new cross-selection code with only 1e-5 also reproduces every full-test strict and tolerant point, interval and draw hash at both seeds and their mean. The strict mean differences were P − L +6.65 pp, P − R +4.39 pp and R − L +2.26 pp.

## Devices and analysis

[Device bindings](DEVICES.json) record one host with two A800s. Physical index 0 serves H5, F1, T2 and M1. Physical index 1 serves B4-1 through B4-4. If index 0 finishes first it can take unstarted B4 cells. The processes use independent device locks. The trainer receives a physical UUID. The unchanged generation transport verifies the selected NVML UUID against CUDA ordinal zero inside the single-device numeric mask.

Analysis retains opposite-fold selection in immutable file order, lower-rate ties, per-question seed means, 10,000 paired PCG64 draws and the Addendum 6 thresholds. M1 and B4 use all completed registered rates per allocation. B4 reports strict and tolerant selections separately, plus the two-seed comparisons on rates available for both seeds of each allocation. B4-4 selection and B4-a through B4-g use strict scores. M1-a through M1-h use greedy scores. Missing decision prerequisites remain pending. Evidence that started before review stays out of conclusions until cleared.

## Reproduction

The following commands use the project CPU environment. Supply a private scratch directory for the MATH training examples.

```sh
python -m operations.p012.a11_addendum7_review --packet b --private "$A7_PRIVATE"
python -m operations.p012.a11_addendum7_b4_review
python -m operations.p012.a11_addendum7_b4_analysis --b3-replay --output B3_REPLAY.json
python -m operations.p012.a11_addendum7_b4_exec check --arm L --learning-rate 3e-6 --training-seed 17 --device 1
```

The private host can regenerate the input and export receipts using `operations.p012.a11_addendum7_b4_native` with `data` in the training environment and `replay` in the CPU environment, both with CUDA hidden. The result analysis entries are `operations.p012.a11_addendum7_analysis --block m1` and `operations.p012.a11_addendum7_b4_analysis`. Each takes `--index INDEX.json --output ANALYSIS.json`. Numeric and LogiQA result indexes are separate.
