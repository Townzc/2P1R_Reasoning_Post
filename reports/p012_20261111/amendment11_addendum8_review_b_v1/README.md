# Amendment 11 Addendum 8 · Review B

[Protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9a5e80486c38bc9c796adfd2612bea408f902f61/audit/claude/20261212h/P012_AMENDMENT_11_ADDENDUM_8.md) · [Diff](CODE_AND_ENTRY.diff) · [Source bindings](BINDINGS.json) · [Checksums](SHA256SUMS)

The explicit Addendum 8 entry registers 20 candidates. At most 14 can run. The nine second-seed candidates produce at most three fits. All evaluations are greedy on the same 1,572 LogiQA questions. The packet contains CPU checks and historical replays only.

| Step | Student | Seed | Arms and learning rate | Fits |
|---|---|---:|---|---:|
| L2-1 | Llama Instruct | 17 | L then P at 1e-5 | 2 |
| E2 | Qwen Instruct | 17 | 512 parents and one solution for 4 then 8 epochs at 1e-5 | 2 |
| L2-2 | Llama Instruct | 17 | R at 1e-5, then L, P and R at 3e-6 | 0 or 4 |
| L2-3 | Llama Instruct | 17 | L, P and R at 3e-5 | 0 or 3 |
| L2-4 | Llama Instruct | 29 | Each arm at its own best strict seed-17 rate, ties to the lower rate | 0 or 3 |

## Admission and analysis

The original Llama student missed the untuned screening criterion. The registered exception applies only to the listed L2 cells. Existing Qwen screening and evidence checks still apply, including for E2. The L2 continuation decision uses P at 1e-5 only. It requires at least 80% finished, at least 95% valid boxed letters among finished responses, at least 30% strict accuracy overall and at most 45% for the most frequent letter among valid responses. Integer comparisons include ties with the thresholds. Failure stops L2 and leaves L2-a through L2-f unadjudicated. E2 is independent of this decision.

The primary analysis uses strict answers, with the tolerant metric alongside. Length-capped responses score zero under both metrics. If all responses reach the limit, the finished-only accuracies are undefined and the gate fails. The analysis compares opposite-fold selections, each shared fixed rate and descriptive full-test selections. The two-seed view uses rates shared by both seeds per arm. L2-e compares the nine common seed-17 settings with Qwen. E2 joins the original L and R at 1e-5 and checks the P reference at that same rate.

## Verification

- [Native receipt](DATA.json) binds the original private files, line identities, model revisions, tokenizer lengths and test digest. Llama maxima are 4,070 and 4,210 tokens. No example exceeds the B3 cutoff of 4,352.
- [CLI checks](CHECKS.json) include data hashes, steps, full configurations and differences for each candidate. L2 substitutes the student, its revision and its family template. Only rates and training seeds can otherwise differ. The two Qwen configurations differ from L only in epochs. The alternate device changes only the physical index. All 20 previous B4 checks match.
- [CPU suite](CPU_TESTS.json) and [AdamW parity](ADAM_CPU.json) cover selection, gate boundaries, routing, privacy and the 66 exact optimizer comparisons. Each fit repeats the CUDA parity probe and host RAM check. The AdamW transport, GPU generation transport, decoder calls, frozen scorers and original training cutoff are unchanged.
- [Private export replay](B3_EXPORT_REPLAY.json) re-extracts the 11,004 B3 responses and matches seven public streams by hash and counts. The public schema contains only ID, draw, gold letter, strict prediction, recognition category, recognized letter and output token count. Private text and raw token IDs stay on the host.
- [B4 replay](B4_REPLAY.json) matches the full [B4-4 analysis](../amendment11_addendum7_results_v1/b4/b4_4/ANALYSIS.json) from the 20 prior endpoints. Both metrics reproduce all fold, fixed-rate and full-test comparisons.

```sh
python -B -m operations.p012.a11_addendum8_logiqa_review
python -B -m operations.p012.a11_addendum8_logiqa_analysis --b4-replay --output "$SCRATCH/replay.json"
```

The CPU-only native receipt generator is `operations.p012.a11_addendum8_logiqa_data`. For cleared results use `--block l2_1` through `--block l2_4` with the cumulative L2 index, or `--block e2_logiqa` with the two E2 endpoints. Supply `--index` and `--output` in either case.
