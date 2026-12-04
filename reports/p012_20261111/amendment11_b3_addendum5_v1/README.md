# B3 Addendum 5

The owner authorized two follow-ups after observing the seed-17 L, P and R results. Block A repeats these three arms with training seed 29. Block B compares S2 and S4 at seed 17 against the original arms. The original strict L accuracy was 42.94%, below the B3-4 threshold of 46.00%. P exceeded the untuned student's tolerant baseline by 5.41 percentage points and R exceeded it by 3.44 points. Addendum 5 supersedes the earlier stopping instruction and retains the B3-4 decision. [Addendum 5](https://github.com/Townzc/2P1R_Reasoning_Post/blob/faf95e07/audit/claude/20261203i/P012_AMENDMENT_11_ADDENDUM_5.md) · [Independent audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7df3393c/audit/claude/20261203i/AUDIT_39a9662e_A11_B3.md).

## Output lengths in the audited seed-17 runs

| Arm | Greedy answers | Total generated tokens | Mean per answer | Minimum | Maximum |
|---|---:|---:|---:|---:|---:|
| [L](seed17/L_choices.jsonl) | 1,572 | 1,670,633 | 1,062.74 | 258 | 4,096 |
| [P](seed17/P_choices.jsonl) | 1,572 | 1,495,131 | 951.10 | 417 | 4,096 |
| [R](seed17/R_choices.jsonl) | 1,572 | 2,087,852 | 1,328.15 | 433 | 4,096 |

For each response, `output_tokens` is the length of the original inference engine's generated token-ID list. The records contain the six previously released values and this integer. All 4,716 records matched their original question ID, draw index and six-field public row. Every length-limited response had exactly 4,096 output tokens. The manifest binds the new files to the previous public archives and private generation hashes. [Source bindings](seed17/TOKEN_MANIFEST.json) · [Token-count extraction](../../../operations/p012/a11_b3_output_tokens.py).

Among completed answers, the 99th percentile was 1,925 tokens for L, 2,497 for P and 3,661 for R. L finished only 12 answers longer than 2,000 tokens and reached the 4,096-token limit on 132. R finished 208 answers longer than 2,000 tokens and reached the limit on 70. These counts describe how the lengths are distributed. Establishing what happened within a capped answer would require its text. [Independent length analysis](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7df3393c/audit/claude/20261203j/REVIEW_8b32c458_B3_SEED29.md).

Claude independently reproduced letter extraction on the 117 publicly readable generations from the original 7,944 screening answers. For the remaining 7,827 screening answers and the trained endpoints, the public materials support code review, hash checks and downstream recomputation from extracted choices. [Audit correction](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7df3393c/audit/claude/20261203i/AUDIT_39a9662e_A11_B3.md).

## Seed-29 L memory admission

The CUDA probe repeated all 66 byte-for-byte checks successfully. Before the first L fit, the container had 7.98 GiB available against the 32 GiB requirement, and the launcher stopped before creating a training directory. The host was holding 111.26 GiB of file cache in the container. A read-only cache advisory on the eight completed H2 weight shards released their cached pages. At the successful training admission the available capacity was 44.90 GiB. The existing queue started the first L fit from its frozen initialization with the approved science and training entry. [Initial measurement](preflight/L29/L29_RAM_STOP.json) · [Cache advisory](preflight/L29/L29_FILE_CACHE_H2.json) · [Admission](preflight/L29/routing/L29_HOST_RAM.json) · [A800 probe](preflight/L29/GPU_PARITY.json) · [Training route](preflight/L29/routing/L29_train.json).

## Seed-17 paired comparisons

| Difference | All 1,572, strict (pp) | Both finished | Both finished, strict (pp) | Both finished, tolerant (pp) |
|---|---:|---:|---:|---:|
| P − L | +5.47 [+2.74, +8.21] | 1406 | +2.92 [+0.07, +5.76] | +2.92 [+0.07, +5.76] |
| R − L | +3.44 [+0.64, +6.30] | 1390 | +2.23 [-0.65, +5.18] | +2.23 [-0.65, +5.18] |
| P − R | +2.04 [-0.76, +4.83] | 1465 | +1.91 [-1.02, +4.85] | +1.84 [-1.09, +4.78] |

Each interval is a registered 95% paired bootstrap over question IDs. In the P − R comparison, one additional tolerant R answer was correct among the 1,465 questions both arms finished. The independent audit used tolerant scoring for its both-finished column. [Scores and both definitions](SEED17_ANALYSIS.json) · [Audit calculation](https://github.com/Townzc/2P1R_Reasoning_Post/blob/faf95e07/audit/claude/20261203i/audit_a11_b3_final.py#L143-L145).

## Follow-up results

- [Block A endpoints, paired intervals and registered decisions](A_RESULTS.md).
- [Block B endpoints, paired intervals and registered decisions](B_RESULTS.md).
