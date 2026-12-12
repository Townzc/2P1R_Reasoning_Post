# Amendment 11 Addendum 7 · Review C

The change requested in `37afa522a` under protocol revision 2 (`c19df01416128de911706b2eef6c868d68ff4135`) is limited to M1 device assignment. H5, F1 and T2 remain on card 0. B4 retains its accepted B implementation. [Source diff against B](CODE_AND_ENTRY.diff) · [Bindings](BINDINGS.json) · [CPU tests](CPU_TESTS.json) · [M1 checks](CHECKS.json) · [Route digests](ROUTES.json) · [Checksums](SHA256SUMS)

| Block | Card 0 checks | Card 1 checks | Seed | Admission |
| --- | --- | --- | --- | --- |
| H5 | 24 | 0 | 29 | Original card only, sampled |
| F1 | 6 | 0 | 17 | Original card only, sampled |
| T2 | 8 | 0 | 17 | Original card only, greedy |
| M1 fixed | 22 | 22 | 17 | Greedy only |
| M1 conditional | 8 | 8 | 17 | Strict 1e-5 maximum required |
| M1 reused B0 | 2 | 2 | 17 | Read-only checks, no new runs |

The 102 CPU checks reproduce all 38 numeric outputs from [A](../amendment11_addendum7_review_a_v1/CHECKS.json) on card 0 and all 32 M1 outputs from [B](../amendment11_addendum7_review_b_v1/CHECKS.json) separately for each device argument. GPU visibility was disabled for the checks. Each M1 series serialized to the exact bytes of the B file. The route digests use sorted compact JSON per row. Training file hashes, step counts, recipe differences and evaluation settings are unchanged. No training or generation was performed for this review.

All 131 tests passed. The six additional tests cover the allowed devices and seeds, direct grid parser, training payload integrity, greedy launch on the training device, UUID receipt, and mixed-device upper boundary. The generation transport, V1 path, conditional admission, training configuration, scoring and analysis files are unchanged from B. The [H4 replay](H4_REPLAY.json) and [B3 replay](B3_REPLAY.json) match A and B byte for byte.

## Execution scope

The numeric entry defaults to card 0. Only a registered seed-17 M1 cell can forward the alternate device argument. The entry checks the physical index against the UUID and records both. Training uses the original UUID-bound launcher. Before generation the M1 grid checks the training device against the requested index. The original transport checks CUDA against NVML on each launch. [Device probe receipts](../amendment11_addendum7_results_v1/verification/GPU_PROBES.json)

The M1 predecessor path is keyed by student, shape, learning rate, seed and attempt. It is shared by both devices. The boundary check verifies the same three greedy archives and the same scientific commit for fresh runs. A CPU test exercises this lookup with temporary entries from both routes and substituted counts. A strict 1e-5 maximum opens 3e-5 once. A tie or a missing archive blocks it.

Card 0 works forward through H5, F1, T2 and M1, starting M1 with Llama Instruct and then Qwen Instruct. Card 1 works forward through B4. After a card finishes its queue it can take the last eligible unclaimed cell from the other queue, one at a time. Card 1 takes only M1, starting from the Qwen end. Card 0 takes B4 with `--device 0`. A conditional cell must first satisfy the original trigger. Each card executes one training or generation phase at a time.

The A and B queues continue before C acceptance. Only an accepted C commit can enable the new route. A student already started under B stays on B and card 0. An unstarted M1 student runs entirely at the accepted C commit. A cell stays on the same card for training and evaluation. First-step checks, storage gates and evidence requirements remain unchanged.

## CPU reproduction

Use the private training file layout from the earlier packets. Compare the following check with its card 0 counterpart by changing only the final argument.

```sh
python -m operations.p012.a11_addendum7_exec check m1_qwen_instruct_math_p512_k1_e16 --seed 17 --private "$A7_PRIVATE" --device 1
python -m operations.p012.a11_addendum7_analysis --h4-replay --output H4_REPLAY.json
python -m operations.p012.a11_addendum7_b4_analysis --b3-replay --output B3_REPLAY.json
```
