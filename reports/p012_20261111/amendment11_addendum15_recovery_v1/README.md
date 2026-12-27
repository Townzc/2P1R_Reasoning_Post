# T8 recovery, Addendum 15 Note 2

[Original registration](../amendment11_addendum15_review_v1/README.md) · [Incident evidence](../amendment11_addendum15_results_v1/diagnostics/README.md) · [Operational rules](RULES.json) · [CPU checks](CPU_TESTS.json) · [Read-only checks](INCIDENT_CHECKS.json)

This patch needs a new `VERDICT_ADDENDUM15.json` identifying this commit. The original science revision is `dae1966348eded0da90ebbe424825b29b53349a9`. All eleven request definitions, the stage order, optimizer settings, evaluation seeds, selection, predictions and analysis remain fixed. GSM8K P already passed replay and was released at `84be4bc350d9b454fb8a380419cf274d9552b562`. Its original review remains authoritative. The recovery note is `ac3f7163fb0c813bd08819df817bbe4e142ffed9` on the audit branch.

**The effective ceiling remains USD 280.** The later owner instruction specifies 280 for T8. The recovery note cites the earlier 288 ceiling. The tests cover the proposed 288 and 286 boundaries, but the live path enforces 280. If the stage 2 forecast exceeds 280 without crossing the 286 cancellation threshold, the program waits for a budget decision before entering stage 2. The three stage 1 recoveries remain subject to the new review and the 280 ceiling.

## Recovery decisions at capture

| Original seed 17 job | Local steps | Closed training pairs | Final training state | Proposed action | Abandoned training USD |
|---|---:|---:|---|---|---:|
| GSM8K R | 1,024 | 1,024 | Yes | Load the final state, save a sampler, evaluate | 0 |
| MATH R | 1,018 | 1,019 | No | Start from the original seed and inputs | 2.496474002 |
| MATH P | 1,017 | 1,018 | No | Start from the original seed and inputs | 2.581674150 |

No evaluation had started in these three clients. Each Python main thread was waiting on a lock, an event loop was waiting in the operating system, and each client had a single TCP connection in CLOSE_WAIT with no established TCP connection. The resolver configuration changed at the same time as the loss of progress. The native thread samples do not identify a specific Python future. The durable records place GSM8K R between the final save request and its local receipt. The MATH clients were waiting for the next training pair to return. No original process was stopped for these checks.

## Safeguards

1. An original completion takes priority. Inspect the client without changing the active attempt. After acceptance, verify at least 1,200 seconds without progress, a closed provider request timeline, and the absence of a terminal result. Stop the matching stalled client only then. Confirm it has exited. Execution takes the original nonblocking per-cell lock and collects fresh evidence before charging or restoring anything. The recovery code does not send operating system signals.
2. Compare the provider trace to every batch rendered with the original tokenizer and target mask. Check the model identity, unique closed requests, order, widths, optimizer count, local training rows and final checkpoint. For GSM8K R the save starts after the final optimizer completes. The checkpoint matches the recorded provider path digest and size. Restoring it issues no training update. The old missing receipt stays absent.
3. A failed fit with no saved state retains its original directory. The trace includes one batch beyond the local log in each MATH job. Charge all provider training tokens. Publish the returned rows in `VOID_TRAIN_1.jsonl` or `VOID_TRAIN_2.jsonl` with the final evidence. The abandoned fit never supplies a sampler or a score.
4. A failed evaluation keeps its fit and sampler. A prior completed panel is reused. Repeat the entire interrupted panel with the registered seeds, recording no scores from its unfinished copy. The ledger counts returned calls and covers a submitted call missing its reply at its prompt length plus 4,096 output tokens. A closed provider export checks the call counts. After two recoveries the next interruption requires review.
5. The original jobs table, one immediate database transaction and the existing admission mutex cover the discard charge and replacement reservation. A failed reservation rolls back the transaction. A replacement fit needs 1.5 times its forecast. A restored state keeps its original hold. Each interrupted panel has its own charge. All new admissions check the daily price record and the January 4 deadline in Pacific time.
6. All four stage 1 outcomes must be released and settled before stage 2. Recalculate the projected peak from the actual ledger including discards and the frozen later estimates. Above USD 286, omit only the long run and mark T8-g and T8-h untested. In stage 3 check each hold against the effective cap. A temporary hold never causes a permanent exclusion.
7. The original public gate stays attached to each scientific request. Each patched outcome also binds its execution approval, attempt lineage, interrupted charges, evidence hashes and retained panels in `RECOVERY.json`. The replay reopens the original directories and provider exports. It checks all decoded answers, scores, token totals and settlements before release.

## Reproduction

Run the CPU tests from the repository root in the existing T4 environment. The protobuf reader uses the separate Perfetto 0.60.0 package for private traces. The tokenizer, training and scoring environments are unchanged.

```sh
python -m unittest discover -s tests -p 'test_p012_a11_addendum15*.py' -v
python -m operations.p012.a11_addendum15_recovery verify "$REVISION"
python -m operations.p012.a11_addendum15_recovery public "$REVISION" a11_15_t8_4b_gsm8k_p_low_s17
```

With the private data available, `inspect` reads provider metadata and a session export. It makes no model calls. The `replay`, `select` and `analyze` actions are offline. Only `run` and `recover` can issue model requests. The simulated replies in the CPU rehearsal are excluded from scientific results.
