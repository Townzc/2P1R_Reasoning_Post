# Inkling short rewrites at two learning rates

**Review pending.** All rates were fixed before the new P runs. The two original R cells at the lower rate are reused.

Each seed uses the same 1,000 MATH questions. Differences are percentage points. The 95% intervals use 10,000 paired question resamples after averaging over available seeds. A single seed carries no classification or prediction decision.

| Learning rate | Comparison | Metric | Seeds | Difference | 95% interval | Classification |
|---|---|---|---|---:|---:|---|
| 4.725e-4 | P − R | Full response | 17, 29 | +4.20 | [+2.00, +6.35] | clear |
| 4.725e-4 | P − R | Body only | 17, 29 | +4.20 | [+2.00, +6.35] | clear |
| 4.725e-4 | P − R | Registered stop | 17, 29 | +1.85 | [+0.90, +2.80] | equivalent |
| 4.725e-4 | P − R | Natural stop | 17, 29 | +1.85 | [+0.90, +2.80] | equivalent |
| 4.725e-4 | P − L | Full response | 17, 29 | +0.50 | [-1.70, +2.65] | equivalent |
| 4.725e-4 | P − L | Body only | 17, 29 | +0.50 | [-1.70, +2.65] | equivalent |
| 4.725e-4 | P − L | Registered stop | 17, 29 | +1.35 | [+0.45, +2.25] | equivalent |
| 4.725e-4 | P − L | Natural stop | 17, 29 | +1.35 | [+0.45, +2.25] | equivalent |
| 4.725e-4 | R − L | Full response | 17, 29 | -3.70 | [-5.85, -1.55] | clear |
| 4.725e-4 | R − L | Body only | 17, 29 | -3.70 | [-5.85, -1.55] | clear |
| 4.725e-4 | R − L | Registered stop | 17, 29 | -0.50 | [-1.50, +0.45] | equivalent |
| 4.725e-4 | R − L | Natural stop | 17, 29 | -0.50 | [-1.50, +0.45] | equivalent |
| 1.575e-4 | P − R | Full response | 17, 29 | +0.95 | [-1.20, +3.10] | indeterminate |
| 1.575e-4 | P − R | Body only | 17, 29 | +1.00 | [-1.15, +3.15] | indeterminate |
| 1.575e-4 | P − R | Registered stop | 17, 29 | +2.60 | [+1.70, +3.55] | indeterminate |
| 1.575e-4 | P − R | Natural stop | 17, 29 | +2.65 | [+1.75, +3.60] | indeterminate |
| 1.575e-4 | P − L | Full response | 17, 29 | +0.65 | [-1.35, +2.70] | equivalent |
| 1.575e-4 | P − L | Body only | 17, 29 | +0.65 | [-1.35, +2.70] | equivalent |
| 1.575e-4 | P − L | Registered stop | 17, 29 | +0.55 | [-0.15, +1.30] | equivalent |
| 1.575e-4 | P − L | Natural stop | 17, 29 | +0.55 | [-0.15, +1.25] | equivalent |
| 1.575e-4 | R − L | Full response | 17, 29 | -0.30 | [-2.30, +1.70] | equivalent |
| 1.575e-4 | R − L | Body only | 17, 29 | -0.35 | [-2.35, +1.65] | equivalent |
| 1.575e-4 | R − L | Registered stop | 17, 29 | -2.05 | [-3.05, -1.05] | indeterminate |
| 1.575e-4 | R − L | Natural stop | 17, 29 | -2.10 | [-3.10, -1.10] | indeterminate |

T6-f uses full responses at 1.575e-4. The Inkling gap depends on the learning rate.

The [analysis](ANALYSIS.json) includes per-seed counts and the original evidence revisions.
