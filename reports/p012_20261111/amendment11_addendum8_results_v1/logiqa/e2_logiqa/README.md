# E2 · LogiQA epoch ladder

Scientific commit `12deec33d9f83ca4728e2a2dca2770f439f60644`. [Frozen analysis](ANALYSIS.json) · [Input index](../E2_LOGIQA_INDEX.json) · [Reconciliation](RECONCILIATION.json)

## Frozen predictions

| ID | Prediction | Supported |
| --- | --- | --- |
| E2-d | Neither new LogiQA point falls below L | Yes |
| E2-e | Eight epochs exceed LogiQA L by at least 2 pp | No |
| E2-f | Both new LogiQA points are at or below P | Yes |

## Analysis

Intervals use 10,000 paired bootstrap resamples of test questions. The threshold requires an absolute gap of at least three percentage points and a 95% interval excluding zero. A directed prediction requires a positive difference.

Both interior points reuse the 512-parent L file at seed 17. L is two epochs and R is sixteen. Each interval resamples question IDs jointly.

The original Qwen P reference is 761/1,572 (48.41%) at 1e-5.

### Qwen 1.5B Instruct · strict at 1e-5

| Epochs | Steps | Correct | Accuracy % |
| --- | --- | --- | --- |
| 2 | 128 | 675 | 42.94 |
| 4 | 256 | 726 | 46.18 |
| 8 | 512 | 699 | 44.47 |
| 16 | 1024 | 729 | 46.37 |

The four points do not form a strictly decreasing sequence.

| Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- |
| E4 − L | +3.24 | [+0.64, +5.92] | threshold met |
| E4 − R | -0.19 | [-2.86, +2.54] | below threshold |
| E8 − L | +1.53 | [-1.15, +4.26] | below threshold |
| E8 − R | -1.91 | [-4.52, +0.76] | below threshold |

### Qwen 1.5B Instruct · tolerant at 1e-5

| Epochs | Steps | Correct | Accuracy % |
| --- | --- | --- | --- |
| 2 | 128 | 675 | 42.94 |
| 4 | 256 | 726 | 46.18 |
| 8 | 512 | 700 | 44.53 |
| 16 | 1024 | 730 | 46.44 |

The four points do not form a strictly decreasing sequence.

| Contrast | Δ pp | 95% CI | Decision |
| --- | --- | --- | --- |
| E4 − L | +3.24 | [+0.64, +5.92] | threshold met |
| E4 − R | -0.25 | [-2.93, +2.48] | below threshold |
| E8 − L | +1.59 | [-1.08, +4.33] | below threshold |
| E8 − R | -1.91 | [-4.52, +0.76] | below threshold |

The public LogiQA record includes only identifiers, draw indices, answer letters, recognition categories and token counts for each response. Private text stays on the training host.

## Execution

Time sums recorded training and evaluation phases. Each endpoint ran on one physical GPU. The evidence index links the files used by the estimator.

| Student | Task | Arm | Rate | Seed | GPU | Minutes | Evidence | Weights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen 1.5B Instruct | LogiQA | E4 | 1e-5 | 17 | 1 | 24.56 | [Receipt](../cells/e2_qwen_logiqa_e4_lr1em05_s17/VERIFIED.json) | [Retired](../cells/e2_qwen_logiqa_e4_lr1em05_s17/RETIREMENT.json) |
| Qwen 1.5B Instruct | LogiQA | E8 | 1e-5 | 17 | 1 | 39.61 | [Receipt](../cells/e2_qwen_logiqa_e8_lr1em05_s17/VERIFIED.json) | [Retired](../cells/e2_qwen_logiqa_e8_lr1em05_s17/RETIREMENT.json) |

## First-step loss

Each comparison uses all available runs with the same student, training bytes and seed. The maximum allowed difference is 0.0002. Recorded means no earlier match was available.

| Student | Task | Arm | Rate | Seed | GPU | Steps | Loss | References | Check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen 1.5B Instruct | LogiQA | E4 | 1e-5 | 17 | 1 | 256 | 1.1939 | 9 | Pass |
| Qwen 1.5B Instruct | LogiQA | E8 | 1e-5 | 17 | 1 | 512 | 1.1939 | 10 | Pass |
