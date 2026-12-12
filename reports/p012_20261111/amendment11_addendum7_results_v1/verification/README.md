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
