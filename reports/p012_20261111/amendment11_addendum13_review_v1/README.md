# Addendum 13 · Lower-rate P on short rewrites

**This submission requests two T6 runs.** T7 is cancelled. Positions 18–21 and the four low-rate L and R runs are already complete. None of those jobs is eligible for resubmission here.

The owner retained section 4 and T6-f of Addendum 13, approved the order in Note 1 and replaced the T7 proposal with Addendum 15. The program uses the original USD 280 ledger ceiling. T8 has a separate submission.

## Design and provenance

The [two requests](REQUESTS.json) use Inkling-2-Mini-Base, LoRA rank 32, cosine decay from 1.575e-4, seeds 17 and 29, 4,096 short rewrites over two epochs and batches of eight. The [training and evaluation manifest](DATA.json) identifies each sequence, both shuffles, the 1,000 held-out MATH questions and their sampling seeds by the original IDs and hashes. It contains no solution or response text. Each run uses the same training rows, order, evaluation prefix, seed, renderer and scoring choices as the corresponding T3 short P run. The only training change is the initial rate.

The comparator R repeats 512 of the same questions over 16 epochs. Each arm presents 8,192 samples over 1,024 updates. This matches sample presentations. The sequence token counts differ. The [original analysis](../amendment11_addendum12_results_v1/analysis/README.md) stays frozen.

## Decision

[T6-f](PREDICTIONS.json) predicts a gain of at least three percentage points for P over R at the lower rate, with 45% confidence. Both seeds are required. A net 60 additional correct answers out of 2,000 meets the inclusive threshold. The [analysis](../../../operations/p012/a11_addendum13_analysis.py) uses the final box in the full response and separately reports body-only accuracy, the registered finish flag and SDK stop rate. It retains the original question order, averages the two paired differences for each question and draws 10,000 question bootstrap samples with PCG64 seed 20261217. A single seed receives no classification. The interpretation concerns short rewrites on this student.

## Execution and cost

The [entry point](../../../operations/p012/a11_addendum13.py) checks the exact reviewed release, comparator records and the latest independent verdict. Both jobs can overlap after ordered admissions. The first reservation is USD 5.5625145 per seed, comprising USD 2.5625145 for training and USD 3 for evaluation. Before each wave, the program covers returned usage plus the maximum cost of the next wave. It uses the [reviewed ledger](../../../operations/p012/a11_addendum12_note2_ledger.py) at commit `3e0408fb0` with a fixed cap of USD 280 and separate 1.5× interruption holds. No repricing or change to the original ledger is activated. Storage is reconciled separately. The two reservations together would bring the original USD 239.662012521 balance to USD 250.787041521.

Each process temporarily extends the reviewed low-rate and measured-hold registries for these two IDs. The original transaction, journal, loss checks and recovery code remain unchanged. A P fit has no intermediate optimizer states. A lost fit therefore restarts with its abandoned work charged. Recovery requires reconnection before a journal copy, allows at most three interruptions, and resends only missing samples with the original parameters. The original journal is preserved. Successful runs require an identical offline replay before publication. New admissions end at midnight Pacific time at the start of January 4, 2027.

## Review

Please record the decision in `VERDICT_ADDENDUM13.json` with the full submission commit in `target_commit`. The [bindings](BINDINGS.json), [execution order](ORDER.json) and [CPU evidence](CPU_TESTS.json) are included. Verification uses the isolated T3 environment. The stress test needs the private T3 inputs and uses a fake service. The first two commands below work with the published evidence in a checkout containing the audit branch.

```sh
PYTHONPATH=.:tests python -m unittest test_p012_a11_addendum13
python -m operations.p012.a11_addendum13 verify "$RELEASE"
PYTHONPATH=.:tests python -m operations.p012.a11_addendum13_probe
```

After acceptance, the same entry accepts `run` and `replay` followed by the release and the registered ID. Only `run` can make a paid request. The `public` action checks a published cell. The `analyze` action reads both outcomes and their prior controls.
