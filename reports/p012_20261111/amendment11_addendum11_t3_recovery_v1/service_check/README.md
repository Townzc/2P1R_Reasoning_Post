# Real-service recovery check · passed, pending independent review

The reference is [short rewrite L, seed 17](../../amendment11_addendum11_t3_results_v1/t3_concise_l_s17/TRAINING.jsonl) at b1154402b2d82ec5708f5d31f2a2b89fdc7b2563. This separate run used the same 128 batches and optimizer schedule. At update 64 it saved a training checkpoint, created a new training client from that checkpoint with optimizer state and trained the remaining 64 steps. No sampling was requested.

| Comparison | Updates | Exact loss matches | Maximum absolute loss difference | Matching log-probability hashes |
|---|---:|---:|---:|---:|
| Before restoration | 1–64 | 1/64 | 0.0510389032636 | 1/64 |
| After restoration | 65–128 | 0/64 | 0.0426389387498 | 0/64 |

**Passed.** The [decision rule](../../../../operations/p012/a11_addendum12_check.py) was fixed at 7f5978648 before the service check. If the first 64 losses all agree, all remaining losses must also agree. Otherwise the mean absolute difference at steps 66–80 must be at most three times the mean at steps 50–64 or at most 0.002. The two observed means were 0.006582381460507657333333333333 and 0.01587826189658995. Step 65 is excluded from the noisy-window comparison because the restored optimizer first affects the next loss.

The training charge at uncached rates was USD 0.2494275. The initial USD 0.37414125 hold was settled once. The check is outside the student grid and count of evaluation calls. The accepted release was 57bdbd7c577192795d5c8fc85c4293e557ceb6da. A separate read-only replay reproduced all evidence files.

[Plan](REQUEST.json) · [Step records](TRAINING.jsonl) · [All 128 differences](DIFFERENCES.jsonl) · [Receipt](RESULT.json) · [Decision](ACCEPTANCE.json)
