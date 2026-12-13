# Amendment 11 Addendum 8 · Results

[Protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9a5e80486c38bc9c796adfd2612bea408f902f61/audit/claude/20261212h/P012_AMENDMENT_11_ADDENDUM_8.md) · [Review A](../amendment11_addendum8_review_a_v1/README.md) · [Review B](../amendment11_addendum8_review_b_v1/README.md) · [Review C](../amendment11_addendum8_review_c_v1/README.md)

The run covered 64 new fits and 2 untuned evaluations on two A800s. The 66 greedy and 24 eight-draw evaluations produced 417,464 new responses.

[Full analysis](ANALYSIS.json) · [Prediction decisions](PREDICTIONS.json) · [Closeout](CLOSEOUT.json) · [Verification](verification/README.md)

## Main findings

**At equal training steps, more questions beat repeated exposure.** With 1,024 updates, training on 4,096 questions for two epochs scored 4.17 to 8.64 percentage points higher than training on 512 questions for sixteen epochs in the six comparisons shown below. MATH uses two training seeds. The GSM8K and strict LogiQA comparisons in the figure use seed 17.

**At equal epochs, the result depends on the task.** After learning-rate selection on MATH, two epochs on 512 questions matched two epochs on 4,096 within the registered equivalence interval for both students. Training the same 512 questions for sixteen epochs reduced accuracy by 6.64 points for Llama and 6.17 for Qwen. The four-point curves show that only Qwen declined at every step. On GSM8K, the 1.5B Qwen student gained 6.44 points from using 4,096 questions instead of 512 for two epochs.

**On LogiQA, Llama benefited most when replacing repetition with new questions.** At 1e-5, the two-seed strict comparison favored more questions over repetition by 3.94 points. The gap over two epochs on 512 questions was 2.74 points, below the three-point threshold. Seed 17 determined the rate for this follow-up.

**On GSM8K, 3B Qwen scored highest before fine-tuning.** Its untuned accuracy was 86.20%. The best of its twelve fine-tuned scores was 81.73%.

## Evidence and method

| Block | New endpoints | Estimates | Evidence audit |
| --- | --- | --- | --- |
| [M2 · MATH at two training seeds](m2/README.md) | 16 | [Analysis](m2/ANALYSIS.json) | [Reconciliation](m2/RECONCILIATION.json) |
| [E2 · Numeric epoch ladders](e2/README.md) | 10 | [Analysis](e2/ANALYSIS.json) | [Reconciliation](e2/RECONCILIATION.json) |
| [E2 · LogiQA epoch ladder](logiqa/e2_logiqa/README.md) | 2 | [Analysis](logiqa/e2_logiqa/ANALYSIS.json) | [Reconciliation](logiqa/e2_logiqa/RECONCILIATION.json) |
| [L2-1 · LogiQA continuation decision](logiqa/l2_1/README.md) | 2 | [Analysis](logiqa/l2_1/ANALYSIS.json) | [Reconciliation](logiqa/l2_1/RECONCILIATION.json) |
| [L2-2 · Llama on LogiQA at two rates](logiqa/l2_2/README.md) | 4 | [Analysis](logiqa/l2_2/ANALYSIS.json) | [Reconciliation](logiqa/l2_2/RECONCILIATION.json) |
| [L2-3 · Llama on LogiQA at three rates](logiqa/l2_3/README.md) | 3 | [Analysis](logiqa/l2_3/ANALYSIS.json) | [Reconciliation](logiqa/l2_3/RECONCILIATION.json) |
| [L2-4 · Second-seed confirmation on LogiQA](logiqa/l2_4/README.md) | 3 | [Analysis](logiqa/l2_4/ANALYSIS.json) | [Reconciliation](logiqa/l2_4/RECONCILIATION.json) |
| [S5 · Qwen model size on GSM8K](s5/README.md) | 26 | [Analysis](s5/ANALYSIS.json) | [Reconciliation](s5/RECONCILIATION.json) |

[GSM8K and MATH evidence](INDEX.json) · [LogiQA evidence](logiqa/INDEX.json)

L uses 512 questions for two epochs. P uses 4,096 for two epochs. K8 uses 512 with eight solutions per question for two epochs. R repeats the L file for sixteen epochs. The three longer allocations each use 1,024 optimizer updates.

Rate comparisons select on one test fold and evaluate on the other, then reverse the roles. Full-test selection is descriptive. Paired 95% intervals use 10,000 question resamples. A threshold result requires at least 3 pp in absolute magnitude and an interval excluding zero. Two-seed clarity also requires consistent direction. Equivalence requires the entire interval strictly inside ±3 pp.

![Greedy accuracy differences between 4,096 and 512 questions, at equal steps and at equal epochs](CONTRASTS.svg)

[Vector figure](CONTRASTS.svg) · [Reproduction script](verification/figures.py)

## M2 · MATH across two seeds

Llama Instruct L − R was +6.64 pp (95% CI +5.64 to +7.64).

Qwen 1.5B Instruct L − R was +6.17 pp (95% CI +5.07 to +7.30).

P and L meet the registered equivalence criterion for both students. In each case the entire 95% interval is inside ±3 points.

The Llama equivalence result depends on rate selection. For Llama at a fixed 1e-6, P beat L by +4.22 pp (95% CI +3.18 to +5.31). L averaged 27.74% at 1e-6 and 31.17% at 3e-6. At a fixed 3e-6, P and L met the equivalence criterion. Qwen met that criterion at both fixed rates.

| Student | Metric | Contrast | Cross-fit pp | 95% CI | Decision | Full-test pp |
| --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | Greedy | L − R | +6.64 | [+5.64, +7.64] | clear | +6.64 |
| Llama Instruct | Greedy | P − L | +0.26 | [-0.68, +1.20] | equivalent | +0.81 |
| Llama Instruct | Greedy | P − K8 | -0.59 | [-1.50, +0.33] | equivalent | -0.04 |
| Llama Instruct | Greedy | P − R | +6.90 | [+5.90, +7.91] | clear | +7.45 |
| Llama Instruct | Greedy | K8 − R | +7.49 | [+6.47, +8.50] | clear | +7.49 |
| Qwen 1.5B Instruct | Greedy | L − R | +6.17 | [+5.07, +7.30] | clear | +6.17 |
| Qwen 1.5B Instruct | Greedy | P − L | +0.07 | [-0.88, +1.03] | equivalent | +0.18 |
| Qwen 1.5B Instruct | Greedy | P − K8 | -0.50 | [-1.48, +0.47] | equivalent | -0.39 |
| Qwen 1.5B Instruct | Greedy | P − R | +6.24 | [+5.14, +7.35] | clear | +6.35 |
| Qwen 1.5B Instruct | Greedy | K8 − R | +6.74 | [+5.66, +7.86] | clear | +6.74 |

16 of 16 paired scores differed by at most 2 pp between training seeds. The largest change was 0.90 pp.

Qwen reached 45.80% at best under seed 29. Across both seeds and both candidate rates, its highest score was 46.04%, or 5.88 pp below the untuned 51.92%. Its R arm selected the lowest rate, 1e-6. Performance below that rate remains unknown.

Only 1e-6 and 3e-6 entered rate selection. Both are boundary values. The [M2 tables](m2/README.md) also show the seed-17 results at 1e-5. The [scoring audit](verification/README.md#math-comparison-warnings) found one equivalent expression scored as incorrect after a comparison timeout. Both folds selected a different rate for that arm. The registered scores remain unchanged.

## E2 · Repeated exposure at one rate per setting

The entries are percentages at seed 17. LogiQA uses strict scoring.

![Four epoch counts on GSM8K, MATH and LogiQA](e2_combined/EPOCHS.svg)

| Task | Student | Rate | 2 epochs (L) | 4 epochs | 8 epochs | 16 epochs (R) | Strict decline |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GSM8K | Llama Instruct | 3e-6 | 49.51 | 45.79 | 47.31 | 47.61 | No |
| GSM8K | Llama base | 1e-5 | 15.47 | 17.06 | 14.48 | 13.50 | No |
| GSM8K | Qwen 1.5B Instruct | 3e-6 | 67.02 | 70.36 | 62.93 | 65.66 | No |
| MATH | Llama Instruct | 3e-6 | 31.18 | 28.88 | 24.18 | 24.88 | No |
| MATH | Qwen 1.5B Instruct | 3e-6 | 45.80 | 44.28 | 36.64 | 35.28 | Yes |
| LogiQA | Qwen 1.5B Instruct | 1e-5 | 42.94 | 46.18 | 44.47 | 46.37 | No |

Both MATH students saw their largest drop between four and eight epochs. Llama fell by 4.70 pp and Qwen by 7.64 pp. Only Qwen declined at every step. Llama answered 35 more questions correctly at sixteen epochs than at eight.

The eight-epoch MATH differences from L were -7.00 pp (95% CI -8.26 to -5.74) for Llama and -9.16 pp (95% CI -10.50 to -7.82) for Qwen. Neither eight-versus-sixteen-epoch difference reached the three-point threshold.

On LogiQA, Qwen gained +3.24 pp (95% CI +0.64 to +5.92) at four epochs compared with L. The eight-epoch gain was +1.53 pp (95% CI -1.15 to +4.26).

GSM8K showed no consistent direction across students. Three of six interior scores were outside the three-point band around L. They were Llama Instruct at 4 epochs (-3.71 pp), Qwen 1.5B Instruct at 4 epochs (+3.34 pp), Qwen 1.5B Instruct at 8 epochs (-4.09 pp).

The registered conditions for a common explanation across tasks were unmet. These are single-seed measurements at one learning rate per setting.

[All six ladders](e2_combined/README.md) · [Combined analysis](e2_combined/ANALYSIS.json)

## L2 · Llama Instruct on LogiQA

Llama passed all four criteria and continued to the second seed.

| Measure | Count | Percent | Criterion | Pass |
| --- | --- | --- | --- | --- |
| Finished | 1554/1572 | 98.85 | ≥80% | Yes |
| Valid box among finished | 1554/1554 | 100.00 | ≥95% | Yes |
| Strict accuracy | 609/1572 | 38.74 | ≥30% | Yes |
| Most frequent valid letter | 551/1554 | 35.46 | ≤45% | Yes |

Valid boxed letters by count are A 331, B 310, C 362, D 551. The gate does not use the P versus L difference.

[P decision with exact counts](logiqa/l2_1/GATE.json). The registered Llama exception uses the two trained endpoints in place of the earlier untuned screening rule. The Qwen path retains its original requirements.

The seed-17 strict P − L and P − R differences were +3.37 pp (95% CI +0.51 to +6.23) and +4.26 pp (95% CI +1.21 to +7.25), respectively.

The strict seed-17 result depended on the learning rate. At 3e-6, P exceeded R by just 0.06 pp. At 1e-5 and 3e-5, the gaps were +3.63 and +3.75 pp. Both met the threshold. All three arms scored highest at 1e-5 on the full test set.

| Student | Metric | Contrast | Cross-fit pp | 95% CI | Decision | Full-test pp |
| --- | --- | --- | --- | --- | --- | --- |
| Llama Instruct | strict · seed 17 | P − L | +3.37 | [+0.51, +6.23] | threshold met | +3.05 |
| Llama Instruct | strict · seed 17 | P − R | +4.26 | [+1.21, +7.25] | threshold met | +3.63 |
| Llama Instruct | strict · seed 17 | R − L | -0.89 | [-3.82, +2.04] | below threshold | -0.57 |
| Llama Instruct | strict · two seeds | P − L | +2.74 | [+0.54, +4.87] | indeterminate | +2.74 |
| Llama Instruct | strict · two seeds | P − R | +3.94 | [+1.78, +6.08] | clear | +3.94 |
| Llama Instruct | strict · two seeds | R − L | -1.21 | [-3.34, +0.95] | indeterminate | -1.21 |
| Llama Instruct | tolerant · seed 17 | P − L | +3.37 | [+0.51, +6.23] | threshold met | +3.05 |
| Llama Instruct | tolerant · seed 17 | P − R | +4.26 | [+1.21, +7.25] | threshold met | +3.63 |
| Llama Instruct | tolerant · seed 17 | R − L | -0.89 | [-3.82, +2.04] | below threshold | -0.57 |
| Llama Instruct | tolerant · two seeds | P − L | +2.74 | [+0.54, +4.87] | indeterminate | +2.74 |
| Llama Instruct | tolerant · two seeds | P − R | +3.91 | [+1.75, +6.04] | clear | +3.91 |
| Llama Instruct | tolerant · two seeds | R − L | -1.18 | [-3.31, +0.99] | indeterminate | -1.18 |

Only P − R met the two-seed clarity criterion under strict scoring, at +3.94 pp (95% CI +1.78 to +6.08). The P − L difference was +2.74 pp (95% CI +0.54 to +4.87). Its interval excluded zero but the estimate fell below three points. R − L remained indeterminate at -1.21 pp (95% CI -3.34 to +0.95).

The two-seed comparison uses 1e-5 for L, P and R. The full seed-17 test set determined that choice, so this comparison is conditional on the first run. The [final LogiQA tables](logiqa/l2_4/README.md) separate opposite-fold, fixed-rate and descriptive full-test comparisons.

## S5 · Student size on GSM8K

P exceeded R by the registered threshold for both new students. This extends the earlier GSM8K result to the tested range from 0.5B through 3B.

Greedy accuracies are percentages. The 1.5B row uses the released H4 seed-17 scores and the [U1 untuned baseline](../amendment11_addendum6_results_v1/u1/README.md) on the same 1,319 questions.

| Student | Untuned | L | P | K8 | R |
| --- | --- | --- | --- | --- | --- |
| Qwen 0.5B Instruct | 49.13 | 45.11 | 49.51 | 51.10 | 40.86 |
| Qwen 1.5B Instruct | 59.44 | 67.02 | 73.46 | 69.90 | 65.66 |
| Qwen 3B Instruct | 86.20 | 78.85 | 81.73 | 80.36 | 77.56 |

The untuned comparisons are descriptive. At 0.5B, the highest cross-fitted score came from K8 (+1.97 pp relative to untuned). At 3B, all 12 fine-tuned scores fell below the untuned model. Even the highest score, 81.73% for P, was 4.47 pp lower.

At 3B, two greedy gaps fell just short of the three-point threshold. P − L was +2.88 pp and K8 − R was +2.81 pp. Sampling gave +5.17 and +3.13 pp, both above threshold. Greedy determines the registered decisions. These comparisons have one training seed. The best full-test greedy rate for 3B K8 was 1e-6, the lowest tested rate. The extension rule covers only P and R.

At 3B, the cross-fitted greedy changes from the untuned score were L -7.35 pp, P -4.47 pp, K8 -5.84 pp, R -8.64 pp.

| Student | Metric | Contrast | Cross-fit pp | 95% CI | Decision | Full-test pp |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen 0.5B Instruct | Greedy | P − L | +4.40 | [+1.74, +7.05] | threshold met | +4.85 |
| Qwen 0.5B Instruct | Greedy | P − K8 | -1.59 | [-4.17, +0.91] | below threshold | -1.14 |
| Qwen 0.5B Instruct | Greedy | P − R | +8.64 | [+5.84, +11.52] | threshold met | +9.10 |
| Qwen 0.5B Instruct | Greedy | K8 − R | +10.24 | [+7.43, +13.12] | threshold met | +10.24 |
| Qwen 0.5B Instruct | Greedy | L − R | +4.25 | [+1.21, +7.20] | threshold met | +4.25 |
| Qwen 1.5B Instruct | Greedy | P − L | +6.44 | [+4.17, +8.79] | threshold met | +6.44 |
| Qwen 1.5B Instruct | Greedy | P − K8 | +3.56 | [+1.44, +5.69] | threshold met | +2.58 |
| Qwen 1.5B Instruct | Greedy | P − R | +7.81 | [+5.16, +10.54] | threshold met | +7.81 |
| Qwen 1.5B Instruct | Greedy | K8 − R | +4.25 | [+1.67, +6.90] | threshold met | +5.23 |
| Qwen 1.5B Instruct | Greedy | L − R | +1.36 | [-1.29, +4.02] | below threshold | +1.36 |
| Qwen 3B Instruct | Greedy | P − L | +2.88 | [+0.76, +5.00] | below threshold | +2.88 |
| Qwen 3B Instruct | Greedy | P − K8 | +1.36 | [-0.61, +3.34] | below threshold | +0.61 |
| Qwen 3B Instruct | Greedy | P − R | +4.17 | [+1.97, +6.37] | threshold met | +4.17 |
| Qwen 3B Instruct | Greedy | K8 − R | +2.81 | [+0.53, +5.16] | below threshold | +3.56 |
| Qwen 3B Instruct | Greedy | L − R | +1.29 | [-0.99, +3.64] | below threshold | +1.29 |
| Qwen 0.5B Instruct | Sampled | P − L | +6.39 | [+5.23, +7.54] | threshold met | +6.39 |
| Qwen 0.5B Instruct | Sampled | P − K8 | +1.10 | [+0.05, +2.17] | below threshold | +1.10 |
| Qwen 0.5B Instruct | Sampled | P − R | +5.88 | [+4.38, +7.39] | threshold met | +5.88 |
| Qwen 0.5B Instruct | Sampled | K8 − R | +4.78 | [+3.32, +6.30] | threshold met | +4.78 |
| Qwen 0.5B Instruct | Sampled | L − R | -0.51 | [-2.05, +1.00] | below threshold | -0.51 |
| Qwen 3B Instruct | Sampled | P − L | +5.17 | [+4.17, +6.19] | threshold met | +5.02 |
| Qwen 3B Instruct | Sampled | P − K8 | +0.91 | [+0.06, +1.75] | below threshold | +0.91 |
| Qwen 3B Instruct | Sampled | P − R | +4.04 | [+2.69, +5.44] | threshold met | +4.04 |
| Qwen 3B Instruct | Sampled | K8 − R | +3.13 | [+1.76, +4.53] | threshold met | +3.13 |
| Qwen 3B Instruct | Sampled | L − R | -1.14 | [-2.45, +0.22] | below threshold | -0.99 |

The 3B P trial at 3e-6 took 22.70 minutes including greedy, sampling and scoring. The three-rate 3B grid remained eligible.

Sampling averages eight V1 draws per question. See [S5](s5/README.md) for the boundary decisions, per-rate results and seed rules. Built with Qwen. The 3B student is used for noncommercial research and evaluation under the [Qwen Research License Agreement](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/aa8e72537993ba99e69dfaafa59ed015b17504d1/LICENSE).

## Limits of the rate grid

These descriptive maxima occur at the edge of an arm’s observed candidate set. A single shared rate is also a boundary. The results cannot identify an optimum outside the tested rates.

| Block | Student | Metric | Arms and rates |
| --- | --- | --- | --- |
| M2 | Llama Instruct | Greedy | L 3e-6, P 3e-6, K8 1e-6, R 3e-6 |
| M2 | Qwen 1.5B Instruct | Greedy | L 3e-6, P 3e-6, K8 3e-6, R 1e-6 |
| L2 | Llama Instruct | strict · two seeds | L 1e-5, P 1e-5, R 1e-5 |
| L2 | Llama Instruct | tolerant · two seeds | L 1e-5, P 1e-5, R 1e-5 |
| S5 | Qwen 3B Instruct | greedy | K8 1e-6 |

## Prespecified predictions

The results supported 25 of 33 predictions. These are exploratory comparisons within the registered grids.

| ID | Prediction | Supported |
| --- | --- | --- |
| M2-a | Llama L − R is clearly positive | Yes |
| M2-b | Llama P and L are equivalent | Yes |
| M2-c | Llama P and K8 are equivalent | Yes |
| M2-d | Qwen L − R is clearly positive | Yes |
| M2-e | Qwen P and L are equivalent | Yes |
| M2-f | P − R and K8 − R are clearly positive for both students | Yes |
| M2-g | At least 13 of 16 seed pairs are within 2 pp | Yes |
| M2-h | All Qwen seed-29 scores are at least 3 pp below untuned | Yes |
| E2-a | Llama MATH accuracy strictly decreases | No |
| E2-b | Qwen MATH accuracy strictly decreases | Yes |
| E2-c | Both MATH four-epoch scores trail L by at least 1.5 pp | Yes |
| E2-d | Neither new LogiQA point falls below L | Yes |
| E2-e | Eight epochs exceed LogiQA L by at least 2 pp | No |
| E2-f | Both new LogiQA points are at or below P | Yes |
| E2-g | At least five of six new GSM8K points are within 3 pp of L | No |
| L2-0 | All four P checks pass | Yes |
| L2-a | P − L meets the positive threshold | Yes |
| L2-b | P − R meets the positive threshold | Yes |
| L2-c | R − L has a positive estimate | No |
| L2-d | P selects 1e-5 or 3e-5 | Yes |
| L2-e | Llama trails Qwen at every shared setting | Yes |
| L2-f | L reaches the length cap at least as often as P at 1e-5 | Yes |
| S5-a | 0.5B P − L meets the positive threshold | Yes |
| S5-b | 0.5B P − R meets the positive threshold | Yes |
| S5-c | 0.5B K8 − R meets the positive threshold | Yes |
| S5-d | 3B P − R meets the positive threshold | Yes |
| S5-e | 3B K8 − R meets the positive threshold | No |
| S5-f | 3B P − L falls below the threshold | Yes |
| S5-g | P − L strictly shrinks from 0.5B to 1.5B to 3B | No |
| S5-h | L − R falls below the threshold for both new students | No |
| S5-i | Sampling agrees on S5-a, S5-b and S5-d | Yes |
| S5-j | Untuned greedy is below 45% for 0.5B and above 65% for 3B | No |
| S5-k | At least three 3B arms select a rate at or below 3e-6 | Yes |

## Execution and storage

First assignment at Dec 12 12:25:07 PST. Final endpoint reconciled at Dec 13 01:30:10 PST.

Each endpoint used one GPU throughout. GPU 0 handled 51 endpoints and GPU 1 handled 15. While packet B was under review, GPU 1 took Qwen MATH R at 1e-6 from the end of the approved packet A queue. The two queues completed 45,312 optimizer updates. Every run had prior approval and finished on its first attempt.

For 48 fits, an earlier run used the same student, training file and seed. All first-step losses matched exactly. The other 16 fits established new reference values.

Both volumes were checked before training. The minimum admission headroom was 21.34 GiB for training and 115.12 GiB for evaluation. Host checks verified the published Git objects before removal of 102 weight shards across 64 new checkpoints (360.25 GiB cumulative). Each removal has a timestamped receipt.

The protected inventory matched the baseline. All 14 new LogiQA response streams and the 20 earlier B3 and B4 streams remained on the host. Only the seven permitted per-question fields are public.

[Source and device checks](verification/OPERATIONS.json) · [Host reconciliation](verification/HOST.json) · [Response recount](verification/RECOUNT.json) · [Label replay](verification/RESCORE.json)
