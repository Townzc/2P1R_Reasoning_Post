# C1 transfer check on a second A800

**All three checks passed.** The owner approved the [machine-transfer protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/e2311f9fd48312792bf063429ae0f866d025b891/audit/claude/20261227d/NOTE_A800_NEW_MACHINE.md). This independent rerun has no role in selection or analysis.

| Check | Comparison to the [original packet](../../evidence/a11_c1_det_qwen_instruct_math_20261203_l_lr1em05_s17_v1.zip) | Result |
|---|---|---|
| Training loss | [128 steps](TRAIN.jsonl), matched by update number | 0 differences |
| Final weights | Full SHA-256 and byte count for each of the two shards | 2 of 2 identical |
| Validation | [500 ordered question identifiers and correctness flags](VALIDATION.jsonl) | 0 differences, 242 correct on both machines |

We used Qwen Instruct on MATH, training draw 20261203, L, learning rate 1e-5 and seed 17. The rerun used the unchanged training entry point and the validation split of the same greedy evaluator. No test predictions were generated for this check. The device was an A800-SXM4-80GB with driver 580.126.09 on both machines. The [machine-readable report](CHECKS.json) records hashes of the two device identifiers, the reference commit, software versions, inputs, weight digests and timings.

Before training, we matched 3,692 files and the event and utilization log prefixes to the deployment inventory, stop-time backup and published packets. The transfer run used separate scratch storage and a separate device registration while the data volume was copying. Training and validation generation took 0.06366 accelerator hours combined, counted in the C1 budget.

The last K8 fit on draw 20261203 at 1e-5 had completed all 1,024 updates and both main evaluations. The restored training state, both weight shards, both response streams and the score row matched the stop-time record. The M1 process left its manifest and three zero-memory samples but no completion record. Only that measurement needs recovery. The new host keeps the original fit and main scores.
