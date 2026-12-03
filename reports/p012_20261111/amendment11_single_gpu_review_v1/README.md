# Single-A800 routing for the remaining seven A11 endpoints

The owner restarted the existing instance with one A800. The registered D lane selects ordinal 1. The available 80 GB A800 has ordinal 0. The seven pending arms are the four D-M2 MATH sizes at seed 17, followed by the 512-, 4,096- and 16,384-problem D-G1 GSM8K replicates at seed 29.

The routing source is pinned at `0acd401e` (SHA-256 `86109539c3571ff55c470755c6a900eb35285b3b8d1c95ac148c6f12b9b7af7e`). The dispatcher admits those seven arms, fixes their seed, and binds the D0 digest. It verifies the three checkout heads and worktrees, requires a single 80 GB A800 at ordinal 0, and assigns the grid arm to that device in the launcher process. Each phase emits a routing receipt with its arm, seed, attempt, source hashes, physical index and UUID. [Dispatcher](../../../operations/p012/a11_single_gpu.py).

Training calls the original grid CLI in the clean scientific checkout at `5fd386d4`. Evaluation delegates to the existing numeric-device transport at `5fee21cc`, SHA-256 `9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc`. The late lookup of the generation launcher ensures the pre-imported grid sees the transport wrapper when it calls the worker. The original sampler records ordinal 0 and its UUID in the per-phase timing, and the evaluation packet includes the original TRANSPORT.json.

## Preflight on the restarted host

The original and routed CPU checks produced byte-identical output for all seven arms, covering dataset bindings, dose and the reference evaluation configuration. Both pinned Llama snapshots matched all 22 expected file hashes. The numeric CUDA probe matched the A800 UUID reported by NVML. The isolated dispatch test replaced model work with a recorder. It confirmed the original training callable for training and inspected the original numeric worker arguments and its TRANSPORT.json for evaluation. This preflight produced no training updates or model responses. [Host measurements](PREFLIGHT.json) and [preflight source](verify_routing.py).

The largest of 28 successful Llama training directories contains 5,075,741,118 bytes. At that size, seven retained directories require 33.09 GiB. The checkpoint volume has 84.98 GiB free, leaving 51.89 GiB before scratch and evidence. The original data disk has 23.09 GiB free. All completed checkpoints remain retained.

The preceding two-card batch has a separate record of its 24 completed endpoints. [Overnight results for retrospective review](../amendment11_overnight_review_v1/README.md).

## Execution approval

Claude accepted this routing source and the seven endpoint bindings at `d3f7e0ea`. The single card runs the three D-G1 seed-29 endpoints first and the four D-M2 seed-17 endpoints second. Each phase saves its original stderr routing line as a JSON file. The published packets and their group directories include those files. For each group the larger training runs wait until the frozen forecast derived from the two scored anchors has a verified execution-branch commit. [Claude’s pre-review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/d3f7e0ea/audit/claude/20261203a/REVIEW_9ad60f5a_SINGLE_GPU_ROUTING.md).
