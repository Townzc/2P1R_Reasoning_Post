# Qwen Instruct LogiQA results under the corrected B3 screen

The original registered B3-0 screen failed. Addendum 3 corrected the screen after the original labels were observed. Qwen qualified with 676/1,572 on the tolerant test and 118/235 teacher-majority pilot problems below four student successes. Llama failed the corrected test threshold. [Corrected screen and per-response records](../amendment11_b3_addendum3_screen_v1/README.md).

These Qwen2.5-1.5B-Instruct endpoints used scientific commit `085f5ffc`, seed 17, the original Amendment 10 training files, a 4,352-token training cutoff and 1,572 greedy test questions with a 4,096-token output limit. Strict scoring supplies the primary metric. [Training approval](https://github.com/Townzc/2P1R_Reasoning_Post/commit/4d71485293663349c31573229a830cc1ad1a6fd6).

| Arm | Strict correct | Tolerant correct | Finished unboxed | At length limit | Valid box / finished | Train / eval (s) | Peak train / eval (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| [L](L.zip) | 675/1,572 (42.94%) | 675/1,572 (42.94%) | 0 | 132 | 1,426/1,440 | 753.16 / 183.16 | 73,555 / 70,399 |
| [P](P.zip) | 761/1,572 (48.41%) | 761/1,572 (48.41%) | 0 | 51 | 1,507/1,521 | 4724.24 / 166.27 | 78,937 / 70,399 |

The first L attempt exhausted device memory during backward after 10 updates. The documented retry started from the frozen snapshot. Training times include the AdamW transfers to and from host memory. Each completed arm includes its AdamW state-transport receipt and A800 parity check. [First-attempt and CPU parity evidence](../amendment11_b3_memory_review_v1/README.md).

Each archive includes the six-field choices, original input and output digests, checkpoint manifest and timing. Generated text, prompts, question text and training examples stay in the private evidence. The phase receipts preserve the original stderr JSON lines. [Routing files](routing/).
