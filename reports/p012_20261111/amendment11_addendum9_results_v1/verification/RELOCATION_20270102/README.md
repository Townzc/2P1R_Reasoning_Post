# C1 transfer check on January 2

**All three checks passed.** The replacement instance reported the same physical A800 identifier and driver as the preceding instance. We repeated the [approved transfer check](https://github.com/Townzc/2P1R_Reasoning_Post/blob/e2311f9fd48312792bf063429ae0f866d025b891/audit/claude/20261227d/NOTE_A800_NEW_MACHINE.md) in separate storage before restarting the queue. The check contributed no observations to model selection or analysis.

| Check against the [original run](../../evidence/a11_c1_det_qwen_instruct_math_20261203_l_lr1em05_s17_v1.zip) | Result |
|---|---|
| [Training loss](TRAIN.jsonl) | All 128 updates matched. |
| Final model | Both weight shards matched in length and SHA-256. |
| [Validation](VALIDATION.jsonl) | All 500 ordered question identifiers and correctness flags matched. Both runs scored 242/500. |

The control used Qwen Instruct on MATH, draw 20261203, allocation L, learning rate 1e-5 and seed 17. It used the original training and greedy evaluation programs. We evaluated only the validation split. The [machine-readable record](CHECKS.json) includes the source commit, software versions, device identifier digests, input and weight digests, and the timing records.

## Restart and accounting

Before the control, we verified 3,861 files, the prefixes of two append-only logs and the two student models. The active queue had 153 completed fits and 265 evaluations. We matched the four evaluation and Note 1 packets for the preceding R fit at 3e-7 on draw 20261204 to their published archives. The host confirmed all four retirements before the next fit, L at 1e-5 on that draw. The separate retained inventory was still copying when training resumed.

The first validation engine startup failed while loading a compiled library from a mount that disallowed executable mappings. It produced no answers. We moved the compilation cache to a local temporary directory and repeated validation with the same weights. Training ran once.

| Accelerator process | Seconds charged |
|---|---:|
| Training | 131.263 |
| Failed validation startup | 32.479 |
| Validation generation | 93.532 |
| Total | 257.275 |

The cumulative C1 and Note 1 charge including this check was **49.56321 of 62 GPU hours** at restart. The 730 timing records include the failed startup once. The figure excludes CPU scoring and time spent waiting for publication.
