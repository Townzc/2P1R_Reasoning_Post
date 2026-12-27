# Addendum 15 · A fourth learning rate for repeated short solutions

**This review covers eleven Qwen3.5-4B LoRA fits.** The design follows inspection of T4 and early C1 results. The [eight predictions](PREDICTIONS.json) are prospective for T8. T7 was cancelled. The [two short P jobs](../amendment11_addendum13_review_v1/README.md) have priority and a separate review.

## Requests

| Stage | Data | Arms | Seed | Starting rate | Checks | Fits |
|---|---|---|---:|---|---|---:|
| 1 | GSM8K and MATH, short | R and P | 17 | 1.635e-5 | holdout500 and full test | 4 |
| 2 | MATH, long T1 prefix | R | 17 | 1.635e-5 | full test | 1 |
| 3 | MATH then GSM8K, short | R, P, L | 29 | seed 17 holdout winner | full test | 6 |

The [requests](REQUESTS.json) identify the training and evaluation files, tokenizer, model revision, seeds, row counts, schedules, optimization and costs. Each selected-rate entry has one deferred rate and an explicit candidate list. The [selector](../../../operations/p012/a11_addendum15_registry.py) takes the largest correct count on the 500 published validation observations per arm and task at seed 17. A tie goes to the lower rate. L has three candidates. P and R also have the new one. The runner binds the winner and every input count to the seed 29 request before admission. The selector reads no test labels. Seed 29 never reselects. The candidate lists describe branches of a single request for each arm and task.

The [order and frozen holdouts](ORDER.json) and [file digests](BINDINGS.json) bind 18 prior T4 holdouts and both long T1 comparators. The lower-rate test uses the 512-row T1 long prefix or the original short T4 data. L runs two epochs over 512 questions, R runs sixteen over 512 and P runs two over 4,096. The original LoRA rank 32, batch of eight, cosine decay, non-thinking template, greedy generation and final-box scoring remain fixed.

## Admission and verification

The [entry point](../../../operations/p012/a11_addendum15.py) requires the exact accepted release and both T6 receipts. It calls the original trainer, evaluator, scorer and ledger. The T4 renderer check receives the cookbook default. The optimizer receives the registered rate. The SDK guard counts the actual prompt and the full 4,096-token allowance before forwarding each unchanged request. It releases the unused portion when the answer returns.

The token ceiling is USD 280, including prior work. Each new admission uses 1.5 times the forecast and a Pacific-day price check. Stage 1 can overlap within separate reservations. Later launches run serially and check unused headroom after settlement. Temporary holds cause a wait. A permanent shortfall based on settled spending yields a budget exclusion. A failure leaves the reservation and all partial files intact for reconciliation. New jobs close at the start of January 4, 2027 Pacific time. The planning estimate of USD 32.8 for T8 gives a total near USD 278.4, with USD 278.9 peak occupancy. Storage is tracked separately.

Every completed fit requires an offline replay of the exact row order, training schedule, prompt tokens, decoded outputs, scores and token charges. Published evidence contains only hashes, numeric observations, provenance and aggregates. The original T4 and T1 code, receipts and shared ledger are unchanged.

## Analysis

The [analysis](../../../operations/p012/a11_addendum15_analysis.py) weights pre-update loss by supervised tokens over the last 64 R updates. It uses full precision for thresholds. T8-e uses signed P minus R. T8-d, f and h use absolute differences. Equalities fail strict inequalities. Bootstrap resampling uses 10,000 draws in original test order with PCG64 seed 20261217 and linear percentile limits. Each question contributes the mean of the two paired seed differences. Clear effects require consistent signs, an absolute difference of at least three percentage points and a 95% interval excluding zero. Equivalence requires the entire interval strictly inside ±3 points. A single seed receives numeric results and no classification.

The short-solution scope includes 4B LoRA if b, c and e all hold. An exception to e is reported by task and excludes 4B from the abstract claim. A failure of b or c restricts the summed-rate comparison to full fine-tuning. The single-seed long comparison is reported separately. Untuned 4B reached 81.8% on the 500-question MATH comparison. This task compares allocations and provides no evidence that fine-tuning improves the untuned model. Cancelling T7 leaves the thinking-trace P versus R comparison open.

## Review and reproduction

Please record the decision in `VERDICT_ADDENDUM15.json` with the full submission commit in `target_commit`. The [CPU checks](CPU_TESTS.json) include a disposable reconstruction of the eleven public result packets. The first two commands use published inputs and the audit branch. The third also requires the pinned T4 environment and private datasets.

```sh
PYTHONPATH=.:tests python -m unittest test_p012_a11_addendum15
python -m operations.p012.a11_addendum15 verify "$RELEASE"
python -m operations.p012.a11_addendum15 inputs "$RELEASE"
```

Only `run` can call the paid model service. The actions `run`, `replay` and `public` take the release and a registered ID. The `select` action reports the six winners after the first four releases. The `analyze` action verifies the published panel and writes the pending analysis.
