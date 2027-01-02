# C1 · Descriptive measurements

**[Independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/REVIEW_C1_QWEN_MATH_AND_CLOSEOUT.md) passed.** The [verdict](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e897970cdb45ca67aab17da86277ec62b927/audit/claude/20270102f/VERDICT_C1_QWEN_MATH.json) covers the results at `091e729c6`.

The [analysis](ANALYSIS.json) covers 300 M1 settings, all four prompt comparisons and 24 one-draw MATH evaluations. Fourteen M1 measurements use verified exact reconstructions. The three untuned draws share one holdout per model and task. These measurements do not enter the original C1 decisions or predictions.

## M1 · Teacher-forced token accuracy at 3e-6

Each entry divides the number of correct next-token predictions by the total supervised tokens across three draws. We used the training labels, including the terminator, and excluded masked positions. The first two columns of scores use the common 512-question training subset. The last two use the first solution for each held-out question. The [full results](ANALYSIS.json) include all rates, draws and evaluated checkpoints, with token counts and loss sums.

| Task and student | Train L | Train R, pass 8 | Held out L | Held out R, pass 16 |
|---|---:|---:|---:|---:|
| GSM8K · Llama Instruct | 92.02% | 99.94% | 87.80% | 86.55% |
| GSM8K · Qwen Instruct | 90.89% | 99.93% | 89.30% | 88.15% |
| MATH · Llama Instruct | 88.99% | 99.93% | 86.00% | 83.96% |
| MATH · Qwen Instruct | 87.63% | 99.76% | 86.69% | 84.28% |

## M2 · Untuned prompt selection

The three validation counts use the same 500 questions per task. The highest count wins, with ties resolved from left to right. Only the winner goes to the test set. The last column subtracts the untuned test score from the three-draw C1 mean for L, in percentage points. The [prompt definitions and selection rule](../../amendment11_addendum9_review_b_v3/PREDICTIONS.json) are separate from C1 model selection.

| Task and student | omi2 | li_release_math | custom | Selected | Untuned test | L − untuned |
|---|---:|---:|---:|---|---:|---:|
| GSM8K · Llama Instruct | 20 | 169 | 359 | custom | 662/1,319 (50.19%) | +1.04 |
| GSM8K · Qwen Instruct | 362 | 285 | 436 | custom | 968/1,319 (73.39%) | −5.21 |
| MATH · Llama Instruct | 151 | 245 | 287 | custom | 1,576/5,000 (31.52%) | −0.20 |
| MATH · Qwen Instruct | 307 | 292 | 331 | custom | 2,725/5,000 (54.50%) | −8.58 |

## M3 · Sampled MATH accuracy at 3e-6

Each of the 24 final checkpoints produced one completion per question at temperature 0.7. The [seed list](../../amendment11_addendum9_review_b_v3/M3_SEEDS.json) assigns 20261203 plus the zero-based question index. Accuracy averages all three draws. Paired 95% intervals resample the 5,000 questions after averaging draws. Differences are in percentage points.

| Student | L | P | K8 | R | L − R | P − L |
|---|---:|---:|---:|---:|---:|---:|
| Llama Instruct | 27.58% | 28.24% | 27.65% | 23.63% | +3.95 [+3.18, +4.72] | +0.66 [−0.11, +1.40] |
| Qwen Instruct | 38.83% | 40.67% | 39.79% | 35.19% | +3.64 [+2.79, +4.49] | +1.83 [+1.00, +2.66] |

At the same 3e-6 rate and final checkpoints, L minus R was 6.81 points with greedy decoding and 3.95 points with sampling for Llama Instruct. The gap was 10.01 points with greedy decoding and 3.64 points with sampling for Qwen Instruct. The [C1 primary comparison](../analysis/combined/README.md) selects a separate learning rate for each allocation and draw.

## Frozen descriptive predictions

| Prediction | Registered criterion | Met |
|---|---|---|
| N1-a | L pooled p512_k1 token accuracy ≥ 85% for each of four pairs. | Yes |
| N1-b | R epoch 8 pooled p512_k1 token accuracy ≥ 97% for each of four pairs. | Yes |
| N1-c | R epoch 16 pooled holdout500_k1 token accuracy &lt; L for each of four pairs. | Yes |
| N2-a | Selected untuned Llama Instruct MATH test accuracy ≥ 25%. | Yes |
| N2-b | Mean primary C1 L accuracy on Llama Instruct MATH minus N2-a model accuracy ≥ 3 percentage points. | No |
| N3-a | Pooled Llama Instruct MATH sampled L minus R ≥ 3 percentage points and paired 95% interval excludes zero. | Yes |
| N3-b | Pooled Llama Instruct MATH sampled P minus L within [-3, 3] percentage points. | Yes |

These seven checks are separate from the [15 C1 predictions](../analysis/combined/README.md).
