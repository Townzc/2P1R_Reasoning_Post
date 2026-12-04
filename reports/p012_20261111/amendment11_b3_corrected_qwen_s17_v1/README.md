# Qwen Instruct LogiQA results under the corrected B3 screen

The original registered B3-0 screen failed. Addendum 3 corrected the screen after the original labels were observed. Qwen qualified with 676/1,572 on the tolerant test and 118/235 teacher-majority pilot problems below four student successes. Llama failed the corrected test threshold. [Corrected screen and per-response records](../amendment11_b3_addendum3_screen_v1/README.md).

These Qwen2.5-1.5B-Instruct endpoints used scientific commit `085f5ffc`, seed 17, the original Amendment 10 training files, a 4,352-token training cutoff and 1,572 greedy test questions with a 4,096-token output limit. Strict scoring supplies the primary metric. [Training approval](https://github.com/Townzc/2P1R_Reasoning_Post/commit/4d71485293663349c31573229a830cc1ad1a6fd6).

| Arm | Strict correct | Tolerant correct | Finished unboxed | At length limit | Valid box / finished | Train / eval (s) | Peak train / eval (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| [L](L.zip) | 675/1,572 (42.94%) | 675/1,572 (42.94%) | 0 | 132 | 1,426/1,440 | 753.16 / 183.16 | 73,555 / 70,399 |
| [P](P.zip) | 761/1,572 (48.41%) | 761/1,572 (48.41%) | 0 | 51 | 1,507/1,521 | 4724.24 / 166.27 | 78,937 / 70,399 |
| [R](R.zip) | 729/1,572 (46.37%) | 730/1,572 (46.44%) | 3 | 70 | 1,495/1,502 | 4140.44 / 212.73 | 73,155 / 70,399 |

The first L attempt exhausted device memory during backward after 10 updates. The documented retry started from the frozen snapshot. Training times include the AdamW transfers to and from host memory. Each completed arm includes its AdamW state-transport receipt and A800 parity check. [First-attempt and CPU parity evidence](../amendment11_b3_memory_review_v1/README.md).

The A800 matched all 66 probe values byte for byte. L completed 128 updates at 5.06 seconds per update in the trainer loop and 5.88 seconds per update across the full training stage. Both measurements include the host-memory transfers. [A800 probe](../amendment11_b3_memory_review_v1/GPU_PARITY.json) · [L timing receipt](../amendment11_b3_memory_review_v1/L_TRAIN_SPEED.json).

Each archive includes the six-field choices, original input and output digests, checkpoint manifest and timing. Generated text, prompts, question text and training examples stay in the private evidence. The phase receipts preserve the original stderr JSON lines. [Routing files](routing/).

## Registered decisions under Addendum 3

| Contrast | Strict difference (pp, 95% interval) | Tolerant difference (pp, 95% interval) |
|---|---:|---:|
| P − L | +5.47 [+2.74, +8.21] | +5.47 [+2.74, +8.21] |
| R − L | +3.44 [+0.64, +6.30] | +3.50 [+0.70, +6.36] |

| Prediction | Criterion | Result |
|---|---|---|
| B3-1 | P − L reaches +3 pp and excludes zero | Met |
| B3-2 | R − L reaches −3 pp and excludes zero | Unmet |
| B3-3 | At least 95% of finished responses have a valid box in each of L, P and R | Met |
| B3-4 | L reaches 46.00% under strict scoring | Unmet |
| B3-5 | At most 10% of responses reach the length limit in each of L and P | Met |

The contrast decisions used strict scoring. The conditional S2/S4 training criterion was unmet. [Full calculations](ANALYSIS.json).

L scored 42.94% under strict scoring. The registered 46.00% threshold is three percentage points above the untuned student's tolerant score. Addendum 3 stops S2 and S4 when L falls below this threshold, including when P beats L by at least three points. [Addendum 3, section 4](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7baaf2eb/audit/claude/20261203c/P012_AMENDMENT_11_ADDENDUM_3.md).

## Batch closeout

The preceding D-M2 evaluation finished at 15:32:40 PST. Qwen L training started at 16:40:08 PST after the review and before the other B3 arms. The 3 endpoint archives cover 4,716 greedy test responses and 6 phase receipts. [Execution order, hashes and storage](CLOSEOUT.json).

All B3 weights were retained (17.33 GiB). The checkpoint volume had 34.96 GiB free and the run data volume had 22.70 GiB free at closeout.

After R was scored, the CPU archiver could not import the analysis package. We resumed the original closeout function with the frozen checkout on its Python path and verified the three existing archives. All GPU timings above come from their original runs.

The same A800 started P1's untuned Qwen × MATH evaluation at 20:42:40 PST under the approved Addendum 4 checkout. [Original phase receipt](routing/P1_handoff.json).

## Addendum 5 follow-up

After reviewing the three seed-17 results, the owner authorized seed-29 L, P and R and seed-17 S2 and S4. Addendum 5 superseded the earlier S2/S4 stopping instruction and retained the B3-4 decision. The seven-field public records for these three completed arms include output token counts from the original generation files. [Follow-up and token counts](../amendment11_b3_addendum5_v1/README.md).
