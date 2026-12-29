# Second training draw · Qwen3.5-4B on GSM8K

**Pending review.** The new draw uses seed 17 and the rates selected on the first draw. We used all 1,319 test questions and no validation search.

| Draw | L (%) | R (%) | L minus R (pp) | Paired 95% interval (pp) | Decision |
|---|---:|---:|---:|---|---|
| First, seeds 17 and 29 | 89.58 | 89.69 | -0.11 | [-1.40, +1.21] | Reference |
| Second, seed 17 | 91.28 | 89.23 | +2.05 | [+0.45, +3.64] | indeterminate |
| Equal draw weights | 90.43 | 89.46 | +0.97 | [-0.11, +2.05] | equivalent |

The paired bootstrap resamples questions 10,000 times with seed 20261217. The first draw averages its two seeds before the draws receive equal weight. Equivalence requires both interval endpoints strictly inside ±3 points. These intervals condition on the training draws.

R training loss per supervised token was 0.349943 on pass 2 and 0.234722 on pass 16. The ratio was 0.670742.

| Prediction | Met |
|---|---|
| D-a | True |
| D-b | True |
| F-e | False |

D-a is restricted to GSM8K. MATH did not reach pass 16 or evaluation. D-c through D-e and the 9B predictions F-a through F-d have no outcome.

The GSM8K pair used at most USD 1.982700708. Cumulative training and sampling cost including the interrupted MATH fit was at most USD 285.482324823. Storage is separate.

[Analysis and file hashes](ANALYSIS.json) · [R](../a11_17_t8_4b_gsm8k_r_d20261203_s17/RESULT.json) · [L](../a11_17_t8_4b_gsm8k_l_d20261203_s17/RESULT.json)
