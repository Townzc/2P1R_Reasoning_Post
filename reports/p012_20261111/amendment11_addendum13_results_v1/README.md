# T6 · Lower-rate short rewrites on Inkling-2-Mini-Base

**Independent review passed.** The review at `feb8bd0db` covers both new fits and the T6-f analysis published at `7189f6703`. The original files retain their status at publication. The two new P fits use seeds 17 and 29. All other rows come from the published T3 and T6 comparisons. Each fit uses the same 1,000 MATH test questions.

At 1.575e-4, P minus R was +0.95 percentage points, with a paired 95% interval of [-1.20, +3.10]. The net change was +19 correct answers over 2,000 paired observations. T6-f required at least 60 more correct answers, so it failed.

At 4.725e-4 the gap was +4.20 points [2.00, 6.35]. At the lower rate, P averaged 69.55% and R averaged 68.60%. P answered 23 more questions correctly at seed 17 and four fewer at seed 29. The lower-rate interval contains zero and extends beyond the +3 point equivalence limit. The registered classification is indeterminate.

[Registered design](../amendment11_addendum13_review_v1/README.md) · [Paired differences at both rates](analysis/README.md) · [Full numerical results](analysis/ANALYSIS.json)

| Initial rate | Allocation | Seed | Correct | Correct in body | Registered finish | Natural stop |
|---:|---|---:|---:|---:|---:|---:|
| 4.725e-4 | [L](../amendment11_addendum11_t3_results_v1/t3_concise_l_s17/RESULT.json) | 17 | 695 | 695 | 962 | 962 |
| 4.725e-4 | [L](../amendment11_addendum11_t3_results_v1/t3_concise_l_s29/RESULT.json) | 29 | 665 | 665 | 978 | 978 |
| 4.725e-4 | [P](../amendment11_addendum11_t3_results_v1/t3_concise_p_s17/RESULT.json) | 17 | 679 | 679 | 987 | 987 |
| 4.725e-4 | [P](../amendment11_addendum11_t3_results_v1/t3_concise_p_s29/RESULT.json) | 29 | 691 | 691 | 980 | 980 |
| 4.725e-4 | [R](../amendment11_addendum11_t3_results_v1/t3_concise_r_s17/RESULT.json) | 17 | 650 | 650 | 970 | 970 |
| 4.725e-4 | [R](../amendment11_addendum11_t3_results_v1/t3_concise_r_s29/RESULT.json) | 29 | 636 | 636 | 960 | 960 |
| 1.575e-4 | [L](../amendment11_addendum12_results_v1/t6_concise_l_s17/RESULT.json) | 17 | 694 | 694 | 978 | 978 |
| 1.575e-4 | [L](../amendment11_addendum12_results_v1/t6_concise_l_s29/RESULT.json) | 29 | 684 | 684 | 986 | 987 |
| 1.575e-4 | [P](t6_concise_p_s17/RESULT.json) | 17 | 695 | 695 | 987 | 988 |
| 1.575e-4 | [P](t6_concise_p_s29/RESULT.json) | 29 | 696 | 696 | 988 | 988 |
| 1.575e-4 | [R](../amendment11_addendum12_results_v1/t6_concise_r_s17/RESULT.json) | 17 | 672 | 672 | 974 | 974 |
| 1.575e-4 | [R](../amendment11_addendum12_results_v1/t6_concise_r_s29/RESULT.json) | 29 | 700 | 699 | 949 | 949 |

Each count uses all 1,000 questions. The primary score checks the final boxed answer in the full output. A natural stop is the SDK stop flag. A registered finish additionally requires token 200006 at the end.

The paired analysis first averages the seed differences for each question and then resamples questions. P and R both present 8,192 examples, with different numbers of distinct questions and tokens. L presents 1,024 examples. This comparison concerns short rewrites. The common training prefix favors questions whose solutions fit the length limit.

The two new fits and evaluations cost USD 5.8923059 at uncached token prices, including any discarded work. The earlier comparison rows incur no new charges.

## How the gap changed with learning rate

**Post hoc comparison.** The P − R gap shrank by 3.25 percentage points [0.35, 6.10] when the initial learning rate fell from 4.725e-4 to 1.575e-4. Most of the change came from R. This direct paired comparison uses the same question and seed in both conditions.

| Lower rate minus default rate | Change in accuracy, pp | 95% interval |
|---|---:|---:|
| L | +0.90 | [−1.25, +3.00] |
| P | +1.05 | [−0.90, +3.00] |
| R | +4.30 | [+2.25, +6.35] |

The [replay script](rate_change.py) computes the six changes from the published per-question outcomes. It averages paired changes across seeds 17 and 29, then resamples the 1,000 questions 10,000 times with PCG64 seed 20261217. The [results and hashes](CROSS_RATE.json) use the default gap minus the lower-rate gap for contrasts and the lower rate minus the default rate for individual allocations. These descriptive results leave T6-f unchanged.
