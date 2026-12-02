# A11 D0 augmented question pools

The source inventory covers the 32 C1-verified OpenMathInstruct-2 shards at revision `469216e3f46f4dacf476b382e192485ea51a143e`. The independent CPU inventory counted only the two specified source tags and deduplicated question keys after NFKC normalization and outer whitespace removal.

| Source | Raw rows | Distinct question keys before filters |
|---|---:|---:|
| augmented_gsm8k | 2,111,683 | 73,643 |
| augmented_math | 8,938,549 | 519,120 |

The CPU builder is `experiments/p012/a11_d0.py`. It preserves original shard/row order across 64 disjoint hash partitions. It excludes exact test matches, test 13-grams, and C6 eligible or holdout IDs in that order. It uses the original final-box verifier, normalized solution hashes and both C5 tokenizer families. Its training files use the unmodified problem prompt and original solution text.

For each eligible parent the first two solutions follow a shuffle seeded by the full SHA-256 integer of the key plus `p012d`, starting from sorted solution hashes. K=1 files take the first solution. Each task resets Random(20261202) on sorted keys and takes nested prefixes. The GSM8K 8192-by-2 file uses the same parents and first solutions. The power-of-two fallback and 16,384 admission floor are explicit in the task statistics.

The three CPU stages are `partition`, `filter`, and `freeze`. Run each with `python -m experiments.p012.a11_d0 STAGE --assets ASSETS --frozen C6 --work WORK` from the source root. The resulting `STATS.json` reconciles every row and question, file hashes and per-family supervised-token medians, including the original P file. The figures above precede all quality and leakage filters. Training needs the complete statistics and independent review.
