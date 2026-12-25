# Confirmatory replication on one A800

[Host inventory](verification/HOST_AT_START.json) · [Data review](../amendment11_addendum9_review_a_v1/README.md)

The opening snapshot covers 63 distinct protected checkpoint records, 39 private LogiQA streams and 358 numeric streams. The checkpoint list uses the manifest digests and expected weight bytes recorded at the Addendum 8 closeout. The shared volume holds 29 of the runs. The data volume was restoring the other 34 during this snapshot. The visible byte counts distinguish complete files from data still in transit. Raw files were checked against their completion records where present. No prior run was changed.

New weights use an isolated directory on the shared volume. At inventory time the shared volume had 40.67 GiB available. Each R fit requires 32 GiB of free space before admission. Data, working caches and numeric evidence use the data volume. Its opening free space includes space that will be used by the restore. Each new release must be checked against the host before any new weights can be retired.

C1 starts with the 20261203 Qwen Instruct GSM8K R control at 1e-5. The no-save trace and the model-export trace use the same 1,024-update schedule. All results await independent review.

## First control

[Original control](verification/CONTROL_ORIGINAL.json) failed before the first snapshot could have affected training. The run remains excluded. [Revised controls](../amendment11_addendum9_review_b_v2/README.md) keep the same loss tolerance and bind deterministic execution.
