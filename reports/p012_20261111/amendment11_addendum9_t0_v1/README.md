# Addendum 9 T0 data for independent review

Independent review of the paired MATH files, selection rules and test exclusions is pending.
Addendum 11 (27effac9a) allows T1 L and R on the frozen 512-row prefix. T1 P requires review of both files. T2 was cancelled. The historical T0 receipt retains the original USD 240 threshold. The current shared limit is USD 280.

Both files preserve the first 512 rows byte for byte. New long answers start at candidate 571. New concise rewrites start at row 513. The offline replay used the frozen selection and scoring code.

Long answers qualified for 4,096 of 4,548 candidates (90.06%). Concise rewrites qualified for 100.00% of rows. 0 rows retained their original long answer after four unsuccessful attempts.

| File | SHA-256 |
|---|---|
| [long.jsonl](long.jsonl) | `5b6c76850ca73e6e12390445507ae11a2f891bb732b41103e34c6cc9011a434d` |
| [concise.jsonl](concise.jsonl) | `a0bd8b998ad27932dfab8ff7809bb8061a0a0a8ee07743c387307273740dc16e` |

| Student | Long mean supervised tokens | Concise mean supervised tokens |
|---|---:|---:|
| Qwen/Qwen3.5-4B | 790.12 | 300.30 |
| Qwen/Qwen3-8B | 771.95 | 297.27 |

The uncached cost bound for new T0 responses was USD 9.682264206. The [report](REPORT.json) includes both replay summaries and full student token distributions.

The T0 runner had SHA-256 `dc5481619e0e2ea70c6cd949254f43f743f7fe4f6b5f6cea20ca83c9beea2e9a`. The reviewed packet was `322530b920dafd1dacf8fce74f4a214431a2033d`.
