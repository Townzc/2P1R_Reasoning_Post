# Addendum 14 · Expanded GSM8K grid

**Independent review of the GSM8K results is pending.** The [MATH predictions](analysis/MATH_N.json) passed [independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/7e07e8979/audit/claude/20270102f/VERDICT_C1_QWEN_MATH.json) together with C1.

## Results

After expanding the learning-rate grid, training on eight times as many questions (P) still outperformed 16 passes over the original questions (R) for both students. The two-pass control (L) and final R met the registered equivalence test for Llama. The Qwen interval for L minus R reached +3.16 points, just outside the ±3-point margin, so that comparison remains indeterminate. When validation selected both the rate and stopping epoch for R (R\*), the L minus R\* intervals were inside the margin for both students.

| Student | L | P | K8 | R | R\* | P − R | L − R |
|---|---:|---:|---:|---:|---:|---:|---:|
| Llama Instruct | 51.18% | 55.77% | 54.18% | 50.24% | 52.01% | +5.53 [+3.82, +7.23] | +0.94 [−0.63, +2.55] |
| Qwen Instruct | 69.72% | 72.15% | 72.23% | 68.13% | 70.63% | +4.02 [+2.30, +5.71] | +1.59 [+0.08, +3.16] |

Each accuracy is the mean greedy test accuracy over three training draws. The last two columns give differences in percentage points with paired 95% intervals. The [registered analysis](analysis/README.md) gives the choices by draw, the fixed-rate checks and all six B decisions. The [original C1 grid](../amendment11_addendum9_results_v1/analysis/combined/README.md) motivated these additional rates. The comparisons apply to short solutions.

## Evaluation and timing

All six final R selections chose the new 3e-7 rate. Five of six L selections chose 5e-6. Only those five new L checkpoints and the six final R checkpoints received eight samples per test question. Each of the 30 checkpoints received greedy validation and greedy testing, plus [M1](measurements/). The [evidence archives](evidence/) contain 170,642 responses. The 30 [retirement records](retirements/) bind the released files to the weights used.

B took 2.7783 GPU hours and 2.9536 elapsed hours, including scoring and receipt waits in elapsed time. The [ledger](analysis/LEDGER.json) counts all 72 accelerator processes. Cumulative GPU time reached 59.1849 hours. The current instance had been on for 10.5206 hours. Across the recorded sessions, elapsed instance time reached 64.5800 hours. Periods without a usable clock remain unmeasured.

## Reproducing the transfer to S1

The original isolated deployment omitted a CPU import used by the S1 request reader. Its preflight failed before S1 launched. We added [a11_addendum9_data.py](https://github.com/Townzc/2P1R_Reasoning_Post/blob/1d88f8bdb55befbe7ea1bca20ed4ca5b2c0e92ef/experiments/p012/a11_addendum9_data.py) from the same reviewed commit. This file is byte-identical in the approved C1 and S1 versions.

The [deployment check](verification/STAGE_S1.json) lists the original 110 paths and hashes and the one additional file. In a clean directory we reproduced the import error with the original files, then reran the S1 flow check with that file included. All four returned hashes matched the S1 admission record. Existing files, training requests and scores stayed unchanged. The failed check used no accelerator process.
