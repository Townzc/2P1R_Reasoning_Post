# T8 stage 1 · missing receipts on 26 December 2026

[Snapshot](T8_STAGE1_20261226.json) · [Released GSM8K P run](../a11_15_t8_4b_gsm8k_p_low_s17/RESULT.json)

The three clients below stopped recording progress between 22:51:01 and 22:51:05 Pacific time. All three processes were still present at capture, with no error recorded by the runner. The provider reported no corruption and returned an unknown session status for each. The cause remains undetermined.

| Seed 17, rate 1.635e-5 | Local training rows | Provider forward/backward and optimizer pairs | Provider artifacts | Local evaluation rows |
|---|---:|---:|---|---:|
| GSM8K R | 1,024 | 1,024 | One final training state, no sampler | 0 |
| MATH R | 1,018 | 1,019 | None | 0 |
| MATH P | 1,017 | 1,018 | None | 0 |

Each row is written after both futures return. The GSM8K R client has no local state receipt. Its provider checkpoint was created at 22:51:08 and occupies 875,017,958 bytes. Each MATH trace has one additional request pair. Those two requests account for 3,215 and 3,338 training tokens respectively. The traces contain no per-step loss with which to reconstruct the missing rows.

## Checks and accounting

The capture compares closed request spans in the provider's session exports to the registered batch sequence. Every training token count matches the corresponding batch. Span closure alone cannot establish the final optimizer state. The local traces also match the registered order, target counts and learning rate schedule for all 4,083 rows across the four runs. Trace hashes identify the private originals. No training examples, session identifiers or checkpoint paths appear here.

The three holds total $14.287716765 on top of $247.252683961 settled. Including the two unreturned training requests at posted rates adds $0.004829561 to the receipt-based usage estimate, within those holds. The job limit remains $280. No duplicate admission, retry, synthetic receipt, settlement of a stalled run, or change to the approved execution program occurred before this snapshot. Stage 2 requires all four stage 1 releases. Recovery is pending review.

## Checkpoint identity and cost scenarios

The provider's checkpoint list for the GSM8K R training run contains a private final state. The checkpoint path matches the local training run ID. The weights metadata confirm Qwen3.5-4B, rank 32, attention, MLP and unembedding adapters, and Adam. The training run detail endpoint alone omitted the checkpoint. This check only read metadata. It did not load the weights or verify an optimizer update.

[Cost scenarios](RECOVERY_COST_CASES.json) use the stage 1 snapshot, the original per-run estimates, and the registered 1.5× reservations. They assume that the saved GSM8K R state is usable. Stage 1 holds are already outstanding. The peak below includes the current commitments and projected serial admissions in stages 2 and 3. Future answer lengths and any new retry holds remain uncertain.

| Scenario | Estimated token cost | Projected peak including holds | First projected blocked admission |
|---|---:|---:|---|
| Original clients finish | $278.36 | $278.88 | None |
| Both MATH fits repeated, all endpoints retained | $283.44 | $283.96 | MATH L, seed 29 |
| Both MATH fits repeated, long-answer run omitted | $274.99 | $275.51 | None |

If both MATH fits must be repeated, 6,890,296 tokens from the original attempts would still count at $0.737 per million, including the two unreturned batches. The last row shows the budget sensitivity to the single long-answer experiment. That scenario would leave T8-g and T8-h untested. These projections do not authorize an omission, an additional charge or a new execution order. Storage is tracked separately.
