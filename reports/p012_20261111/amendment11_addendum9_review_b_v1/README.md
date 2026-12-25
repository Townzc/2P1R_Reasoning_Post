# Addendum 9 · C1 training and evaluation review

[Data](../amendment11_addendum9_review_a_v1/README.md) · [Code](CODE_AND_ENTRY.diff) · [Bindings](BINDINGS.json) · [Training checks](CHECKS.json) · [Endpoints](ENDPOINTS.json) · [CPU checks](CPU_TESTS.json) · [S1 replay](S1_REPLAY.json)

This packet freezes the 144 seed-17 fits and enumerates both possible boundary directions for each cell. Only the direction selected by the 20261203 final validation count can run, at most 48 further fits. A lower rate wins ties. The original 16 training configurations are checked against their Tier 1 manifests. All lengths and the original S1 first losses are bound to their files.

The single A800 starts with Qwen Instruct on GSM8K, draw 20261203, R at 1e-5. The reference stops after 128 logs on the 1,024-update schedule without exporting weights. The real R fit exports model and tokenizer at 128, 256 and 512. The two first-128 traces must agree within 0.0002, and matched L and R starts must agree with S1. Only after the gate passes can another fit start.

Every snapshot uses a single verified model load with separate validation and test calls. The four untuned models by task receive validation only. The frozen V1 generator supplies eight seeded calls per GSM8K test question at final checkpoints only. Intermediate sampled contrasts without observations stay unavailable. All selection uses validation only. Test-best agreement is retrospective. Analysis implements the nine rules and fifteen predictions of the protocol.

The one-device order begins with the Qwen GSM8K block, then Llama GSM8K, Llama MATH and Qwen MATH, with each first draw preceding the other two. The first 12 fits trigger the 60 GPU-hour reforecast. A second device can take unstarted blocks only. The queue and release transport are recorded separately. Early execution after local checks is marked pending independent review.
