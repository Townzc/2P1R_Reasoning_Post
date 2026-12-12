# E2 · Six epoch ladders

Each row holds the student, training file, seed (17) and rate fixed. Accuracy is in percent. LogiQA uses strict boxed answers. The four training doses were 128, 256, 512 and 1,024 updates.

![Accuracy at four epoch counts for three GSM8K, two MATH and one LogiQA setting](EPOCHS.svg)

[Vector figure](EPOCHS.svg) · [Reproduction script](../verification/figures.py)

| Task | Student | Rate | 2 epochs (L) | 4 epochs | 8 epochs | 16 epochs (R) | Strict decline |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GSM8K | Llama Instruct | 3e-6 | 49.51 | 45.79 | 47.31 | 47.61 | No |
| GSM8K | Llama base | 1e-5 | 15.47 | 17.06 | 14.48 | 13.50 | No |
| GSM8K | Qwen 1.5B Instruct | 3e-6 | 67.02 | 70.36 | 62.93 | 65.66 | No |
| MATH | Llama Instruct | 3e-6 | 31.18 | 28.88 | 24.18 | 24.88 | No |
| MATH | Qwen 1.5B Instruct | 3e-6 | 45.80 | 44.28 | 36.64 | 35.28 | Yes |
| LogiQA | Qwen 1.5B Instruct | 1e-5 | 42.94 | 46.18 | 44.47 | 46.37 | No |

The prespecified strict decline failed for Llama Instruct on MATH. The four observed points are reported separately.

Both interior LogiQA scores matched or exceeded the two-epoch baseline.

3 of the six interior GSM8K scores were within three percentage points of L.

The five-of-six stability prediction failed. The changes outside the band were Llama Instruct at 4 epochs (-3.71 pp), Qwen 1.5B Instruct at 4 epochs (+3.34 pp), Qwen 1.5B Instruct at 8 epochs (-4.09 pp).

## Frozen predictions

| ID | Prediction | Supported |
| --- | --- | --- |
| E2-a | Llama MATH accuracy strictly decreases | No |
| E2-b | Qwen MATH accuracy strictly decreases | Yes |
| E2-c | Both MATH four-epoch scores trail L by at least 1.5 pp | Yes |
| E2-d | Neither new LogiQA point falls below L | Yes |
| E2-e | Eight epochs exceed LogiQA L by at least 2 pp | No |
| E2-f | Both new LogiQA points are at or below P | Yes |
| E2-g | At least five of six new GSM8K points are within 3 pp of L | No |

[Combined tables](ANALYSIS.json) · [GSM8K and MATH contrasts](../e2/README.md) · [Strict and tolerant LogiQA contrasts](../logiqa/e2_logiqa/README.md)

The two new points in every row are compared separately with both endpoints by paired question bootstrap. The constituent reports contain 95% intervals, evidence links and first-step checks.
