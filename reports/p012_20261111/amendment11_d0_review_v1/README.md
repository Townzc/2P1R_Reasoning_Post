# A11 D0 augmented question pools

The source inventory covers the 32 C1-verified OpenMathInstruct-2 shards at revision `469216e3f46f4dacf476b382e192485ea51a143e`. The independent CPU inventory counted only the two specified source tags and deduplicated question keys after NFKC normalization and outer whitespace removal.

| Source | Raw rows | Distinct question keys before filters |
|---|---:|---:|
| augmented_gsm8k | 2,111,683 | 73,643 |
| augmented_math | 8,938,549 | 519,120 |

The CPU builder is `experiments/p012/a11_d0.py`. It preserves original shard/row order across 64 disjoint hash partitions. It excludes exact test matches, test 13-grams, and C6 eligible or holdout IDs in that order. It uses the original final-box verifier, normalized solution hashes and both C5 tokenizer families. Its training files use the unmodified problem prompt and original solution text.

For each eligible parent the first two solutions follow a shuffle seeded by the full SHA-256 integer of the key plus `p012d`, starting from sorted solution hashes. K=1 files take the first solution. Each task resets Random(20261202) on sorted keys and takes nested prefixes. The GSM8K 8192-by-2 file uses the same parents and first solutions. The power-of-two fallback and 16,384 admission floor are explicit in the task statistics.

The three CPU stages are `partition`, `filter`, and `freeze`. Run each with `python -m experiments.p012.a11_d0 STAGE --assets ASSETS --frozen C6 --work WORK` from the source root. The resulting `STATS.json` reconciles every row and question, file hashes and per-family supervised-token medians, including the original P file. The figures above precede all quality and leakage filters. Training needs the complete statistics and independent review.

## Completed CPU build

All 32 original shards passed C1 SHA-256 on the dual-A800 host. The frozen STATS.json SHA-256 is `b1ea23741eb7c8e9382e2bb12f13d9eaf0fa866216cc380a96fe2bd6255d5e75`. GSM8K admitted 73,538 parents and MATH admitted 485,343. Both ladders reach 65,536. D0 requires at least two usable solutions per parent. The original main pool required eight.

| Exclusion or kept count | Augmented GSM8K | Augmented MATH |
|---|---:|---:|
| Raw candidate rows | 2,111,683 | 8,938,549 |
| Distinct question keys | 73,643 | 519,120 |
| Exact test matches, questions / rows | 0 / 0 | 0 / 0 |
| Test 13-gram matches, questions / rows | 15 / 556 | 13,837 / 223,763 |
| Main or held-out pool matches, questions / rows | 0 / 0 | 294 / 13,150 |
| Missing or incorrect boxed answers, rows | 754 | 14,561 |
| Duplicate solutions, rows | 0 | 52 |
| Overlength solutions, rows | 0 | 12 |
| Usable solutions | 2,110,373 | 8,687,011 |
| Remaining parents below two usable solutions | 90 | 19,646 |
| Eligible parents | 73,538 | 485,343 |

Wall times on CPU were 906 seconds for partition, 746 seconds for filter, and 45.184 seconds for freeze. Partition includes waiting for each verified source shard. STAGE_TIMINGS.json records UTC boundaries. STATS.json contains all 11 file sizes in rows, hashes and supervised-token medians, plus the two main P references. For the 4,096-parent augmented file, the Qwen/Llama medians are 157/141 on GSM8K and 394/378 on MATH. The corresponding main P medians are 146/130 and 270/255.

INDEPENDENT_CHECKS.json records direct full-file digest, prefix, per-parent solution identity and supervised-token checks. ORDER_SAMPLES.json traces the first two solutions at zero-based positions 0, 511 and 4,095 in each task back to their C1 shard and row. The independent check recomputed the eligible distinct solutions and seeded order for those six questions. D training requires Claude's accepted STATS.json hash and completion of the four-cell B0 report and platform check.
