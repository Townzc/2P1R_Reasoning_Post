# Confirmatory replication on one A800

[Host inventory](verification/HOST_AT_START.json) · [Data review](../amendment11_addendum9_review_a_v1/README.md)

The opening snapshot covers 63 distinct protected checkpoint records, 39 private LogiQA streams and 358 numeric streams. The checkpoint list uses the manifest digests and expected weight bytes recorded at the Addendum 8 closeout. The shared volume holds 29 of the runs. The data volume was restoring the other 34 during this snapshot. The visible byte counts distinguish complete files from data still in transit. Raw files were checked against their completion records where present. No prior run was changed.

New weights use an isolated directory on the shared volume. At inventory time the shared volume had 40.67 GiB available. Each R fit requires 32 GiB of free space before admission. Data, working caches and numeric evidence use the data volume. Its opening free space includes space that will be used by the restore. Each new release must be checked against the host before any new weights can be retired.

C1 starts with the 20261203 Qwen Instruct GSM8K R control at 1e-5. The no-save trace and the model-export trace use the same 1,024-update schedule. Individual result tables identify their review status.

## Combined results

The [combined analysis](analysis/combined/README.md) covers 171 training fits, 288 trained checkpoints and four untuned evaluations. The [separate measurements](note1/README.md) cover 300 M1 settings including 14 verified reconstructions, four M2 prompt comparisons and 24 M3 sampling evaluations. **[Independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/REVIEW_C1_QWEN_MATH_AND_CLOSEOUT.md) passed.** The [verdict](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/VERDICT_C1_QWEN_MATH.json) covers the results at `091e729c6`.

The [January transfer](verification/RELOCATION_20270102/README.md) reproduced the 128 losses, two final shards and all 500 validation outcomes. The [retained inventory](verification/RELOCATION_20270102/RETAINED.json) and [restart history](verification/RELOCATION_20270102/RESUMPTION.md) document the earlier work. The [closeout](CLOSEOUT.json) matched all 292 host records and 288 retirement receipts.

## Reviewed GSM8K results

**None of the four fine-tuning allocations exceeded the untuned Qwen Instruct baseline on GSM8K when the prompt was selected on validation.** The untuned model answered 968 of 1,319 test questions correctly (73.39%). The two highest three-draw means were 72.23% for K8 and 72.15% for P. Their respective differences from this baseline were −1.16 points [−3.16, +0.91] and −1.24 points [−3.26, +0.81]. Both intervals include zero.

For Llama Instruct the untuned baseline was 662/1,319 (50.19%). Relative to that baseline, P gained 5.59 points [2.96, 8.21] and K8 gained 3.99 [1.31, 6.67]. The L change was +1.04 [−1.59, 3.69] and the R change was −3.34 [−6.01, −0.68].

| Student | Untuned, selected prompt | L | P | K8 | R | P − R, points [95% interval] |
|---|---:|---:|---:|---:|---:|---:|
| [Qwen Instruct](analysis/gsm8k_qwen_instruct/README.md) | 73.39% | 68.18% | 72.15% | 72.23% | 66.87% | +5.28 [3.66, 6.92] |
| [Llama Instruct](analysis/gsm8k_llama_instruct/README.md) | 50.19% | 51.23% | 55.77% | 54.18% | 46.85% | +8.92 [7.23, 10.64] |

These are greedy test accuracies. Each fine-tuned mean covers three draws with learning rates selected on validation. For the untuned comparison, [Qwen](note1/rows/base_qwen_instruct_gsm8k.json) and [Llama](note1/rows/base_llama_instruct_gsm8k.json) each used the best of three prompts on 500 validation questions. The untuned test scores are descriptive and did not enter selection. For the intervals above, average the three draw-specific differences within each question and resample 1,319 question indices with replacement 10,000 times using PCG64 seed 20261217. The limits are the 2.5th and 97.5th percentiles.

C1-a, C1-b, C1-c, C1-m and C1-o held. C1-d failed because the Llama L − R difference was +4.37 points [2.68, 6.09]. C1-e failed because the Qwen P − R sampling difference was +2.992 points, below the three-point threshold. These results passed independent review at c0ce9a5db.

## Llama Instruct on MATH

**Independent review passed at `860ec9543`.** The [three-draw results](analysis/math_llama_instruct/README.md) use 5,000 test questions per draw. Each allocation uses the rate selected on validation for that draw.

| Untuned with M2 prompt | L | P | K8 | R | P − R, pp [95% interval] |
|---:|---:|---:|---:|---:|---:|
| 31.52% | 31.32% | 32.15% | 31.33% | 31.13% | +1.01 [+0.29, +1.74] |

The five registered 95% intervals comparing final allocations lie strictly inside the registered ±3 percentage point range. L minus R was +0.19 [−0.47, +0.82] points. The P minus R interval also excludes zero, so a small positive difference and equivalence under this margin are compatible.

The untuned score uses one test pass with the validation-selected prompt. P had the highest mean, 0.63 points above this reference [−0.43, +1.69]. The intervals for all four allocations relative to this prompt-selected reference include zero. The fixed-prompt validation flag in the block table uses 151/500. Prompt comparisons are descriptive.

## Qwen Instruct on MATH

The [three-draw results](analysis/math_qwen_instruct/README.md) use validation to choose the learning rate for each allocation and draw. [Independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/REVIEW_C1_QWEN_MATH_AND_CLOSEOUT.md) passed at `7e07e8979`.

| Untuned with M2 prompt | L | P | K8 | R | P − R, pp [95% interval] |
|---:|---:|---:|---:|---:|---:|
| 54.50% | 45.92% | 45.54% | 45.05% | 45.86% | −0.32 [−1.15, +0.48] |

With the validation-selected prompt, the untuned model answered 2,725 of 5,000 questions correctly. The highest three-draw mean among the four final allocations was 45.92% for L, 8.58 points below that baseline. This prompt comparison is descriptive.

The paired L minus R difference was +0.06 [−0.57, +0.69] points. With the common rate 3e-6, the P minus R difference was +9.63 [+8.75, +10.50] points. The common-rate comparison did not determine the validation choices.

## Scope of the fixed-prompt flag

In [Qwen Instruct on GSM8K](analysis/gsm8k_qwen_instruct/README.md), the “No net gain” value of False applies only to the fixed training prompt. With the prompt selected on validation, the untuned student scored **968/1319 (73.4%)** on the test set. This [descriptive comparison](note1/rows/base_qwen_instruct_gsm8k.json) does not enter model selection.

## First control

[Original control](verification/CONTROL_ORIGINAL.json) failed before the first snapshot could have affected training. The run remains excluded. [Revised controls](../amendment11_addendum9_review_b_v2/README.md) keep the same loss tolerance and bind deterministic execution.

## Revised control and queue

The two [deterministic traces](verification/CONTROL_DETERMINISTIC.json) agree on all 128 logged losses. The maximum absolute difference is 0.0000 with a tolerance of 0.0002. Both match the S1 first loss of 0.5062. The 1,024-update run must complete, its saved state must reproduce this trace, and every snapshot must pass verification before evaluation.

The single-device [queue](../../../operations/p012/a11_addendum9_queue.py) checks the complete control receipt and all native training requests. It submits the four snapshots from the initial R fit before admitting further fits. Every completed evaluation has a [portable evidence archive](../../../operations/p012/a11_addendum9_evidence.py), score row and binding. The [collector](../../../operations/p012/a11_addendum9_publish.py) verifies the pushed objects before acknowledging a checkpoint for shard retirement. Unreleased weights remain on the host. Each deletion generates a separate receipt. The admission cutoff is the end of January 3 Pacific time. No runtime timer truncates a fit.

The first 12 fits and 21 checkpoints determine the time multiplier relative to 3.2 GPU hours. The projection scales the registered 42.9 core hours plus five hours of boundary work. The [Note 1 execution amendment](../amendment11_addendum9_review_b_v3/README.md) retains the forecast for planning and removes the former 60-hour stopping threshold. The queue computes extensions from final validation counts only.

## Evaluation inputs and storage

The [native input checks](verification/NATIVE_EVAL_INPUTS.json) cover both student revisions and all four task and model combinations. The longest rendered prompt uses 1,378 tokens. Even with a 4,096-token answer the total is within the 8,192-token context.

After a release matches the host, the [retirement procedure](verification/TOKENIZER_RETENTION.json) preserves one copy of each unique tokenizer file by SHA-256 digest. Receipts map each original filename to its digest and size. This keeps shared storage available for the next fit. The control failure and all earlier studies remain outside this procedure.

## Persisted control and native outputs

The first 1,024-update fit completed with all four checkpoint inventories. The [saved trainer state](verification/CONTROL_PASS.json) reproduces the 128-step comparison exactly. The queue verified all 240 registered requests before beginning the first evaluation.

For each acknowledged C1 model release, the host retains the private native streams in [lossless gzip form](verification/NATIVE_RETENTION.json). Before replacing any uncompressed copy, it verifies the generation digest and a byte-for-byte decompression. Each receipt lists both digests and byte counts. The same archive can be rebuilt from these files. This storage policy applies only to the current replication.

## Inventory after restoration

After restoration, the [host check](verification/HOST_AFTER_RESTORE.json) confirmed all 63 protected checkpoint manifest hashes and shard sizes, plus all 39 private and 358 numeric raw streams against their completion hashes. The data and shared volumes had 17.59 and 29.14 GiB available at that point. The first three intermediate releases and their receipts matched the host. Offline replay checked 5,457 individual responses and their labels. The 1,024-step evaluation was still running.

At completion, the [offline replay](../../../operations/p012/a11_addendum9_closeout.py) checks the full grid and the 16 first-draw decisions against the validation counts. The [host checks](../../../operations/p012/a11_addendum9_reconcile.py) reconcile the prior inventory and all published bindings and receipts. The collector writes CLOSEOUT.json and a combined analysis when these checks pass.

The [transfer to the second A800](verification/RELOCATION_20261229/README.md) reproduced all 128 losses, both final weight shards and all 500 validation decisions. The original K8 training and evaluation survived the interruption. We recovered its missing M1 measurement from the verified weights.

## Independent review and Note 1

The [review records and execution checks](verification/NOTE1_ADMISSION.json) cover packets A, B v2, B v3 and T. The reviewer accepted the first 14 C1 endpoints. Later C1 and [Note 1](../amendment11_addendum9_review_b_v3/README.md) results await independent verification. The seven descriptive predictions were drafted before results and recorded on the execution branch after the first 14 C1 endpoints and before M1, M2 or M3. The original C1 decisions and 15 predictions remain unchanged.

The [first nine fits](verification/FIRST_NINE_LOSSES.json) passed the step-one loss comparisons. Each further fit is checked against all successful fits sharing the student, task, draw and training file. The additional R control at 3e-6 runs all 1,024 updates without intermediate exports. Its full loss sequence and both final shard hashes must match the original before reconstruction measurements proceed. This replaces the previously proposed step-512 control. The matched L run is one of the eight exact replays. The extra R control receives no evaluation. The original B v2 training and evaluation workers remain pinned.

M1 retains the reviewed B v3 numerical settings throughout. During the main queue, newly evaluated weights stay on disk until the original evidence and all required measurements have been published and verified. The 60 GPU-hour threshold is advisory. The Tinker budget remains separate.
