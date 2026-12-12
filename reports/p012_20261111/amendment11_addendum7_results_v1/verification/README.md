# Addendum 7 evidence checks

At execution commit `2e7b83d74` the independent CPU recount matched **25,314 responses** across three training runs and five evaluations. [First recount](FIRST_RECOUNT.json)

| Student and task | Cell | Greedy | Sampled | First-step loss |
| --- | --- | --- | --- | --- |
| Llama Instruct, GSM8K | F1 (4096, 1, 1), seed 17 | 724/1,319 | 5,176/10,552 | 0.4926 |
| Llama base, GSM8K | H5 L, seed 29 | 198/1,319 | 1,114/10,552 | 1.0469 |
| Qwen Instruct, LogiQA | B4 L, seed 17 | 630/1,572 strict and tolerant | — | 1.1939 |

All three used a learning rate of 3e-6. Each sampled question contributed eight answers. The first-step differences for F1 and B4 were zero. H5 records its loss across the three rates for comparison after training. LogiQA had 142 capped responses, so the frozen prediction B4-g (fewer than 132) failed. The remaining B4 comparisons require further rates.

## Reproduce the counts

Run the following command from this directory using Python 3.10 or newer at a commit that includes the retirement receipts. The script needs only the standard library. A newly published cell may still be awaiting its retirement receipt.

```sh
python3 recount.py
```

The [script](recount.py) checks the evidence index, each exported file, checkpoint bindings, phase order, recorded storage and device choices, first-step checks and removal timestamps. It counts correct labels and capped generations against every numeric-task response and checks every V1 sampling seed. For LogiQA it reconstructs strict and tolerant scores from the seven allowed choice fields. This is a consistency check against the frozen labels. It does not rejudge mathematical equivalence.

On the host, the approved exporter separately reconstructed the LogiQA choice file from the original responses after weight retirement. All seven retained B3 raw-response hashes matched [the previous replay](../../amendment11_addendum7_review_b_v1/B3_EXPORT_REPLAY.json). The 30 permanent Addendum 6 entries, including 13 V1 names, and the eight earlier retirements matched their manifest and shard records.

[Packet A checkout](a-checkout.json) · [Packet B checkout](b-checkout.json) · [Packet A CPU checks](native-a.json) · [Packet B CPU checks](native-b.json) · [Device probes](GPU_PROBES.json)

## Verify the learning-rate comparisons

The [independent table checker](check_tables.py) reconstructs odd and even fold choices, ties, per-seed point estimates, held-out and full-test differences, fixed-rate comparisons and interval decisions from public labels. For each contrast it recomputes the 10,000 question draws, checks their SHA-256 digest and interpolates the two percentile bounds. It also checks the registered formula targets, M1 upper-rate triggers, B4 second-seed choices and final prediction decisions. It reads the official analysis as a comparison target. It imports no training or analysis modules and writes no results.

From the repository root with NumPy 2.5.4, pass the names of completed blocks. Omit the names after all eight reports have been published. For example, after H5 is complete run

```sh
python3 reports/p012_20261111/amendment11_addendum7_results_v1/verification/check_tables.py h5
```

Valid names are `h5`, `f1`, `t2`, `m1`, `b4_1`, `b4_2`, `b4_3` and `b4_4`. The first three B4 reports are cumulative snapshots. Only the last contributes to the final prediction count. The registered analysis remains the source for all block results.

## Final verification

The [final recount](RECOUNT.json) covers all 73 newly trained cells, with 497,118 responses. The [host checks](HOST.json) record the native archive and private LogiQA digests after weight retirement. The [operations audit](OPERATIONS.json) checks all approved source bindings, chronological phase order, per-GPU exclusions, volume admission, first-step references and retirement receipts. The [ledger](../CLOSEOUT.json) binds each endpoint to its publication and retirement commits.

[CPU rescoring](RESCORE.json) regenerated all 126 numeric label files byte for byte from public inputs and response text. It covers 476,682 fresh GSM8K and MATH responses and 64,079 earlier ones. The historical set comprises H4 greedy, H3 P at 3e-6 with both decoders, and the two reused MATH B0 endpoints. The script checks the archived hashes of the scoring, extraction and normalization code before applying the frozen scorer. In the 28-endpoint numerical snapshot at `616d982d0`, one of 36,932 greedy responses and 26 of 295,456 sampled responses received credit through the registered math-verify fallback.

Run the [recount](recount.py), [comparison checks](check_tables.py) and [label regeneration](rescore.py) from the repository root. The comparison checks require NumPy 2.5.4. The rescoring environment used math-verify 0.8.0, SymPy 1.14.0 and latex2sympy2_extended 1.10.2. All three checks run on CPU.

```sh
python3 reports/p012_20261111/amendment11_addendum7_results_v1/verification/recount.py
python3 reports/p012_20261111/amendment11_addendum7_results_v1/verification/check_tables.py
python3 reports/p012_20261111/amendment11_addendum7_results_v1/verification/rescore.py
```
