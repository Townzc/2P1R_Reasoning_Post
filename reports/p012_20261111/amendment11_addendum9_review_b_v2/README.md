# Addendum 9 · C1 deterministic control

The [original paired control](../amendment11_addendum9_results_v1/verification/CONTROL_ORIGINAL.json) failed. Step 1 matched S1 at 0.5062. The two trajectories first exceeded the tolerance at step 2, before any snapshot, with 102 exceedances in 128 updates and a maximum difference of 0.0096 at step 82. No evaluation started. This comparison cannot isolate the effect of saving weights.

This revision sets deterministic FlashAttention and cuBLAS controls before Python imports, enables deterministic PyTorch algorithms and cuDNN, and uses a fresh run namespace. It preserves the initial failure. Both control paths and every subsequent fit use the same settings. The gate remains 0.0002 at every step. The data, seed, learning rates, optimizer, training schedule and inference settings stay fixed.

The trainer serializes an immutable intermediate snapshot to memory before the next update. A single background worker copies those files to the dedicated shared directory while training continues, verifies each digest and clears the temporary buffer. Every copy must finish successfully before evaluation. The full fit writes its final weights directly to the shared volume.

[Original rules and sources](../amendment11_addendum9_review_b_v1/README.md) · [Revision](CODE_AND_ENTRY.diff) · [Checks](CHECKS.json) · [Endpoints](ENDPOINTS.json) · [CPU tests](CPU_TESTS.json) · [S1 replay](S1_REPLAY.json)
