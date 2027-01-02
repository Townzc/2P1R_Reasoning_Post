# Additional GSM8K rates and the MATH predictions

**Pending independent review.** The additional rates were chosen after examining the original GSM8K grid. The expanded GSM8K grid is the main comparison. The [original grid](../../amendment11_addendum9_results_v1/README.md) remains the appendix comparison with its original decisions.

## GSM8K after holdout selection

| Student | P minus R | L minus R | L minus R* | K8 minus R at 3e-7 |
|---|---:|---:|---:|---:|
| qwen_instruct | +4.02 [+2.30, +5.71] clear | +1.59 [+0.08, +3.16] indeterminate | -0.91 [-2.10, +0.30] equivalent | -0.05 [-1.42, +1.31] equivalent |
| llama_instruct | +5.53 [+3.82, +7.23] clear | +0.94 [-0.63, +2.55] equivalent | -0.83 [-2.27, +0.63] equivalent | -0.08 [-1.77, +1.57] equivalent |

| Student | Draw | L rate | R rate | R* rate | R* epoch |
|---|---:|---:|---:|---:|---:|
| qwen_instruct | 20261203 | 5e-06 | 3e-07 | 3e-06 | 2 |
| qwen_instruct | 20261204 | 5e-06 | 3e-07 | 1e-06 | 4 |
| qwen_instruct | 20261205 | 5e-06 | 3e-07 | 3e-06 | 2 |
| llama_instruct | 20261203 | 5e-06 | 3e-07 | 3e-06 | 2 |
| llama_instruct | 20261204 | 3e-06 | 3e-07 | 1e-06 | 4 |
| llama_instruct | 20261205 | 5e-06 | 3e-07 | 1e-06 | 4 |

## MATH with the original grid

Over ten prospective targets the mean absolute error was 0.591 pp for log G interpolation and 1.175 pp for the step-128 benchmark.

| Student | P minus R | L minus R | P minus R at 3e-7 | K8 minus R at 3e-7 |
|---|---:|---:|---:|---:|
| llama_instruct | +1.01 [+0.29, +1.74] equivalent | +0.19 [-0.47, +0.82] equivalent | -0.14 [-0.90, +0.64] equivalent | +0.08 [-0.65, +0.81] equivalent |
| qwen_instruct | -0.32 [-1.15, +0.48] equivalent | +0.06 [-0.57, +0.69] equivalent | -0.56 [-1.26, +0.13] equivalent | -0.13 [-0.83, +0.55] equivalent |

Differences use percentage points with paired 95% bootstrap intervals. Unmarked contrasts compare individually selected learning rates. Fixed-rate comparisons are labelled with their shared rate. R* selects among validation checkpoints. The [full precision report](ANALYSIS.json) includes the eight-draw summaries and marks missing intermediate sampled comparisons.

## Prediction checks

| Prediction | Met |
|---|---|
| N-a | True |
| N-b | True |
| N-c | False |
| N-d | True |
| N-e | True |
| N-f | True |
| N-g | True |
| N-h | True |
| B-a | True |
| B-b | True |
| B-c | True |
| B-d | True |
| B-e | True |
| B-f | True |

These comparisons concern short solutions. The 0.1 training loss threshold describes C1 full fine-tuning only. The original decisions remain frozen.

## A800 time

| Block GPU hours | Cumulative GPU hours | Block wall hours | Instance uptime in hours |
|---:|---:|---:|---:|
| 2.778 | 59.185 | 2.954 | 10.521 |

Elapsed time includes scoring and receipt waits. Accelerator hours include failed attempts. A clock that spans an instance restart is marked unavailable.
