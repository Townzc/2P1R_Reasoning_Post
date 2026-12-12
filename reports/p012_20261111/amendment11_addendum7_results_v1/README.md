# Amendment 11, Addendum 7 · Learning-rate selection and data allocation

We completed all 73 new training runs and 103 evaluations on two A800s. Each run passed review before launch. The [release ledger](CLOSEOUT.json) links the evidence and removal records for every new checkpoint.

**On GSM8K, the benefit of new questions over additional solutions depended on the student.** At equal exposure, we compared 4,096 questions with one solution each (P) against 512 questions with eight solutions each (K8). The two-seed greedy P − K8 gap was +6.52 pp (95% CI +4.55 to +8.49) for Llama base and +2.69 pp (95% CI +0.91 to +4.47) for Qwen Instruct. Llama base cleared the registered threshold. Qwen’s point estimate fell below 3 points and its interval extended past 3, leaving the result indeterminate. [Llama Instruct in Addendum 6](../amendment11_addendum6_results_v1/README.md) met the equivalence criterion.

On both students, new questions outperformed repeating the same training examples (R). The two-seed greedy P − R gaps were +17.63 points for Llama base and +7.28 for Qwen Instruct.

**The effect of repetition depends on the task.** Against two epochs on the same 512 questions, training for 16 epochs lowered Llama Instruct accuracy on MATH by 6.30 points. On LogiQA, Qwen Instruct gained 3.05 points under the registered analysis, but the gain fell below 3 points under both alternative rate summaries. Neither H5 student showed a clear difference between these schedules on GSM8K.

**The four-anchor formula beat both registered controls.** It predicted six held-out Llama Instruct scores on GSM8K with a root mean square error of 1.38 points at 3e-6. The largest error was 2.06 points. These targets cover half, twice and four times the training exposure of the main comparison.

**On MATH, increasing the question count from 512 to 4,096 did not clear the registered threshold for either student after tuning.** Qwen Instruct’s strongest fine-tuned score was 46.04%, down 5.88 points from its untuned baseline.

Across five exploratory blocks, 26 of the 36 frozen predictions held. The comparisons use the registered decision rules. The predictions share endpoints and should be read individually.

[Combined analysis](ANALYSIS.json) · [All decisions](PREDICTIONS.json) · [Closeout](CLOSEOUT.json) · [GSM8K and MATH evidence](INDEX.json) · [LogiQA choices](b4/INDEX.json)

## Registered predictions

| Block | Met | Predictions that did not hold |
| --- | --- | --- |
| [H5](h5/README.md) | 8 / 12 | H5-c, H5-d, H5-h, H5-j |
| [F1](f1/README.md) | 5 / 5 | None |
| [T2](t2/README.md) | 3 / 4 | T2-d |
| [M1](m1/README.md) | 6 / 8 | M1-c, M1-g |
| [B4](b4/b4_4/README.md) | 4 / 7 | B4-a, B4-f, B4-g |

## Completed reports

| Report | Scope | New fits | Verified contrasts | Analysis |
| --- | --- | --- | --- | --- |
| [H5](h5/README.md) | GSM8K, second seed | 24 | [100](h5/RECONCILIATION.json) | [JSON](h5/ANALYSIS.json) |
| [F1](f1/README.md) | GSM8K, six formula targets | 6 | [1](f1/RECONCILIATION.json) | [JSON](f1/ANALYSIS.json) |
| [T2](t2/README.md) | GSM8K, fixed exposure | 8 | [48](t2/RECONCILIATION.json) | [JSON](t2/ANALYSIS.json) |
| [M1](m1/README.md) | MATH, full test set | 22 | [50](m1/RECONCILIATION.json) | [JSON](m1/ANALYSIS.json) |
| [B4-1](b4/b4_1/README.md) | LogiQA, L/P/R lower rates | 6 | [60](b4/b4_1/RECONCILIATION.json) | [JSON](b4/b4_1/ANALYSIS.json) |
| [B4-2](b4/b4_2/README.md) | LogiQA, S4 | 2 | [68](b4/b4_2/RECONCILIATION.json) | [JSON](b4/b4_2/ANALYSIS.json) |
| [B4-3](b4/b4_3/README.md) | LogiQA, upper rate | 3 | [74](b4/b4_3/RECONCILIATION.json) | [JSON](b4/b4_3/ANALYSIS.json) |
| [B4-4](b4/b4_4/README.md) | LogiQA, final second-seed decisions | 2 | [76](b4/b4_4/RECONCILIATION.json) | [JSON](b4/b4_4/ANALYSIS.json) |

Each report uses its frozen evidence index. LogiQA snapshots include the preceding B4 steps. Training counts cover only the named step. The comparison count includes fixed rates and descriptive full-test maxima.

## How to read the comparisons

L uses 512 questions, one solution each and two epochs. P uses 4,096 questions, one solution each and two epochs. K8 uses 512 questions with eight solutions each and two epochs. R repeats one solution for each of 512 questions over 16 epochs. S2 uses 2,048 questions with two solutions each. S4 uses 1,024 questions with four solutions each. Both use two epochs and match the exposure of P, K8 and R.

Learning rates are selected on odd test questions and scored on even questions, then reversed. Ties select the smaller rate. Full-test maxima are descriptive. Intervals use 10,000 paired bootstrap resamples of questions. The threshold requires an absolute gap of at least 3 percentage points and a 95% interval excluding zero. A directed prediction needs a positive gap.

Two-seed results average each question across seeds before rate selection. A clear difference also requires consistent seed directions. Equivalence requires a 95% interval strictly inside ±3 points. Single-seed results report threshold attainment only.

All intervals are pointwise and conditional on the observed training seeds. A full-test maximum at either end of a grid leaves the direction beyond that boundary untested. The reports identify these cases for each arm. Sampled accuracy is the mean over draws per question. Differences are in percentage points and are calculated before rounding.

## Results

### GSM8K · H5

| Student | Evaluation | Contrast | Δ pp | Paired 95% CI | Decision |
| --- | --- | --- | --- | --- | --- |
| Llama base | Greedy, 17 and 29 | P − K8 | +6.52 | [+4.55, +8.49] | clear |
| Llama base | Greedy, 17 and 29 | P − R | +17.63 | [+15.62, +19.67] | clear |
| Llama base | Greedy, 17 and 29 | L − R | +2.35 | [+0.80, +3.90] | indeterminate |
| Llama base | Sampled, 29 | P − K8 | +6.03 | [+4.88, +7.16] | threshold met |
| Llama base | Sampled, 29 | P − R | +14.66 | [+13.18, +16.17] | threshold met |
| Llama base | Sampled, 29 | L − R | +0.23 | [-0.92, +1.37] | below threshold |
| Qwen Instruct | Greedy, 17 and 29 | P − K8 | +2.69 | [+0.91, +4.47] | indeterminate |
| Qwen Instruct | Greedy, 17 and 29 | P − R | +7.28 | [+5.23, +9.40] | clear |
| Qwen Instruct | Greedy, 17 and 29 | L − R | +1.14 | [-0.80, +3.07] | indeterminate |
| Qwen Instruct | Sampled, 29 | P − K8 | +1.02 | [+0.05, +2.00] | below threshold |
| Qwen Instruct | Sampled, 29 | P − R | +4.80 | [+3.33, +6.36] | threshold met |
| Qwen Instruct | Sampled, 29 | L − R | +0.12 | [-1.24, +1.55] | below threshold |

On Qwen Instruct, the two-seed L − R difference fell from +7.05 pp (95% CI +4.97 to +9.10) at a fixed 1e-5 to +1.14 pp (95% CI -0.80 to +3.07) after rate selection. The apparent penalty from repetition depends on the learning rate. The tuned interval still crosses the 3-point equivalence boundary.

Full-test rate choices agreed between seeds on 4/8 arms. Sampling scored below greedy in 24/24 seed-29 cells. The sampling comparison uses eight draws per question. Seed 17 contributes only to the greedy comparison.

### GSM8K · F1

For Llama Instruct at 3e-6, all six held-out greedy scores were within ±4 points of the prediction. The largest absolute error was 2.06 points.

The [F1 comparison](f1/README.md) spans three training budgets. The P reference uses 1,024 optimizer steps with eight examples per step. Three holdouts used 512 steps, two used 2,048 and one used 4,096. All six differ from P in training exposure.

| RMSE in points | Formula | Nearest anchor | Treat solutions as repeats |
| --- | --- | --- | --- |
| Six holdouts | 1.380 | 2.092 | 3.936 |
| Three with K > 1 | 1.465 | 2.718 | 5.415 |

The four-anchor formula improved on the nearest anchor across the six targets and on the repetition control for the three multi-solution cells. This test covers one student, task, seed and rate. The nearest anchor had smaller absolute errors at (2048, 1, 2) and (512, 4, 2).

At 4,096 questions and two epochs, increasing the number of solutions per question from one to four raised sampled accuracy from 52.63% to 56.03%, a gain of +3.39 pp (95% CI +2.30 to +4.46). Training exposure rose from 8,192 to 32,768 examples. This gain meets the F1 criterion for seed 17. The registered F1 test uses a positive difference and an interval that excludes zero.

### GSM8K · T2

| Student | Evaluation | Contrast | Δ pp | Paired 95% CI | Decision |
| --- | --- | --- | --- | --- | --- |
| Llama base | Greedy, 17 | P − S2 | +2.43 | [-0.23, +5.08] | below threshold |
| Llama base | Greedy, 17 | P − S4 | +1.59 | [-0.99, +4.09] | below threshold |
| Llama base | Greedy, 17 | S4 − K8 | +4.55 | [+2.12, +6.98] | threshold met |
| Qwen Instruct | Greedy, 17 | P − S2 | +1.82 | [-0.23, +3.94] | below threshold |
| Qwen Instruct | Greedy, 17 | P − S4 | +1.82 | [-0.30, +3.94] | below threshold |
| Qwen Instruct | Greedy, 17 | S4 − K8 | +0.76 | [-1.29, +2.81] | below threshold |

At 8,192 training examples, neither student reached the single-seed threshold for P versus S2 or P versus S4. Llama base did clear it for S4 versus K8. The gap was 4.55 points in favor of 1,024 questions with four solutions each over 512 questions with eight solutions each.

Each arm could choose 3e-6 or 1e-5. Every selection therefore falls on a grid boundary. A result below the single-seed threshold does not establish equivalence.

### MATH · M1

| Student | Evaluation | Contrast | Δ pp | Paired 95% CI | Decision |
| --- | --- | --- | --- | --- | --- |
| Llama Instruct | Greedy, 17 | P − L | +0.38 | [-0.80, +1.54] | below threshold |
| Llama Instruct | Greedy, 17 | P − K8 | -0.52 | [-1.64, +0.60] | below threshold |
| Llama Instruct | Greedy, 17 | P − R | +6.68 | [+5.42, +7.94] | threshold met |
| Llama Instruct | Greedy, 17 | L − R | +6.30 | [+5.04, +7.60] | threshold met |
| Qwen Instruct | Greedy, 17 | P − L | -0.28 | [-1.44, +0.88] | below threshold |
| Qwen Instruct | Greedy, 17 | P − K8 | -0.52 | [-1.74, +0.68] | below threshold |
| Qwen Instruct | Greedy, 17 | P − R | +6.78 | [+5.48, +8.08] | threshold met |
| Qwen Instruct | Greedy, 17 | L − R | +7.06 | [+5.74, +8.38] | threshold met |

Every evaluation used the full 5,000-question MATH test set. Two of the 24 endpoints came from B0, Qwen L and P at 1e-5. All eight full-test maxima occurred at 1e-6 or 3e-6. No arm triggered an extension to 3e-5.

After rate selection, P − L was +0.38 points for Llama Instruct and −0.28 for Qwen Instruct. Neither comparison met the single-seed threshold. On Llama Instruct, P and K8 peaked at the lower boundary. Their scores at 3e-6 were only 0.04 and 0.46 points lower, respectively.

On Llama Instruct, lowering the rate for R from 1e-5 to 3e-6 raised its accuracy by 5.92 points, from 18.96% to 24.88%. Even after rate selection, R trailed L by 6.30 points.

Qwen Instruct performed worse after fine-tuning at every tested allocation and rate. Its best score, 46.04% for K8 at 3e-6, was 5.88 points below its untuned 51.92%. We exclude this student on MATH from general allocation guidance. The effect of going below 1e-6 remains untested.

### LogiQA · B4

| Student | Evaluation | Contrast | Δ pp | Paired 95% CI | Decision |
| --- | --- | --- | --- | --- | --- |
| Qwen Instruct | Strict, 17 | P − L | +8.52 | [+5.73, +11.39] | threshold met |
| Qwen Instruct | Strict, 17 | P − R | +3.88 | [+1.02, +6.68] | threshold met |
| Qwen Instruct | Strict, 17 | R − L | +4.64 | [+1.91, +7.38] | threshold met |
| Qwen Instruct | Strict, 17 | S4 − P | -1.59 | [-4.20, +1.08] | below threshold |
| Qwen Instruct | Strict, 17 and 29 | P − L | +7.60 | [+5.53, +9.70] | clear |
| Qwen Instruct | Strict, 17 and 29 | P − R | +4.55 | [+2.42, +6.65] | clear |
| Qwen Instruct | Strict, 17 and 29 | R − L | +3.05 | [+1.05, +5.09] | clear |
| Qwen Instruct | Tolerant, 17 | P − L | +8.52 | [+5.73, +11.39] | threshold met |
| Qwen Instruct | Tolerant, 17 | P − R | +3.82 | [+0.95, +6.62] | threshold met |
| Qwen Instruct | Tolerant, 17 | R − L | +4.71 | [+1.97, +7.44] | threshold met |
| Qwen Instruct | Tolerant, 17 | S4 − P | -1.59 | [-4.20, +1.08] | below threshold |
| Qwen Instruct | Tolerant, 17 and 29 | P − L | +7.60 | [+5.53, +9.70] | clear |
| Qwen Instruct | Tolerant, 17 and 29 | P − R | +4.52 | [+2.42, +6.62] | clear |
| Qwen Instruct | Tolerant, 17 and 29 | R − L | +3.09 | [+1.08, +5.15] | clear |

Strict boxed-letter accuracy on 1,572 questions is primary. The tolerant extraction is a parallel check. Additional seed-29 evaluations covered L at 3e-5 and P at 3e-5. R retained only the shared B3 rate of 1e-5. Two-seed rate choices use only each arm’s shared rates.

More questions improved strict LogiQA accuracy on seed 17 after learning-rate selection. P also outperformed R, while R scored higher than L. All three differences met the single-seed threshold.

#### Sensitivity to rate selection · strict, both seeds

| Selection | P − L | P − R | R − L | R − L 95% CI | R − L decision |
| --- | --- | --- | --- | --- | --- |
| Odd/even cross-fitting (registered) | +7.60 | +4.55 | +3.05 | [+1.05, +5.09] | clear |
| Fixed 1e-5 | +6.65 | +4.39 | +2.26 | [+0.22, +4.36] | indeterminate |
| Full-test maxima (descriptive) | +6.33 | +4.55 | +1.78 | [-0.19, +3.82] | indeterminate |

P outperformed both L and R under all three calculations. R scored higher than L in each, but only the registered cross-fitted difference cleared 3 points. It was +4.64 points on seed 17 and +1.46 on seed 29. The tolerant scores give the same three cross-fitted decisions.

L selected 1e-5 on the odd questions and 3e-5 on the even ones. Both choices performed worse on the opposite half. The resulting L accuracy was 41.86%, below either fixed rate (42.65% and 43.13%). R had a single shared rate, so the lower cross-fitted L score widened R − L.

Moving P from 1e-5 to 3e-5 raised the seed-17 count from 761 to 790 and lowered the seed-29 count from 789 to 765. Averaging the two seeds gives 49.30% and 49.46%. For R on seed 17, the higher rate reduced the count from 729 to 637. For L, the small increase from 675 to 677 triggered a second-seed run.

S4 had one seed and stopped at 1e-5. Using all available rates for each arm as registered, S4 − P was -1.59 pp (95% CI -4.20 to +1.08). With both arms limited to the three rates in [B4-2](b4/b4_2/README.md), the same comparison was +0.25 pp (95% CI -2.29 to +2.80). Both fall below the threshold.

## Execution and reconciliation

From 2026-12-12 04:28:49 to 2026-12-12 19:01:37 UTC, 14.55 hours elapsed from the platform check to the last weight removal. We completed 57 on card 0, 16 on card 1. After finishing LogiQA, card 1 took 3 MATH runs from the end of card 0’s queue. No training or evaluation phases overlapped on the same device.

All 73 new fits were reviewed before launch. The run set includes 64,896 optimizer steps, 73 greedy evaluations and 30 sampled evaluations. The [independent recount](verification/RECOUNT.json) covered 497,118 fresh responses. No training run required a retry, and no cells were missing or invalidated. The two reused MATH B0 endpoints and prior H4, H3 and B3 evidence are excluded from the fresh totals.

All 38 runs with first-step references passed. The largest absolute difference was 0.0000, with tolerance 0.0002. Another 11 runs had no matching reference. The 24 H5 seed-29 measurements are shown side by side by learning rate in the [H5 report](h5/README.md).

The smallest free-space margins above the admission thresholds were 29.24 GiB on the training volume and 124.68 GiB on the evaluation volume. The host verified the public Git tree and file digests before retiring 112 new weight shards (380.81 GiB cumulatively). Timestamped actions are linked from each block report.

The [host reconciliation](verification/HOST.json) checked 184 prior training entries including aliases and 97 distinct prior shards. It compared manifest and trainer-state hashes plus shard sizes and nanosecond modification times. It also checked the 30 permanent Addendum 6 entries, including the 13 V1 names, and the eight previous retirements. All 13 new LogiQA raw outputs were retained. Re-export matched the public choices. The seven original B3 raw files and label hashes were unchanged.

All eight published block analyses replayed byte for byte at their pinned commits. A separate program reconstructed all rate selections, 477 contrasts across the eight snapshots (including overlapping LogiQA results), bootstrap draw digests and all 36 prediction decisions from the public labels. The review branch was checked every five minutes. All 182 fetches through the recorded audit succeeded.

The [numeric scoring replay](verification/RESCORE.json) regenerated 126 label files byte for byte from published responses, including 476,682 new answers and 64,079 earlier answers. The host separately reproduced the public LogiQA choices from private files.

[Operations](verification/OPERATIONS.json) · [Complete release and retirement ledger](CLOSEOUT.json) · [Reproduction instructions](verification/README.md)

## Platform check

The first platform check passed. The F1 run with 4,096 questions, one solution and one epoch reached a first-step loss of **0.4926**. All five retained references for Llama Instruct, the same training file and seed 17 also gave 0.4926. The maximum absolute difference was 0.0000 against a tolerance of 0.0002. The run used 512 optimizer updates at 3e-6.

This is a new two-A800 server instance with a restored environment. Treat the host and system volume as changed from Addendum 6. The previous card was `GPU-2ce00b18-0986-ac24-ed28-55f9be4c333b`. Card 0 now uses `GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb`. The prior checkout and environment files have new creation times on the system volume. The provider's physical disk identity is unavailable. The retained data and the first-step comparison provide the reproducibility checks across the migration.

## Review and evidence

H5, F1 and T2 used packet A at `ffc0c32fc8fbe6e51270bd3164952d3b7ff54567` under the acceptance at `4cf96117053386c758af6f17e6e19839e8ddd690` on the review branch. The reviewer required the F1 platform check before H5. The remaining five F1 runs followed H5 and preceded T2. [Packet A](../amendment11_addendum7_review_a_v1/README.md) · [Native CPU checks](verification/native-a.json) · [Scientific checkout](verification/a-checkout.json)

The [numeric evidence index](INDEX.json) links to each evaluated checkpoint. Each `VERIFIED.json` records the original archive digests, measured storage, phase order, routing and first-step references. The public archives preserve the training data, effective recipe, trainer state, question order, numeric-task token sequences and labels. Two decoded responses have generated directory prefixes masked as described below. Runtime logs and machine-specific configuration files stay on the host. The archives use repository-relative template names and a portable worker command. The generation-manifest and sampled-source digests are rebound to these public bytes. The registered checkpoint names use the fixed project mount defined in the evaluation code. The receipt lists every changed or omitted member by digest.

Each `RETIREMENT.json` records the public evidence commit, independent Git tree and SHA-256 checks on the host, and UTC times for each removed weight shard. Other checkpoints remain protected. The LogiQA release uses a separate index and the B3 choice-only schema. Its private input and raw response text stay on the host.

All blocks are exploratory. The scientific rules and predictions follow [revision 1](https://github.com/Townzc/2P1R_Reasoning_Post/blob/e1002b9213507349dcefb32b3912c4989b3212ef/audit/claude/20261211a/P012_AMENDMENT_11_ADDENDUM_7.md). [Revision 2](https://github.com/Townzc/2P1R_Reasoning_Post/blob/c19df01416128de911706b2eef6c868d68ff4135/audit/claude/20261211a/P012_AMENDMENT_11_ADDENDUM_7.md) changed only the device schedule. Packet C passed review before the first M1 launch.

## Two-card generation checks

B4 used packet B at `ac69f89b9192043998736c4c16b0ef2594337c6e` under acceptance `88c5eed75457ba01ad87b4d42e1f3002de35cf32`. On each device, the CUDA UUID matched the NVML UUID. Each worker saw exactly one card. [Packet B](../amendment11_addendum7_review_b_v1/README.md) · [Timestamped probe outputs](verification/GPU_PROBES.json)

| Probe | CUDA UUID | NVML UUID |
| --- | --- | --- |
| `--probe 0` | `GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb` | `GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb` |
| `--probe 1` | `GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08` | `GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08` |

The standalone check on card 1 preceded its first B4 training. Card 0 completed its first F1 evaluations under Packet A before the Packet B verdict arrived. Both F1 workers ran the identical `bind_numeric_device` check before generation. The standalone check on card 0 followed F1 and preceded the first H5 evaluation and all Packet B evaluations.

## First F1 endpoint

Greedy scoring found 724 of 1,319 correct (54.89%). The frozen eight-draw sample yielded 49.05% across 10,552 responses. The formula predicted 55.22%, an observed error of −0.33 percentage points.

## Evidence and reproduction

[Independent checks](verification/README.md) · [GSM8K and MATH index](INDEX.json) · [LogiQA choice index](b4/INDEX.json)

## Public text masks for two generated responses

Privacy screening found directory-like strings in two Llama base samples at 1e-6. Both originated in generated text. The public copy replaces only the directory prefixes with `[generated-directory]`. The complete native files remain on the host. Each receipt records the hashes of the original and published streams and affected records.

| Cell and receipt | GSM8K question | Draw (zero-based) | Replacements |
| --- | --- | --- | --- |
| [K8](cells/h5_llama_base_gsm8k_p512_k8_e2_lr1em06_s29/VERIFIED.json) | 0912 | 4 | 108 |
| [R](cells/h5_llama_base_gsm8k_p512_k1_e16_lr1em06_s29/VERIFIED.json) | 0229 | 7 | 1 |

Both runs retain all 10,552 samples. Token IDs, prompts, seeds, lengths, termination flags and labels are unchanged. On the host, the frozen scorer reproduced the same extracted answer and label on each rendering. The generation-completion and scoring manifests bind the released response bytes. Each model was trained and evaluated once. Export resumed after the privacy checks.

## M1 device routing

[Packet C](../amendment11_addendum7_review_c_v1/README.md) was accepted at `a1a739d45b9b51cbcf3fe9c374a699b7fd81801b` for `fedc82205a8dfcaa3679e8ac7dfd342e4d88125f`. The scheduling change permits an idle card to take one eligible, unstarted cell from the tail of the other queue. Card 1 takes only M1 after B4. Card 0 can take B4 after the numerical queue. H5, F1 and T2 remain on card 0 under A. B4 remains on B. Each M1 student uses a single approved commit. Each training run and its evaluation stay on the same card.

All 32 M1 CPU checks matched packet B on the host under each device argument. [M1 bindings](verification/m1-bindings.json) · [Host checks](verification/native-c.json) · [Checkout verification](verification/c-checkout.json)
