# Amendment 11 Addendum 8 · Review A

[Protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9a5e80486c38bc9c796adfd2612bea408f902f61/audit/claude/20261212h/P012_AMENDMENT_11_ADDENDUM_8.md) · [Diff](CODE_AND_ENTRY.diff) · [Base and file hashes](BINDINGS.json) · [Checksums](SHA256SUMS)

This packet registers 26 full fine-tunes with greedy evaluation. All results here come from CPU checks or prior releases.

| Group | Student and task | Seed | Rates | Runs |
|---|---|---:|---|---:|
| M2 | Llama Instruct and Qwen Instruct on MATH | 29 | 3e-6, 1e-6 | 16 |
| E2 | Llama Instruct and Qwen Instruct on GSM8K and MATH | 17 | 3e-6 | 8 |
| E2 | Llama base on GSM8K | 17 | 1e-5 | 2 |

M2 uses L, P, K8 and R at each rate, with 5,000 evaluation questions. E2 uses exactly the 512-parent L file for 4 and 8 epochs, giving 256 and 512 updates. Each GSM8K test has 1,319 questions. The entry rejects sampling and any seed outside the row. The previous M1 and H5 seed rules remain in force.

## Evidence for review

- [Native data and models](DATA.json) records the hashes and row counts for the three training files per task, plus the three verified model revisions. [Reference recipes](SOURCES.json) bind each original archive and training manifest by hash.
- [Per-cell CLI outputs](CHECKS.json) contain both devices' identical payloads once, with the full recipe, differences, update count, input digest and greedy configuration. M2 changes only the rate and training seeds. E2 changes the epoch count and, where applicable, the rate. A zero checkpoint digest denotes a preflight placeholder.
- [CPU suite](CPU_TESTS.json) covers the allowlist, both routes, refusal of mixed-device evaluation, inclusive loss tolerance, paired comparisons, strict monotonicity and count thresholds. The shared phase entry accepts an explicit registry. The GPU transport, optimizer, scoring, sampling and bootstrap implementations are unchanged.
- [M1 replay](M1_REPLAY.json) verifies all 24 seed-17 endpoints, including both B0 archives. The two complete model views match the [published M1 analysis](../amendment11_addendum7_results_v1/m1/ANALYSIS.json), including fold choices, fixed-rate estimates, full-test selections, bootstrap intervals and draw digests.

## Reproduction

Run from the repository root with the registered CPU environment. Choose an empty scratch directory for the released training members. The native option reads the original training files and model snapshots on the execution host.

```sh
python -B -m operations.p012.a11_addendum8_review --private "$SCRATCH"
python -B -m operations.p012.a11_addendum8_analysis --m1-replay --output "$SCRATCH/replay.json"
```

For a cleared result index use `--block m2` or `--block e2` with `--index` and `--output`. M2 averages the two seeds by question and selects between 1e-6 and 3e-6 on the opposite fold. Ties take the smaller rate. The 1e-5 seed-17 scores are descriptive. Clear differences require a 3-point effect, an interval excluding zero and agreement in direction across seeds. Equivalence requires the entire interval strictly inside ±3 points. E2 joins the exact seed-17 L and R endpoints and compares both interior points to both ends by paired bootstrap. All prediction thresholds use unrounded counts.

## Execution

Both A800s retain the UUID bindings from Addendum 7. Each fit and its evaluation stay on one card. Card 0 starts with Llama M2. Card 1 may take Qwen M2 from the tail while packet B awaits review. The first loss is compared with every available reference for the same model, data digest and seed. A difference over 0.0002 stops that block. Each run checks both volumes. Only new weights become eligible for removal after publication and host reconciliation.
