# Qwen3.5 LoRA learning rates and seed replication

**Combined analysis pending independent review.** The [numeric report](ANALYSIS.json) includes the 24 result hashes, exact learning rates and unrounded contrasts. Accuracy is in percent. Differences and paired 95% intervals are in percentage points. Intervals use 10,000 question resamples at seed 20261217 and describe one training seed at a time. They do not measure training-seed variability.

## T4 · Qwen3.5-4B, seed 17

Each arm uses its unique highest holdout count out of 500. The historical checkpoint received only a validation evaluation. Its original test scores are reused. Every selected rate is one of the two lower rates.

| Task | Arm | Original | 1.635e-4 | 4.905e-5 | Chosen rate |
|---|---|---:|---:|---:|---:|
| GSM8K | L | 462 | 465 | 463 | 0.0001635 |
| GSM8K | P | 451 | 471 | 470 | 0.0001635 |
| GSM8K | R | 377 | 459 | 439 | 0.0001635 |
| MATH | L | 330 | 337 | 331 | 0.0001635 |
| MATH | P | 317 | 341 | 347 | 4.905e-05 |
| MATH | R | 227 | 296 | 303 | 4.905e-05 |

| Task and learning rate | L | P | R | L − R | P − R | P − L |
|---|---:|---:|---:|---:|---:|---:|
| **GSM8K · selected** | 90.07 | 92.49 | 87.41 | +2.65 [+0.91, +4.40] | +5.08 [+3.49, +6.67] | +2.43 [+0.99, +3.87] |
| GSM8K · 0.0004905251 | 89.08 | 85.90 | 72.40 | +16.68 [+14.33, +19.11] | +13.50 [+11.07, +16.00] | -3.18 [-5.16, -1.29] |
| GSM8K · 0.0001635 | 90.07 | 92.49 | 87.41 | +2.65 [+0.91, +4.40] | +5.08 [+3.49, +6.67] | +2.43 [+0.99, +3.87] |
| GSM8K · 4.905e-05 | 90.45 | 90.07 | 84.61 | +5.84 [+3.94, +7.73] | +5.46 [+3.49, +7.43] | -0.38 [-1.97, +1.21] |
| **MATH · selected** | 66.74 | 66.84 | 58.94 | +7.80 [+6.50, +9.10] | +7.90 [+6.62, +9.20] | +0.10 [-1.04, +1.24] |
| MATH · 0.0004905251 | 65.60 | 60.06 | 46.56 | +19.04 [+17.66, +20.40] | +13.50 [+12.14, +14.84] | -5.54 [-6.78, -4.28] |
| MATH · 0.0001635 | 66.74 | 68.96 | 59.84 | +6.90 [+5.60, +8.16] | +9.12 [+7.84, +10.40] | +2.22 [+1.06, +3.40] |
| MATH · 4.905e-05 | 66.50 | 66.84 | 58.94 | +7.56 [+6.24, +8.88] | +7.90 [+6.62, +9.20] | +0.34 [-0.80, +1.44] |

## T5 · GSM8K, original learning rate

Seed 17 is the existing checkpoint. Seed 29 is the replication. The 4B original-rate row for seed 17 is the same evidence used in T4. The large 4B difference at the original rate is specific to that setting.

| Student, seed and rate | L | P | R | L − R | P − R | P − L |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3.5-4B · 17 · 0.0004905251 | 89.08 | 85.90 | 72.40 | +16.68 [+14.33, +19.11] | +13.50 [+11.07, +16.00] | -3.18 [-5.16, -1.29] |
| Qwen3.5-4B · 29 · 0.0004905251 | 89.84 | 87.41 | 73.16 | +16.68 [+14.33, +19.11] | +14.25 [+11.90, +16.68] | -2.43 [-4.17, -0.68] |
| Qwen3.5-9B · 17 · 0.0004729791 | 92.65 | 91.89 | 83.70 | +8.95 [+6.97, +10.99] | +8.19 [+6.22, +10.24] | -0.76 [-2.27, +0.76] |
| Qwen3.5-9B · 29 · 0.0004729791 | 91.58 | 90.98 | 82.94 | +8.64 [+6.52, +10.77] | +8.04 [+6.07, +10.08] | -0.61 [-2.27, +0.99] |

## Registered predictions

T4-a met · T4-b unmet · T4-c met · T5-a met

T4-a and T4-b require L − R of at least 3 points at both lower rates for MATH and GSM8K, respectively. T4-b misses that threshold on GSM8K at 1.635e-4. T4-c requires MATH P − L of at most 3 points at both lower rates. T5-a requires L − R of at least 3 points for both students at the original rate on seed 29.

Uncached token charges are bounded by USD 27.379879672 for T4 including six validation-only runs and USD 10.545632528 for T5. Historical training and test evaluations are counted only in their original blocks.

Reproduce this summary offline from the repository root.

~~~sh
python -B -m operations.p012.a11_addendum11_t45_analysis --verify
~~~
