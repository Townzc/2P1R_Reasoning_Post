# Addendum 17 · MATH R interruption on 29 December 2026

**Paused before the first evaluation.** The first run returned 862 of 1,024 updates and then raised `RequestFailedError`. The provider listed neither a training checkpoint nor a sampler checkpoint. The last 162 updates cannot be run in isolation under the [accepted protocol](../../amendment11_addendum17_review_v1/README.md). The other three runs have not started. No score, decision or completed run is reported here.

[Diagnostic record](MATH_R_STOP_20261229.json) · [Registered forecast](../../amendment11_addendum17_review_v1/FORECAST.json) · [Admission rules](../../amendment11_addendum17_review_v1/RULES.json)

## Training evidence

Two independent downloads of the provider trace were byte-identical. The trace has 1,726 spans with 1,725 distinct request IDs. It includes one model creation, 862 ordinary forward/backward spans, 862 optimizer spans and one extra `FwdBwdRequest [IN-FLIGHT]` marker. The marker follows the ordinary forward/backward span at step 34 and precedes its optimizer call. It lasts 1,000 ns and repeats all annotations of that forward/backward span, including its request ID and 3,719 tokens.

The [reviewed trace check](../../../../operations/p012/a11_addendum15_receipts.py) rejects both unmodified exports with `Trace identity mismatch`. It requires each request ID to occur exactly once. This is a separate issue from the later worker failure, whose cause remains undetermined. No recovery receipt was issued.

For diagnosis only, the ordinary spans were compared in memory with the registered batches. All 862 request pairs match the local training prefix. Re-rendering the inputs confirmed the batch order and token counts. The learning rates and losses passed the local row checks. Both the ordinary forward/backward spans and the provider's provisional usage report account for 2,966,764 training tokens, with no additional charge visible for the marker. There were no evaluation requests. The originals remain private and unchanged.

## Cost and admission check

| Quantity | USD |
|---|---:|
| Settled before Addendum 17 | 281.313119047 |
| Current open hold for MATH R | 4.993989366 |
| Interrupted training within that hold, at 0.737 per million tokens | 2.186505068 |
| Projected settled amount if the interrupted fit is closed | 283.499624115 |
| Projected total with a replacement MATH R hold | 288.493613481 |
| Excess over the approved 288 limit | **0.493613481** |

The original hold remains open. A dry run of the [reviewed budget transaction](../../../../operations/p012/a11_addendum16_limits.py) on an in-memory copy of the ledger rejected the replacement hold. The simulation charged the interrupted fit once, released its hold in the copy and rolled back when the new hold failed. The live ledger did not change.

Completing all four runs from scratch at the registered forecasts would require another 6.373808720 USD for training and sampling. It would bring cumulative use to 289.873432835 USD. The highest projected amount including active holds would be 290.084889707 USD at MATH L. These projections exclude storage, use the original order and assume no further interruptions.

No retry, settlement, change to the runner or reordering took place. The [accepted packet](../../amendment11_addendum17_review_v1/) and private attempt are intact.
