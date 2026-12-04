# B3 Addendum 5 seed-29 pre-review

The owner approved the seed-29 L, P and R replications after observing the seed-17 results. The original science and memory entry both hard-code seed 17. The two candidates below bind the new training seed and its output directories while using the previously tested memory-transfer code. [Owner-approved protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/faf95e07/audit/claude/20261203i/P012_AMENDMENT_11_ADDENDUM_5.md).

Claude accepted both candidates after 29 CPU checks and verified all 4,716 seed-17 token counts. The A800 queue binds this review to the two commits below. [Pre-review at 7df3393c](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7df3393c/audit/claude/20261203j/REVIEW_8b32c458_B3_SEED29.md).

| Component | Base | Candidate | Scope |
|---|---|---|---|
| Scientific launcher | `085f5ffc` | [8c4bce33](https://github.com/Townzc/2P1R_Reasoning_Post/commit/8c4bce33) | Add the training-seed argument and distinct training and inference directories. Read and validate the selected checkpoint at inference. [Science diff](science.patch). |
| Seed-29 training entry | `0e483b01` | [8311d86c](https://github.com/Townzc/2P1R_Reasoning_Post/commit/8311d86c) | A new entry validates the science checkout, run ID, two seed fields, batch, cutoff, dose and allocator. It invokes the original adapter's synchronous AdamW parking context and the same LLaMA-Factory entry point. [Operational diff](transport.patch). |

The original AdamW adapter rejects a training directory ending in `_s29` and requires science head `085f5ffc`. The seed-29 entry loads that exact adapter file, checks its SHA-256 and imports its optimizer hooks. Its own SHA-256 is `7a4880775af19dc0b89828ea627d2cc9d66e6db81fd9c1d2b6bf50d54586ff6c`. The memory adapter SHA-256 is `0f4a912c33a0e2c503d708e2e32e3a23a6aa7c383a963020636f62cbb02960d5`. The receipt records both hashes. Seed-17 S2 and S4 use the original science head and original training entry.

The CPU comparison used the three audited seed-17 manifests. Only `seed` and `data_seed` differ in the scientific training recipes. The registered inputs, templates, request and engine seeds, strict scorer and tolerant classifier matched. L has 128 updates. P and R each have 1,024. The gate rejected 12 mismatched training configurations and five unregistered command lines. [CPU receipt](CPU_CHECK.json) · [Reproduction script](verify.py).

The prior CUDA probe verified the original optimizer hook byte for byte on all 66 comparisons. The seed-29 execution plan checks that probe and effective host RAM of at least 32 GiB before training. Training and greedy evaluation use the same seed-29 science checkout. The six seed-17 phase receipts, original archives and baseline decision remain addressable at the audited commit. [A800 probe](../amendment11_b3_memory_review_v1/GPU_PARITY.json) · [Seed-17 audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7df3393c/audit/claude/20261203i/AUDIT_39a9662e_A11_B3.md).

Each released seed-17 choice now also has the number of generated token IDs measured on the private original. [4,716 augmented records and their source hashes](../amendment11_b3_addendum5_v1/README.md).
