# Addendum 8 · Verification

[Results](../README.md) · [Execution ledger](../CLOSEOUT.json) · [Operations](OPERATIONS.json) · [Host checks](HOST.json)

| Packet | Scientific commit | Review | CPU tests | Device checks | Host sources |
| --- | --- | --- | --- | --- | --- |
| A | [39337ea243bc](https://github.com/Townzc/2P1R_Reasoning_Post/commit/39337ea243bcc2fdee166da827f05172081c2d49) | [Accepted](https://github.com/Townzc/2P1R_Reasoning_Post/blob/2f1923614147681d77ee98eb0a2752a61938ddbb/audit/claude/20261212i/VERDICT_ADDENDUM8_A.json) | 139 | 52 | [87 files](a-checkout.json) |
| B | [12deec33d9f8](https://github.com/Townzc/2P1R_Reasoning_Post/commit/12deec33d9f83ca4728e2a2dca2770f439f60644) | [Accepted](https://github.com/Townzc/2P1R_Reasoning_Post/blob/71439ff56a04af4491169591e963485b2f535422/audit/claude/20261212j/VERDICT_ADDENDUM8_B.json) | 148 | 40 | [114 files](b-checkout.json) |
| C | [4b02471d4dc3](https://github.com/Townzc/2P1R_Reasoning_Post/commit/4b02471d4dc3932a9f0bb33c7307e4d2bd5f72dc) | [Accepted](https://github.com/Townzc/2P1R_Reasoning_Post/blob/45f031c3269a6b582e9d90c3b165904bd24f14c0/audit/claude/20261212k/VERDICT_ADDENDUM8_C.json) | 155 | 60 | [99 files](c-checkout.json) |

The audit branch was checked on a five-minute schedule. The final operations snapshot records 163 attempts and 0 fetch errors. [Packet A](native-a.json), [packet B](native-b.json) and [packet C](native-c.json) bind each check output to the device and scientific checkout.

The [device 0 probe](GPU_PROBE_0.json) and [device 1 probe](GPU_PROBE_1.json) compare CUDA and NVML UUIDs. Every trained endpoint records the first loss, storage admission and phase-specific route. Each retirement receipt binds the original checkpoint manifest to the public evidence commit and records each removed shard.

## Reproduction

The approved programs reproduced 8 block analyses byte for byte. A separate NumPy implementation reconstructed 306 comparisons across the snapshots, including repeated comparisons in cumulative L2 reports. It verifies fold choices, fixed-rate and full-test contrasts, paired bootstrap draw digests and prediction decisions.

The standard-library [recount](RECOUNT.json) verified 417,464 responses. [Rescoring](RESCORE.json) regenerated 120 numeric label files from public responses. The 541,836 rescored responses include 146,380 historical responses from 44 archives. LogiQA was checked through its strict and tolerant letters and verified against the private exporter on the host.

Across 24 S5 fits, decoding settings matched [V1 and H5](../../amendment11_addendum8_review_c_v1/SAMPLING.json). Each fit reused the same 1,319 prompts and 10,552 draw seeds as the H5 Qwen reference. The [closeout check](CLOSEOUT_CHECK.json) includes the hashes of the ordered prompt tokens, seeds, chat template and inputs.

Public numeric archives use the fixed project checkpoint names, repository-relative templates and portable worker commands. Machine-specific logs and configuration files remain on the host. Each endpoint receipt lists the omitted archive members, normalized fields and the corresponding hashes.

The fixed GSM8K scorer first checks numeric equality, including the registered percent rule. Its math-verify fallback can also credit an equivalent numeric expression. Among new GSM8K responses, 3 of 42,208 greedy and 29 of 253,248 sampled responses were credited by that fallback. A numeric-only extraction can miss them. The [label replay](RESCORE.json) gives the count for each archive. The complete scorer reproduced the released labels byte for byte.

An [independent audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/97e7918dabda14595e0cdc97b78c574f00992fd9/audit/claude/20261212p/AUDIT_0d8ae3787_A11_ADDENDUM8_S5_AND_L2_SEED17.md) recounted the first 59 endpoints and reproduced the S5 and seed-17 L2 prediction decisions. Its numeric-only check found the same 32 GSM8K expression cases. The [M2 audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9193b97bb5115b85f4ef09baab5d90c1c85e2543/audit/claude/20261213a/AUDIT_de46cc18e_A11_ADDENDUM8_M2.md) covered the first 65 endpoints and reproduced all 40 MATH comparisons and eight M2 decisions.

## MATH comparison warnings

The native scoring logs recorded 4 math-verify comparison timeouts across 100,000 new MATH responses. A CPU replay on the host identified the items and reproduced all 5,000 labels byte for byte in each affected archive. Timeout warnings can vary across machines. All of the responses below received zero credit under the registered scorer. The arithmetic checks are descriptive and leave the labels and decisions unchanged.

| Setting | Test ID and receipt | Arithmetic | Check |
| --- | --- | --- | --- |
| Qwen · E2 · 8 epochs at 3e-6 | [math/test/4516](../cells/e2_qwen_instruct_math_p512_k1_e8_lr3em06_s17/VERIFIED.json) | Incorrect | Splitting the predicted integral at 3/2 gives √10 × (9/4 + 141/36) = 37√10/6. The reference is 25√10/4. |
| Llama · M2 · L at 3e-6 | [math/test/4953](../cells/m2_llama_instruct_math_p512_k1_e2_lr3em06_s29/VERIFIED.json) | Incorrect | The expression 4 + 2i log(2009) has a nonzero imaginary part. The reference is real. |
| Qwen · M2 · P at 3e-6 | [math/test/2669](../cells/m2_qwen_instruct_math_p4096_k1_e2_lr3em06_s29/VERIFIED.json) | Incorrect | For 2 ≤ j ≤ 2,008, each denominator in the predicted sum is at least j²⁰⁰⁸/2. The sum is at most 4,014/2²⁰⁰⁸, far below the reference 2,007/2,008. |
| Qwen · M2 · R at 3e-6 | [math/test/4868](../cells/m2_qwen_instruct_math_p512_k1_e16_lr3em06_s29/VERIFIED.json) | Equivalent | The numerator is 2 sin(160°) − sin(80°). Since 2 sin(160°) = 2 sin(80° − 60°) = sin(80°) − √3 cos(80°), dividing by cos(80°) gives the reference −√3. |

One equivalent expression received no credit in Qwen M2 R at 3e-6, seed 29. The published score is 1,798/5,000 (35.96%). One answer accounts for 0.02 pp. For R, pooling both seeds gave 1,926 and 1,992 correct on the two selection folds at 1e-6, versus 1,825 and 1,737 at 3e-6. Both folds selected 1e-6, so the flagged 3e-6 response appears in the 3e-6 results and cannot affect the cross-fitted R contrasts.

## Reproduction commands

Run from the repository root. The recount and closeout checks require Python 3.10 or newer. The comparison check used NumPy 2.5.4. The label replay used math-verify 0.8.0, SymPy 1.14.0 and latex2sympy2_extended 1.10.2. Full Git checks require the execution history.

```sh
python3 -B reports/p012_20261111/amendment11_addendum8_results_v1/verification/recount.py
python3 -B reports/p012_20261111/amendment11_addendum8_results_v1/verification/check_tables.py
python3 -B reports/p012_20261111/amendment11_addendum8_results_v1/verification/rescore.py
python3 -B reports/p012_20261111/amendment11_addendum8_results_v1/verification/figures.py
python3 -B reports/p012_20261111/amendment11_addendum8_results_v1/verification/verify_closeout.py --git
```

The private host checks compare pre-existing manifests and trainer states by SHA-256, and retained shards by file size and nanosecond modification time. The new checkpoint checks include content digests before removal. The host check also rehashes the retained private LogiQA raw and label files.
