# T3 interruption recovery · pending independent review

This is a separate extension to the [accepted execution](../amendment11_addendum11_t3_execution_v1/README.md). The [source hashes](CODE.json) pin the patch and identify the one accepted earlier release. The original 19 source and test files, the [request ledger](../amendment11_addendum11_t3_data_v1/REQUESTS.json), scoring and current six-job order are unchanged. This release grants no additional student fits. Thinking R remains on hold for review of the recovery patch and the seed 17 thinking L result.

## What happens after a disconnect

- [Training](../../../operations/p012/a11_addendum11_t3_resume_fit.py) saves model and optimizer state at steps 256, 512, 768 and 1,024 of an R fit. These recovery checkpoints expire in 14 days. They are never evaluated. Only final sampler weights are retained without expiry. A public receipt binds each recovery point to its step, plan, private path hash and complete prefix of losses. Restore uses the SDK operation that loads Adam state.
- [The journal](../../../operations/p012/a11_addendum11_t3_resume_io.py) requires an explicit infrastructure recovery. The original SQLite database remains read-only. The writer forks a single new database for the attempt. It verifies the complete original supervised log-probability trace, every sampling request and all saved replies before issuing replacements. An altered request, a second infrastructure retry or missing original evidence blocks continuation. A scientific failure is never grounds to retry.
- Training resumes from the last durable optimizer state. Before the first save it restarts at step 1. Discarded updates retain their public step records and their original private bytes. An outstanding forward pass is charged for its full batch. For the earlier runner a missing fit reply bounds the unknown work by the next batch following the retained steps.
- Sampling reuses the original final adapter and every received answer. For missing replies only, the prompt, seed, model, adapter, temperature, stop rule and all other parameters must match the original request hash. Each lost reply incurs the full prefill and 16,384 output tokens. The replacement incurs its returned length. A complete wave can continue normally.
- The original reservation remains in place. Before replacement work the discarded or missing calls receive a separate admission at 1.5 times their conservative cost under the same USD 280 limit. The [entry point](../../../operations/p012/a11_addendum11_t3_resume.py) reports the original cell charge, the additional debit and the combined total. Each recovered publication adds a RECOVERY.json with the missing request list or discarded training trace, exact extra admission and optimizer checkpoint receipts. Replay reads the original and recovered databases independently.
- The prior-result check accepts the exact older release 2e8b8a069aab028db5b5bcb3dfe04fe0a64ca156 for the first six jobs. It verifies the prior result files in Git and recomputes their public scores, budgets and step traces. Other releases require an explicit change. A completed result cannot be submitted again.

## Verification

The [CPU report](CPU_TESTS.json) contains 18 existing and 16 new tests with no provider calls. The [tests](../../../tests/test_p012_a11_addendum11_t3_resume.py) cover interruption, a failed save, missing responses, corrupted evidence, a missing original archive, admission failure, replay, previous releases and the separate restore check. The [integration probe](../../../operations/p012/a11_addendum11_t3_resume_probe.py) uses the registered short L inputs and synthetic service replies. The extra amounts below are simulated charges.

| Simulated interruption | Preserved | Reissued | Additional uncached USD |
|---|---|---|---:|
| Legacy training step 100 | 99 recorded steps, one uncertain batch | Train 128 steps from initialization | 0.19561875 |
| Legacy evaluation call 500 | Completed fit and 511 received replies | One lost call plus 488 still unissued questions | 0.00823325 |
| R step 300 | State at 256 | Resume at 257 and charge 44 discarded or uncertain batches | Depends on batch lengths |
| R state save at 512 | State at 256 | Resume at 257 and charge 256 discarded batches | Depends on batch lengths |

All synthetic profiles completed with an identical read-only replay. The 64-step optimizer restore check on synthetic replies matched all 128 reference losses. The [service check](../../../operations/p012/a11_addendum11_t3_resume_check.py) is separate. It requires a published short L reference and an additional training-only admission of USD 0.2494275 with USD 0.37414125 reserved. It reports both 64-step halves, all per-step loss differences and log-probability hash matches. No sampling is performed. Real-service equivalence remains to be checked.

Run the CPU suite in the isolated pilot environment. The second and third commands also need the private inputs, journals and Git history. RELEASE is the full Git revision of this extension. The verify command makes no submissions.

~~~sh
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum11_t3*.py'
PYTHONPATH=.:tests python -B -m operations.p012.a11_addendum11_t3_resume_probe
python -B -m operations.p012.a11_addendum11_t3_resume verify --cell t3_untuned --release "$RELEASE"
~~~
