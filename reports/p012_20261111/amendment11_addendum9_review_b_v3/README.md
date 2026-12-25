# C1 review B v3 · Addendum 9, Note 1

**Pending independent review.** This packet extends [B v2](../amendment11_addendum9_review_b_v2/README.md). All original C1 training requests, the validation rule, test evaluation and 15 original predictions remain bound to B v2 at `045c27ce9eb8794df9bc498198eb8d8eadd26226`. The new [seven predictions](PREDICTIONS.json) and [prior inventory](BEFORE_NOTE.json) were recorded in `a7b4ce8e27439d99503c047f4291b98e6fbe4a9e` before running these measurements. The original scores for those 14 snapshots were already available. No measurement below can change a C1 decision.

## Execution and provenance

The subsequent execution amendment removes the 60 GPU-hour stopping threshold. The original forecast is still computed after the first 12 fits. It excludes the additional measurements and the eight exact reconstruction runs. The existing date cutoff, admission checks, validation rule and independent review holds remain in force. The earlier budget field in the prediction snapshot is historical.

Of the first eight fits, the two R fits contributed four snapshots each. The other six fits contributed one each. All 14 checkpoints had been retired before the note, across the 1e-5 and 3e-6 rates in Qwen Instruct GSM8K draw 20261203. Their original C1 evidence and failure records are immutable. The [reconstruction worker](../../../operations/p012/a11_note1_rebuild.py) uses a separate directory, the exact B v2 launcher and checked copies of the inputs. It compares the full logged training trajectory and every individual safetensors shard with the previous release. A mismatch cannot supply M1. Only measured replay files that match the published originals and have a separate verified release are eligible for retirement. The original C1 scores remain the only ones used for selection.

## M1 · Token accuracy

The [HF teacher-forcing implementation](../../../experiments/p012/a11_note1_m1.py) scores the shared redraw prefix and the first holdout solution at every C1 snapshot including extensions and intermediate R snapshots. For each untuned student and task it scores all three redraws and reuses the identical holdout measurement across those draws. This adds no independent holdout data. Each token target is compared to the preceding logit's argmax. Float32 cross-entropy is summed in float64. Aggregation divides sums by the total number of supervised tokens. No prompt, solution or raw token sequence is published for M1.

The [Qwen](MASK_qwen_SUMMARY.json) and [Llama](MASK_llama3_SUMMARY.json) CPU checks compare every input ID, attention position and label with the installed LLaMA-Factory training processor across 8,144 encodings. They include the native terminators. The [verifier](../../../operations/p012/a11_note1_verify.py) reconstructs these mask digests row by row before retirement.

## M2 and M3 · Descriptive evaluation

The [evaluation checks](EVAL_CHECKS.json) cover four untuned prompt comparisons and all 24 final MATH endpoints. M2 uses the C1 untuned validation evidence for prompt a, generates b and c, freezes the first highest validation count in a/b/c order, and runs only that winner on test. The third prompt uses a literal single backslash before boxed. Its winner is used only for this prompt comparison. Scoring remains the C1 last-boxed rule. M3 uses [one published seed per question](M3_SEEDS.json), temperature 0.7, and the V1 single-draw path. Only final 3e-6 weights qualify.

The [separate analysis](../../../operations/p012/a11_note1_analysis.py) uses the registered three-draw pooling and paired question bootstrap. N3-b compares the point estimate to the inclusive bounds and reports the interval separately. Missing inputs leave the affected predictions unresolved.

[Source changes](CODE_AND_ENTRY.diff) · [Source hashes](BINDINGS.json) · [CPU verification](CPU_TESTS.json) · [C1 results](../amendment11_addendum9_results_v1/README.md)
