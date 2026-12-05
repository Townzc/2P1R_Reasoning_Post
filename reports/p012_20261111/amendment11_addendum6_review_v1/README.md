# Amendment 11 Addendum 6 prereview

Protocol `37a07dde` registers the GSM8K learning-rate study. This packet contains CPU preflight evidence. The twelve H1/H2 endpoints used for calibration are previously released measurements.

| Block | New unconditional fits | Existing greedy endpoints in the launch grid | Untuned endpoints | Unconditional sampled endpoints | Maximum extra fits |
| --- | ---: | ---: | ---: | ---: | ---: |
| H3, Llama Instruct | 16 | 8 H1/H2 | 0 | 24 | 8 |
| U1, Llama Instruct and Qwen Instruct | 0 | 0 | 2 | 2 | 0 |
| T1, Llama Instruct | 6 | 0 | 0 | 4 | 0 |
| H4, Llama base and Qwen Instruct | 30 | 2 B0 | 0 | 0 | 8 |
| Total | 52 | 10 | 2 | 30 | 16 |

H3 opens 3e-7 for both seeds of an arm when its seed-17 greedy correct count at 1e-6 exceeds its count at 3e-6. H4 opens 3e-7 or 1e-4 only when that arm has a unique maximum at the corresponding edge of the four-rate initial grid. A tie opens neither boundary.

## Review materials

- [CODE_AND_ENTRY.diff](CODE_AND_ENTRY.diff) contains the full implementation patch against `1acd97b9c9fa068f3e5801688d4e6f6c043b09de`, including the phase entry, analysis and tests.
- [CHECKS.json](CHECKS.json) contains the 88 outputs from the grid's CPU `check` command. The 24 boundary configurations cover eight H3 arm/seed combinations and both candidate boundaries for each of eight H4 arms. An H4 arm can open at most one boundary. Each training entry includes its original recipe, identified by archive and digest, the requested configuration, exact field differences, data hash and dose. L has 128 updates. Every other training shape has 1,024. U1 has no training dose. New checkpoint identities carry an explicitly labelled preflight placeholder. The run entry resolves the actual digest from the completed greedy packet.
- [DATA.json](DATA.json) is the native A800 CPU receipt for the seven input files. [SOURCES.json](SOURCES.json) pins the public comparison archives and their manifests. K4 comes from the frozen C6 `gsm8k/K4.jsonl`. The A8 two-solution file uses the first 2,048 parents of `training4096` and the first two original lines per parent in `selected8`. Byte counts, row counts and SHA-256 digests on the A800 match the original K4 and A8 archive members. The A8 manifest recorded an absolute checkpoint output directory. The check resolves it to the same run-relative `checkpoint` directory before comparing recipes. The scientific differences are limited to `learning_rate`, `seed` and `data_seed`.
- [SAMPLING.json](SAMPLING.json) compares every request field with V1 for all 30 regular and eight possible conditional sampled endpoints. It includes the vLLM engine and per-draw arguments, the 10,552-seed digest and matching V1 function digests. Both fresh and retained checkpoints bind to the exact preceding greedy archive and training manifest. Each untuned run verifies the pinned Hub snapshot files before loading the model and tokenizer.
- [H2_REPLAY.json](H2_REPLAY.json) recomputes the 12 published H1/H2 endpoints from individual labels. Both folds select 3e-6 for all four shapes. The five cross-selected contrasts, 15 fixed-rate contrasts, five full-test-selected contrasts and four platform contrasts reproduce the published points, intervals and bootstrap draw digests.
- [HISTORICAL_DIAGNOSTICS.json](HISTORICAL_DIAGNOSTICS.json) contains the section 4 diagnostics from 16 released greedy endpoints across H1/H2, B0 and E1. The new predictions await Addendum 6 evidence.
- [CPU_TESTS.json](CPU_TESTS.json) records the CPU tests and runtime versions. [SHA256SUMS](SHA256SUMS) covers the review materials.

## Reproduction

From the repository root, run the following with the project's CPU analysis environment. `A6_PRIVATE` names a private working directory for the seven reproduced training files. The first command regenerates the review source index and checks from published archives.

```sh
python -m operations.p012.a11_addendum6_review --private "$A6_PRIVATE"
python -m operations.p012.a11_addendum6_analysis --h2-replay --output H2_REPLAY.json
```

The phase entry is `python -m operations.p012.a11_addendum6_exec PHASE ARM --seed SEED`. Valid phases are `check`, `train`, `greedy` and `sampled`. Each GPU phase writes a separate route receipt, prints it to standard error and requires a clean reviewed checkout with `P012_CODE_COMMIT` equal to its full HEAD. Both evaluation phases use the existing UUID-checked A800 generation transport. The evaluation seed stays at 17 for both training seeds. Each draw uses `20261203 + 8 * zero_based_question_position + zero_based_draw`.

After review, the registered order is H3-A, H3-B, triggered H3-X arms, U1, T1, H4-A, H4-B and triggered H4-X arms. Each training admission measures both volumes. The previous storage thresholds are 5.5 GiB for Llama or 7 GiB for Qwen, plus 2 GiB for evaluation. Each cell goes through greedy evaluation and its registered sampling phase before evidence verification and publication. Checkpoint retirement follows the owner's storage decision. A documented infrastructure failure allows one retry. Two consecutive cells lost to infrastructure stop the queue. A nonfinite H4 loss at 1e-4 produces a terminal scientific failure receipt.

## Analysis input and output

Run `python -m operations.p012.a11_addendum6_analysis --index INDEX.json --output ANALYSIS.json`. The index contains `science_commit` (the full reviewed head) and an `endpoints` object keyed by the grid arm name with an `_s17` or `_s29` suffix. Each entry supplies `greedy`, an in-scope `sampled`, or an H4 `nonfinite` record. Each record has an `archive` path relative to the index and its 64-character `sha256`. A failed upper-bound record points to the preserved `NONFINITE_LOSS.json`. For a retained H1/H2 endpoint supply only the new sampled record. Historical greedy archives are read from the frozen source index.

The analysis uses one-based odd/even positions in the immutable test file, with ties going to the lower rate. Two-seed contrasts select on per-question means over common completed rates. Both seed-specific effects use those same fold selections. The paired bootstrap resamples sorted question IDs 10,000 times with PCG64 seed 20261111. Greedy and sampled contrasts have separate classifications. Single-seed comparisons use the registered threshold. Missing prerequisites are marked pending. The output includes all 24 named predictions, full-test upper bounds, length-cap and unboxed counts, accuracy among normal endings, mean output tokens and mean logged loss for the last 64 consecutive optimizer steps. Untuned endpoints have a null training loss.
