# P1 and H2 result review

The single A800 produced 26 new seed-17 endpoints using the reviewed scientific checkout `7351c9bb`. The index identifies each archive, original generation and label hashes, training checkpoint manifest where applicable, and phase receipts. All 78,466 responses were matched to their scored question IDs. [Archive index](INDEX.json).

| Block | New endpoints | New responses | Phase receipts | Analysis |
|---|---:|---:|---:|---|
| P1 | 18 | 67,914 | 33 | [Small-problem ladders and original files](../amendment11_p1_s17_v1/README.md) |
| H2 | 8 | 10,552 | 16 | [Learning-rate grid and original files](../amendment11_h2_s17_v1/README.md) |

## P1

The independent audit accepted all 18 P1 endpoints and all four registered decisions. Its rescore agreed on all 60,000 MATH responses. One of the 7,914 GSM8K responses contained an arithmetic expression whose value the registered scorer accepted. The combined packet contains the same P1 files reviewed at `c6a3d4b7`. [P1 independent audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/0bd832d7f685c782cc43683c3860697e2383a0d2/audit/claude/20261203k/AUDIT_c6a3d4b7_A11_P1.md).

The two-epoch recipe changes both the number of training questions and the number of updates. The 512- and 4,096-question endpoints on each curve come from the original main grid. The Qwen MATH case also has an A800 B0 check. The P1 tables give accuracy, length-limited responses, accuracy among normally finished answers, and mean output length. [Prefix counts and hashes](../amendment11_addendum4_review_v1/DATA.json).

| Comparison | Difference and paired 95% interval (pp) |
|---|---:|
| Llama Instruct MATH, 128 − 512 | +0.76 [-0.42, +1.96] |
| Qwen Instruct MATH, 512 − 64 | +1.44 [+0.08, +2.78] |
| Qwen Instruct MATH, untuned − 512 | +9.04 [+7.64, +10.46] |
| Qwen Instruct MATH, untuned − A800 512 | +8.76 [+7.34, +10.22] |
| Llama base GSM8K, 512 − 128 | +5.38 [+3.11, +7.66] |

All four P1 predictions were met. Their distances to the registered point thresholds were 3.26, 1.06, 6.04 and 2.38 percentage points, respectively. [P1 decisions](../amendment11_p1_s17_v1/P1_ANALYSIS.json).

## H2

The eight new runs and four previously reviewed H1 runs give all twelve A800 cells. Odd and even positions in the frozen test file select the learning rate for the opposite half. Ties go to the smaller rate. The analysis also includes full-test-selected upper bounds and central-rate A800 comparisons against the old platform. [Previously reviewed H1 results](../amendment11_h1_s17_v1/README.md).

| Cross-fitted contrast | Difference and paired 95% interval (pp) |
|---|---:|
| P − L | +4.40 [+1.67, +7.13] |
| P − K8 | -1.21 [-3.71, +1.36] |
| P − R | +6.29 [+3.56, +9.02] |
| L − R | +1.90 [-0.76, +4.62] |
| K8 − R | +7.51 [+4.78, +10.31] |

H2-a unmet, H2-b unmet, H2-c met, H2-d met, H2-e unmet. [H2 decisions and per-rate contrasts](../amendment11_h2_s17_v1/H2_ANALYSIS.json).
The central-rate R replication exceeded the two-point platform tolerance. For Llama Instruct on GSM8K the H2 report gives the A800 epoch curve, the paired R′ comparison and the equal-budget contrasts. [Same-platform E1 results](../amendment11_h2_s17_v1/README.md#same-platform-e1-comparisons).

The 15 P1 checkpoints were retired individually after evidence publication. [Disk checks and individual receipt hashes](../amendment11_checkpoint_storage_v1/TRAINING_SPACE_P1.json) · [Preregistered contrasts and criteria](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9775e6ed/audit/claude/20261203e/P012_AMENDMENT_11_ADDENDUM_4.md).
