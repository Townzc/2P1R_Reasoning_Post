# C1 transfer check on a second A800

**All three checks passed.** The owner approved the [machine-transfer protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/e2311f9fd48312792bf063429ae0f866d025b891/audit/claude/20261227d/NOTE_A800_NEW_MACHINE.md). This independent rerun has no role in selection or analysis.

| Check | Comparison to the [original packet](../../evidence/a11_c1_det_qwen_instruct_math_20261203_l_lr1em05_s17_v1.zip) | Result |
|---|---|---|
| Training loss | [128 steps](TRAIN.jsonl), matched by update number | 0 differences |
| Final weights | Full SHA-256 and byte count for each of the two shards | 2 of 2 identical |
| Validation | [500 ordered question identifiers and correctness flags](VALIDATION.jsonl) | 0 differences, 242 correct on both machines |

We used Qwen Instruct on MATH, training draw 20261203, L, learning rate 1e-5 and seed 17. The rerun used the unchanged training entry point and the validation split of the same greedy evaluator. No test predictions were generated for this check. The device was an A800-SXM4-80GB with driver 580.126.09 on both machines. The [machine-readable report](CHECKS.json) records hashes of the two device identifiers, the reference commit, software versions, inputs, weight digests and timings.

Before training, we matched 3,692 files and the event and utilization log prefixes to the deployment inventory, stop-time backup and published packets. The transfer run used separate scratch storage and a separate device registration while the data volume was copying. Training and validation generation took 0.06366 accelerator hours combined, counted in the C1 budget.

The last K8 fit on draw 20261203 at 1e-5 had completed all 1,024 updates and both main evaluations. The restored training state, both weight shards, both response streams and the score row matched the stop-time record. The M1 process left its manifest and three zero-memory samples but no completion record. We recovered M1 from the verified original weights and retained the original training and main evaluation records.

## Resumption and accounting

The [independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/32a1863ded2f8d2c3a000aa10ecf320da7740ef8/audit/claude/20261229d/REVIEW_A800_TRANSFER.md) accepted pooling the results from the two A800s. It confirmed that the only incomplete job was the K8 measurement and identified L at 3e-6 on draw 20261204 as the first new training run.

The [handover record](RESUMPTION.json) covers all 97 weight shards from 63 protected checkpoints. Each shard matched its expected size and SHA-256. We also verified the 39 private and 358 numeric output streams against their completion records.

The [revised procedure](https://github.com/Townzc/2P1R_Reasoning_Post/blob/32a1863ded2f8d2c3a000aa10ecf320da7740ef8/audit/claude/20261229c/NOTE_A800_RESUME.md) counts the interval from the first to the last memory sample of the interrupted M1 attempt. All three samples recorded zero MiB. They span 0.400 seconds. The process duration is unknown. The original files remain outside the directories scanned by the ledger.

While the data volume finished copying, the new machine recovered K8 M1, completed the second draw's L run and began P training on separate storage. The L inference engine initially failed to start because its IPC path exceeded 107 characters. It generated no answers. We shortened that path and retried the identical request once. The ledger includes the failed startup (14.807 seconds), both parts of the transfer control and the recovered measurements.

Before the P evaluation, the strict ledger contained 674 entries totaling 44.88343 GPU hours. All 664 earlier timing records matched their original digests. We independently rebuilt the four evidence archives on CPU. All four digests matched the published files. We then checked the host receipts for both weight retirements.

| Draw and run | Original evaluation | Measurements | Weight retirement |
|---|---|---|---|
| 20261203 · K8 · 1e-5 | [Binding](../../bindings/a11_c1_det_qwen_instruct_math_20261203_k8_lr1em05_s17_v1.json) | [M1](../../note1/rows/a11_c1_det_qwen_instruct_math_20261203_k8_lr1em05_s17_v1.json) | [Receipt](../../retirements/a11_c1_det_qwen_instruct_math_20261203_k8_lr1em05_s17_v1.json) |
| 20261204 · L · 3e-6 | [Binding](../../bindings/a11_c1_det_qwen_instruct_math_20261204_l_lr3em06_s17_v1.json) | [M1 and M3](../../note1/rows/a11_c1_det_qwen_instruct_math_20261204_l_lr3em06_s17_v1.json) | [Receipt](../../retirements/a11_c1_det_qwen_instruct_math_20261204_l_lr3em06_s17_v1.json) |

The host retired the two sets of weights only after verifying both main and measurement releases. This freed 12,349,790,848 bytes on the shared volume.
