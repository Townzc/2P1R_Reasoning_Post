# Amendment 11 Addendum 7 · Review A

Protocol `e1002b92` (revision 1) freezes 38 GSM8K training runs and 30 sampled evaluations. This packet contains CPU checks and replays of previously published labels. It contains no new model results.

| Block | Students | Seed | Rates in execution order | New training and greedy | Sampled |
|---|---|---:|---|---:|---:|
| H5 | Llama base, Qwen Instruct | 29 | 3e-6, 1e-6, 1e-5 | 24 | 24 |
| F1 | Llama Instruct | 17 | 3e-6 | 6 | 6 |
| T2 | Llama base, Qwen Instruct | 17 | 3e-6, 1e-5 | 8 | 0 |

H5 uses L, P, K8 and R in order within each rate. It has its own arm namespace. Seed 29 is rejected for F1 and T2, and seed 17 is rejected for H5. The original H4 entry still rejects seed 29. The A800 at physical index 0 is bound by UUID in the phase entry. A sampled request requires the completed, scored greedy packet for the same run and scientific commit.

## Review materials

- [Implementation diff](CODE_AND_ENTRY.diff) and [source hashes](BINDINGS.json) cover the execution, evidence, analysis and test changes against `78726c2c`. The generation transport, V1 implementation, training recipe factory, trainer, scoring and bootstrap are unchanged.
- [Native data receipt](DATA.json) verifies all ten registered GSM8K files from the frozen C6 order and first K original lines. The three additional files match the A8 B02, B06 and B07 training members byte for byte. Nine shapes are used here. The earlier (1024,1) file remains in the native inventory.
- [Source index](SOURCES.json) binds the original model, shape and training manifest for each comparison. [Check outputs](CHECKS.json) contain 38 independent CLI checks with data hashes, update counts, full training configurations and field differences. Absolute historical output directories are compared at the same run-relative checkpoint location. The only differing training fields are `learning_rate`, `seed` and `data_seed`. The four T2 fits at 1e-5 have no differences. A zero checkpoint digest is a placeholder in CPU checks.
- [V1 sampling comparisons](SAMPLING.json) include the original and requested settings for all 30 endpoints, identical function hashes, engine arguments and the ordered digest of 10,552 draw seeds. Sampling uses temperature 0.7, top-p 1, eight draws per question and seed 20261203 + 8 × zero-based position + zero-based draw.
- [CPU tests](CPU_TESTS.json) include parser and route rejection, inclusive first-loss tolerance, paired decisions in both directions, lower-rate ties, restricted candidates, F1 controls and the exclusion of pending or invalidated evidence.
- [H4 replay](H4_REPLAY.json) uses all 32 released seed-17 endpoints, including the two Qwen B0 archives. The per-endpoint diagnostics and both H4 greedy tables match the [Addendum 6 analysis](../amendment11_addendum6_results_v1/ANALYSIS.json), including selections, fixed-rate comparisons, full-test upper bounds, intervals and draw digests. [SHA256SUMS](SHA256SUMS) covers the packet.

## Reproduction and decisions

From the project root with the pinned CPU environment, set `A7_PRIVATE` to a private scratch directory. The first command derives the training files from the published archives and compares them with the native receipt.

```sh
python -m operations.p012.a11_addendum7_review --private "$A7_PRIVATE"
python -m operations.p012.a11_addendum7_analysis --h4-replay --output H4_REPLAY.json
python -m operations.p012.a11_addendum7_exec check h5_llama_base_gsm8k_p512_k1_e2_lr3em06 --seed 29 --private "$A7_PRIVATE"
```

For new results use `python -m operations.p012.a11_addendum7_analysis --block h5 --index INDEX.json --output ANALYSIS.json`, with `f1` or `t2` for the other blocks. The index maps each arm and seed to its science commit, review status and relative evidence files with SHA-256 digests. Unreviewed early starts remain excluded until accepted. Missing prerequisites produce a pending result.

H5 selects over the three shared rates on per-question seed means and applies each opposite-fold choice to both seeds. Sampled H5 uses seed 29 alone. Seed 17 at 3e-5 is descriptive. T2 restricts all four allocations to the same two rates. One-based odd/even positions follow the frozen file order. Ties prefer the lower rate. Intervals resample sorted question IDs 10,000 times with PCG64 seed 20261111. Directional successes require a positive difference. A reverse-direction threshold crossing also fails a prediction of no threshold crossing.

F1 uses the six frozen point forecasts and both control columns printed in section 4, with the formula evaluated from the listed coefficients also shown for precision checks. Only the six new cells enter RMSE. The sampled P comparator comes from the existing seed-17 H3 evaluation at 3e-6. F1-e requires a positive difference and an interval excluding zero. H5-a through H5-l, F1-a through F1-e and T2-a through T2-d are emitted separately.

Each new training admission checks both volumes and the same-host seed-17 reference losses when available. A discrepancy above 0.0002 stops that block. Publication and direct host verification of the evidence precede checkpoint retirement.
