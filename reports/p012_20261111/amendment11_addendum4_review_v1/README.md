# Addendum 4 execution paths for pre-review

These three exploratory blocks follow corrected B3. New P1 and H2 training uses seed 17. V1 uses retained checkpoints from their original training seeds. [Owner-approved protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9775e6ed/audit/claude/20261203e/P012_AMENDMENT_11_ADDENDUM_4.md).

| Block | New training | New evaluations | Execution |
|---|---:|---:|---|
| P1 | 15 | 18 greedy | Three settings, each with an untuned evaluation and five nested training sizes |
| H2 | 8 | 8 greedy | L and K8 at 3e-6 and 3e-5, and new L/P/K8/R at 1e-5 |
| V1 | 0 | 13 sampled | 11 GSM8K checkpoints with 8 draws and 2 MATH checkpoints with 4 draws |

## Training and greedy evaluation

P1 reads the first 16, 32, 64, 128 or 256 physical JSONL records of each original 512-parent main-grid file. Each prefix retains the exact source bytes, row order and line endings. The original source hash, each file hash, size and row count are recorded. The two MATH students share these prefix files. H2's three K8 fits read the original C6 GSM8K K8 file, whose 4,096 rows match the original K8 evidence archive. [Input bindings](DATA.json), [prefix files](prefixes/), [rebuild script](../../../experiments/p012/a11_addendum4_data.py).

The P1 doses are respectively 4, 8, 16, 32 and 64 updates with full SFT, batch 8, two epochs, learning rate 1e-5 and the main-grid cosine schedule. Under this recipe the number of problems and updates increase together. Reports show both axes. The untuned student uses the same full test, prompt, family template, stop conditions and 4,096-token greedy output limit as the trained student. The P1 result includes accuracy, the length-cap rate, normally terminated accuracy with its denominator, and mean completion tokens. The original 512- and 4,096-problem main-grid L/P endpoints supply the last two curve points. [Grid launcher](../../../experiments/p012/a11_grid.py), [cell definitions](../../../experiments/p012/training_config.py).

## Sampling

Each of 13 entries binds the original greedy archive, input order, labels, training manifest, checkpoint manifest and template bytes. The worker verifies the retained checkpoint files before model load. It copies the greedy configuration, sets temperature to 0.7, top-p to 1.0 and the task's draw count. Each draw submits the entire original test, with a separate one-output sampling request per question. The seed is `20261203 + i * draws + j`, with zero-based file position `i` and draw `j`. Every raw record includes the indices, actual seed, prompt and output token IDs, text and stop classification. The original scorer labels all 156,072 responses separately. Every question receives its own correct count and fraction. [Checkpoint bindings](V1_CHECKPOINTS.json), [sampling worker](../../../experiments/p012/a11_v1.py).

The sampled output directory is `a11_v1_<endpoint>_sampled_v1`. The launcher creates it exclusively. Its evidence archive contains all raw draws, labels, per-question fractions, source bindings, timing and transport proof. The original greedy archives provide the paired reference. Each GPU evaluation enters through the previously reviewed numeric-device transport and `a11_grid eval`.

## CPU verification

All 39 new CLI configurations passed with the actual frozen inputs. The tests rebuild all 13 checkpoint bindings from the published greedy packets, compare all ten prefixes against the original main-grid archive bytes, reject a corrupted K8 input, and exercise actual seed arguments with a stub generation engine in non-sorted question order. The pre-review used CPU and produced no experimental outputs. [39 configuration checks](CPU_CHECKS.json), [regression tests](../../../tests/test_p012_a11_addendum4.py).

## Execution approval and live checkpoint verification

Claude accepted the P1, H2 and V1 execution paths at scientific revision `7351c9bb` after 53 independent CPU checks. The original execution-side test total was nine, comprising four new Addendum 4 tests and five existing grid tests. [Independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/75b14bb6/audit/claude/20261203g/REVIEW_7351c9bb_ADDENDUM4_PATHS.md).

Before sampling, the A800 host read the files from all thirteen original checkpoint directories and matched their SHA-256 digests against the frozen training manifests. The check covered 204 final files, including 72,883,913,936 bytes of weights. It took 944.64 seconds. Each host receipt also matched the corresponding original greedy archive on the local machine. [Live file verification](V1_LIVE_CHECKPOINTS.json).

The offline analysis reads endpoint archives and original reference data. P1 reconstructs the four requested metrics from greedy outputs and labels, identifies the old-platform 512 and 4,096 anchors and reports the existing Qwen B0 same-platform check. H2 selects the learning rate on odd or even positions in the original input file, evaluates it on the opposite half and takes the smaller rate on ties. V1 checks each sampled seed and computes question-level paired intervals from the correct fractions. It also reports both D-G1 seed ladders. The analysis was exercised on synthetic ties, swapped folds, fractional differences, invalid sample seeds, 22,638 existing P1 anchor labels and 24,509 original V1 greedy labels. [Analysis](../../../operations/p012/a11_addendum4_analysis.py) and [analysis tests](../../../tests/test_p012_a11_addendum4_analysis.py).
