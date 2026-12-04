# Addendum 4 checkpoint retention on the A800

At 17:45 PST on December 3 the A800 held all 63 catalogued training checkpoints. The checkpoint volume had 52.31 GiB free and the evaluation/data volume had 22.75 GiB free. The B3 L preflight admitted the training run with zero retirements. The inventory uses the device of the actual weight shards, including historical checkpoint directories located on the data volume. [Native inventory](HOST_STORAGE.json) · [B3 L preflight](B3_L_DISK.json).

| Checkpoint status under the owner's policy | Checkpoint volume | Evaluation/data volume |
|---|---:|---:|
| Protected historical checkpoints | 14 | 9 |
| Historical checkpoints eligible first if space is needed | 11 | 23 |
| Historical checkpoints eligible last if space is needed | 4 | 2 |

The registry binds each run to its published evidence, training manifest, checkpoint manifest and review revision. It protects the 13 V1 checkpoints, all B3 checkpoints, all four H1 checkpoints, and the ladder runs at 16,384 or 65,536 problems. The separate V1 preflight verified all 204 checkpoint files against the original manifests. [Historical registry](STORAGE_REGISTRY.json) · [Verified V1 files](../amendment11_addendum4_review_v1/V1_LIVE_CHECKPOINTS.json).

Before each training run the host checks space on both physical volumes. The checkpoint reservation is 7 GiB for Qwen and 5.5 GiB for Llama, with 2 GiB on the evaluation volume in both cases. A trained P1 checkpoint is retired after the public Git revision and endpoint archive have been verified. If an unpublished P1 checkpoint could free the needed space, training waits for publication. If space is otherwise short, the host considers previously audited short runs first, then the final tier on the volume that needs space. It preserves optional checkpoints if the eligible files cannot accommodate the next run. It checks actual free space before launching training. [Owner's policy](OWNER_RETENTION.json) · [Review and storage table](https://github.com/Townzc/2P1R_Reasoning_Post/blob/75b14bb6/audit/claude/20261203g/REVIEW_7351c9bb_ADDENDUM4_PATHS.md).

Each retirement has a separate record with the run name, checkpoint manifest SHA-256, individual shard hashes and sizes, published evidence digest, Git revision, reason and timestamps. The host retains the result archives, logs, manifests and scoring data. [Storage implementation](../../../operations/p012/a11_checkpoint_storage.py).

For each trained P1 or H2 run the A800 reads the public execution branch, pins its Git revision, and compares the published archive, result metadata and two stderr routing receipts to the local files. The host also verifies the SHA-256 values inside the evidence before recording a publication acknowledgement. P1 then follows the separate retirement procedure. The native verifier was exercised against all four public L files at `d7b8d243`. [Public revision verification](../../../operations/p012/a11_published_checkpoints.py).

## Addendum 5 capacity forecast

At the original B3 closeout, the checkpoint volume had 34.96 GiB free. Using observed sizes, the eight H2 sets of weights are about 36.83 GiB and the five additional protected B3 training directories about 28.94 GiB. This projects a 30.81 GiB shortfall. The first eligible historical tier on the checkpoint volume holds 54.08 GiB across 11 runs. On this estimate it covers the shortfall and the 7 GiB Qwen admission threshold. Each actual admission and retirement uses the current volume readings. [Calculation and original source hashes](ADDENDUM5_FORECAST.json).
