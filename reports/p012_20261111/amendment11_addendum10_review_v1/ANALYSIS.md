# Addendum 10 exploratory analysis

Addendum 11 narrows the exploratory grid to 12 S1 fits and 27 conditional S2 fits.

[Historical checks](ANALYSIS_CHECKS.json) · [Paired labels](REFERENCES.json) · [Seven predictions](PREDICTIONS.json) · [Analysis code](../../../operations/p012/a11_addendum10_analysis.py)

## Historical controls

The checks use 21 released seed-17 archives and 79,233 greedy responses. Every archive is matched to its digest and the test, raw response and label digests in [the data checks](DATA_CHECKS.json). Within each archive, the test, response and label IDs must agree in order. For each task, the test bytes and order must also agree across all reference runs. The archived correctness labels are retained. The code reruns the OMI-2 last-box extractor on each original response and verifies its presence against the archived answer. GSM8K numerical format compliance would undercount readable boxes. For example, at N16 it gives 169 instead of 181 for Llama base.

Each digit in the paired labels corresponds to one ID in the task's ordered ID list. Zero means no answer could be extracted, one means a boxed but incorrect answer, and two means a boxed correct answer. The files contain no response text.

The following differences use the existing N512 endpoints, 16 epochs minus 2 epochs. All changes are in percentage points. These are historical checks only.

| Student and task | Accuracy change [95% interval] | Change in boxed rate | Change in accuracy among boxed responses |
|---|---:|---:|---:|
| Llama Instruct MATH | −7.36 [−8.60, −6.12] | +7.82 | −10.36 |
| Qwen Instruct MATH | −10.16 [−11.48, −8.84] | +5.82 | −13.42 |
| Llama base GSM8K | −1.59 [−3.94, +0.83] | +0.53 | −1.69 |

## Selection and interpretation

S1 compares each new N16, N32, N64 and N128 result with its two-epoch counterpart. The more-questions comparison covers N16, N32 and N64 only. No N1024 comparison is imputed. Report single-run trends and avoid interpreting any isolated difference smaller than three points.

Section 10 explicitly delegates S2 admission to section 5. Only Llama Instruct MATH N32 is used. The control has 533 correct out of 5,000. At least 683 correct after 16 epochs admits S2, including when S1-a fails on N16. In that case section 9 still eliminates the proposed explanation. For S2, choose the most correct out of 500 at 1e-6, 3e-6 and 1e-5, breaking ties in favor of the lower learning rate. The analyzer rejects test labels for any loser. S2 has nine tested winners across three draws.

The bootstrap uses 10,000 paired question samples, seed 20261217, NumPy PCG64 and linear 2.5% and 97.5% quantiles. The S1 conditional accuracy contrast uses the same resampled IDs for both runs, dividing each run's resampled correct count by its own resampled boxed count. A zero denominator is undefined. Undefined replicates are counted and omitted from the percentile calculation. If the observed denominator is zero the corresponding estimate remains unjudged. S2 averages the three correctness differences per question before resampling. A clear difference has magnitude at least three points, an interval excluding zero and the same strict sign for all three draws. Equivalence requires an interval strictly inside ±3 points. As in section 8, S2-a tests clarity. The explanation in section 9 additionally requires a positive S2 direction.

The proposed transition is eligible for cautious discussion only when S1-a, S1-b and S1-d hold and S2 confirms a clear positive gain. If S1-a holds but S1-d fails, discuss only the size pattern. If S1-a fails, drop the mechanism. If S2 runs without a clear result, limit S1 to an appendix observation. None of these comparisons changes C1 or its main figure.

## Reproduction

Run from the repository root with the review Python environment.

```sh
python -B -m operations.p012.a11_addendum10_analysis references
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum10_analysis.py'
python -B -m operations.p012.a11_addendum10_analysis analyze ROWS.json
```

For analysis, supply a JSON array of the completed block rows. Every row has the registered block, model, task, draw, n, epochs, lr, solution, seed and run_id. The val_correct field is null for S1. The greedy and boxed fields map each test ID to 0 or 1 and are null for validation losers. Complete S1 is required. If S2 is absent, its predictions remain unjudged.
