# T8 recovery, Addendum 15 Note 3

[Registration](../amendment11_addendum15_review_v1/README.md) · [First recovery](../amendment11_addendum15_recovery_v1/README.md) · [Policy](RULES.json) · [Checks](CPU_TESTS.json) · [Provenance](BINDINGS.json)

**The project token ceiling stays at USD 280.** The owner's instruction for Addendum 15 specifies 280. Note 3 at `73f855583` specifies how to proceed at this ceiling. This submission needs a new `VERDICT_ADDENDUM15.json` identifying the exact commit. The first four runs remain under their existing approvals. The eleven request descriptions, order, learning rates, tokenization, holdouts, optimizer, seeds, scoring and eight decision rules are unchanged.

## What runs under this policy

| Stage | Operation | Required evidence |
|---|---|---|
| 1 | Preserve all four outcomes. Recover at most twice per job across versions. | Each attempt carries its own approval, numerical rows and charge. |
| 2 | After all four releases have settled, record the long MATH R as **not executed (budget)**. | The exclusion includes the measured ledger and the full peak forecast. No training reservation or model call is issued. T8-g and T8-h remain untested. |
| 3 | Run seed 29 on MATH then GSM8K, each in R, P, L order. | Reproduce the seed 17 holdout choice. Require every predecessor to be published and settled before admission. |

The 1.5 multiplier applies to every new fit. A temporary hold causes a wait. Later runs enter serially. No environment variable or command line option raises the cap. The CPU tests exercise the alternate 288 ceiling on disposable ledgers only. That branch keeps the 286 peak threshold. It would need a separate owner decision, a new submission and approval before use.

## Execution and replay

- The [entry point](../../../operations/p012/a11_addendum15_followup.py) checks the original science release `dae196634`, the stage 1 patch `227f0f9cd`, their approval records, the current submission and the daily price record. For GSM8K P it uses the original evidence. For a first-stage run under the first patch it delegates public verification and replay to that patch. An attempt spanning two versions keeps its own original gate. Each version must have an exact accepted verdict.
- [Early interruptions](../../../operations/p012/a11_addendum15_windows.py) require an unchanged attempt tree, the 20-minute quiet interval and read-only service checks. A failed connection before the first forward pass can repeat. A failed optimizer-state load or sampler save reloads the verified final state without an optimizer update. An empty evaluation starts from the saved sampler. A completed earlier panel must be retained. A submitted sampling call missing its reply retains the full 4,096-token allowance. An ambiguous trace, an unverified model or a third recovery blocks execution.
- The [runner](../../../operations/p012/a11_addendum15_continuation.py) retains the original SDK journal, training routine, scoring and per-job lock. It rechecks abandoned costs, the identities of all source weights, the ordered evaluation rows and the ledger. Only completed panels supply scores. The [accounting code](../../../operations/p012/a11_addendum15_limits.py) serializes all admissions and settlements on the same ledger.
- If a long fit is ever enabled under the extended policy, an interrupted fit with paid forward work and no final checkpoint is **not completed (disconnection)**. The [withdrawal receipt](../../../operations/p012/a11_addendum15_unfinished.py) preserves unscored rows and records the training cost. No second paid training attempt is allowed. The next stage checks this settlement. A saved final state can still be restored. A failed evaluation uses the registered sampler. Both an interruption and a budget omission leave T8-g and T8-h unavailable.

## Reproduction

Use the pinned T4 environment with the separate Perfetto 0.60.0 protobuf reader. The tests need the project repository and audit history. The live gate, private receipts and daily rate snapshots are checked separately. Only `run` and `recover` can submit model requests.

```sh
python -m unittest discover -s tests -p 'test_p012_a11_addendum15*.py' -v
python -m operations.p012.a11_addendum15_followup verify "$REVISION"
python -m operations.p012.a11_addendum15_followup public "$REVISION" a11_15_t8_4b_gsm8k_p_low_s17
python -m operations.p012.a11_addendum15_followup public "$REVISION" a11_15_t8_4b_gsm8k_r_low_s17
```

The [CPU evidence](CPU_TESTS.json) separates simulated interruptions and replies from the read-only check of the real GSM8K R restore. No simulated accuracy enters the experiment. The original GSM8K R recovery made zero forward or optimizer requests. Its sampler was saved after an optimizer-state load.
