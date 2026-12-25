# S1 and S2 execution and CPU replay

Addendum 11 section 1 narrows this full fine-tuning queue to 39 registered requests. S1 has 12 mandatory fits if admitted by the block budget. S2 adds 27 conditional fits. The overall A800 plan is 55 hours and the limit is 62. The outer scheduler owns the device lock, block budget, deadline, approved revision and authenticated publication. This queue runs one admitted block at a time.

## Reproduce the CPU check

Run from the repository root with Python 3.11 or 3.12.

```sh
python -B -m operations.p012.a11_addendum10_queue simulate
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum10_run.py'
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum10_queue.py'
```

The first command emits [FLOW_CHECKS.json](FLOW_CHECKS.json). It reads the actual [registration](REQUESTS.json) and historical test order. Scores and model lifetimes are simulated. No model, GPU, network or private input is needed. The three repeating validation cases test a lower-rate tie, a replacement followed by a tie, and a final-rate win.

| Block | Fits | Validation runs | Full greedy tests | Largest number of live models |
| --- | ---: | ---: | ---: | ---: |
| S1 | 12 | 0 | 12 | 1 |
| S2 if admitted | 27 | 27 | 9 | 2 |

## Execution

The entry point is `operations.p012.a11_addendum10_queue.run_block(block, HostBackend(), s1_rows=...)`. The result contains the eligibility decision, all analysis rows, selection decisions and retried request IDs. S2 eligibility uses the fixed Llama Instruct MATH N32 comparison in section 5 as directed by section 10. A gain of 150 correct out of 5,000 over the two-epoch control is sufficient. The point threshold is 683 correct for the sixteen-epoch fit. N16 outcomes never select this gate.

Each worker loads one registered request. The C1 deterministic environment and pinned LLaMA-Factory recipe use seed 17, batch eight, cosine learning rates, the native problem and solution columns, and no intermediate saves. Input hashes and full token lengths are checked before training. S1 step one is compared with the historical P1 trainer state at absolute tolerance 0.0002. The same student on identical training bytes must reproduce step one exactly across rates and epochs. A scientific failure halts the block. A recognized infrastructure failure may retry once across all phases of that fit. Separate attempt directories retain the initial evidence and timing.

S1 opens only the full test split. S2 processes each draw and training shape in ascending learning rate order. Only the incumbent and the new challenger can be live together. After each validation, the higher correct count wins and ties favor the lower rate. The losing checkpoint enters publication immediately. The next phase waits for its verified retirement. The winner is tested once after all three validations and a persisted decision. The test worker independently rereads the validation counts before opening the test split. No loser has test outputs. Each greedy answer uses the existing OMI-2 scorer. The box indicator is successful extraction of the final balanced nonempty box, including nonnumeric GSM8K answers. Generation is capped at 4,096 tokens. There is no sampling or teacher-forcing measurement.

## Evidence lifecycle

The isolated job and training directories are `a10` and `training/a10` under the C1 workspace. Evaluation uses the frozen C1 holdout and test files. The issuer writes `archive/<run_id>.zip` and then atomically publishes `completed/<run_id>.json`. Each archive binds the exact training request, optimizer trace, first loss, checkpoint inventory, decision, timings, generated text and token IDs, score records and analysis row. Prompt token sequences are replaced by lengths and hashes. Private training text, input files, host logs and model weights stay on the host.

The collector calls `verify_packet(archive_bytes, signal)` and publishes the ZIP, row and signal. After checking the pushed Git objects with the C1 publication verifier, it invokes the following host command with the public proof.

```sh
python -B -m operations.p012.a11_addendum10_queue retire RUN_ID COMMIT ZIP_SHA256 ROW_SHA256
```

The host checks the archive, native evidence and all checkpoint files before unlinking only the registered model shards. The immutable receipt in `receipts/<run_id>.json` records the public revision, hashes, shard list and reclaimed bytes. Repeated identical acknowledgements return the existing receipt. A conflicting acknowledgement or a changed file aborts retirement. A partial unlink is recoverable only after the original intent has been published on the host.
