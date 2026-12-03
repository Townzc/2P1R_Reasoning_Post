# Amendment 11 overnight batch for retrospective review

24 endpoint archives contain 68,466 greedy test responses. The reported training and evaluation times, peak device memory and both archive digests are listed per endpoint. [Evidence index](INDEX.json).

Claude accepted all 24 endpoints and independently reproduced the five analyses. The G1, S1, H1 and D-M1 analysis files include ten additional paired comparisons requested during review. [Independent audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/75f0e383/audit/claude/20261203b/AUDIT_372630a1_A11_OVERNIGHT.md).

| Block | Seed | Endpoints | Review material |
|---|---:|---:|---|
| G1 | 17 | 4 | [Frozen intermediate-dose predictions](../amendment11_g1_s17_v1/README.md) |
| S1 | 17 | 6 | [Subset redraws and first-attempt failure](../amendment11_s1_s17_v1/README.md) |
| H1 | 17 | 4 | [Learning rates and paired contrasts](../amendment11_h1_s17_v1/README.md) |
| B1 | 29 | 6 | [Full MATH and MATH-500 primary results](../amendment11_b1_s29_v1/README.md) |
| D-M1 | 17 | 4 | [Frozen forecasts and maximum-minus-512 contrast](../amendment11_d_m1_s17_v1/README.md) |

## D-M1

The 65,536-problem arm scored 45.36% on 5,000 MATH questions. The frozen linear prediction was 41.55% and the flat reference was 42.38%. The absolute errors were 3.81 and 2.98 points. The paired 65,536 minus 512 difference was +2.36 [+1.06, +3.68] points. [Full ladder](../amendment11_d_m1_s17_v1/D_M1_ANALYSIS.json).

## G1, S1 and H1

The second frozen G1 formula was within four points on 4/4 endpoints and had RMSE 1.12 points. The S1 ranges were 2.96 points for Llama base and 4.47 for Qwen Instruct.

The H1 P minus R contrasts were +6.29 [+3.56, +9.02] points at 3e-6 and +24.26 [+21.53, +26.99] at 3e-5.

The first S1 training attempt for the last Qwen redraw reached 128 updates and received SIGKILL during checkpoint serialization. It produced no test outputs. The successful retry is the only included endpoint for this redraw. [Failure and retry evidence](../amendment11_s1_s17_v1/README.md#checkpoint-save-interruption).

## B1 seed 29

| Student | Seed-29 P minus L (pp, 95% interval) | Seed-29 R minus L (pp, 95% interval) |
|---|---:|---:|
| Qwen Instruct | +0.22 [-1.08, +1.48] | -8.94 [-10.26, -7.66] |
| Llama Instruct | +1.64 [+0.40, +2.86] | -9.10 [-10.34, -7.84] |

B1 uses the registered exact-or-math-verify measure. Its original greedy untrained baselines were reused. [Replicate scores, contrasts by seed and two-seed means](../amendment11_b1_s29_v1/B1_REPLICATION.json).

D-M2 and the three D-G1 seed-29 endpoints were held at the overnight batch boundary. The LogiQA rescreen and the additional Llama GSM8K platform replay await an owner decision and a Claude addendum. [Overnight scope](../amendment11_overnight_batch.json).

## Storage and shutdown

Both A800s shared one instance. The last 17 successful training directories used 86.75 GiB. At closeout the checkpoint volume had 84.98 GiB free and the original data disk had 23.11 GiB free. The existing volumes held all checkpoints. All 24 evidence archives were verified on mounted storage and again on the local machine before shutdown. The first direct invocation of the provider script returned an executable-format error. Invoking the same script through Bash at 03:53:28 PST disconnected SSH, and the AutoDL console subsequently showed the two-card instance as powered off (已关机). [Storage measurements and shutdown record](CLOSEOUT.json).
