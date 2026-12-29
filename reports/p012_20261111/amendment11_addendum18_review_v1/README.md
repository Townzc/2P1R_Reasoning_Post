# Addendum 18 · Third training draw for Qwen3.5-4B on GSM8K

**Pre-execution review requested.** The owner approved the [third-draw protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/33c3a43cd639504b09eed56998895601bebee087/audit/claude/20261229g/P012_AMENDMENT_11_ADDENDUM_18.md) **after seeing the [second draw’s results](../amendment11_addendum17_results_v2/analysis/README.md)**. This pair closes the comparison regardless of outcome. We will add no further draws, seeds or learning rates for this question.

[Two requests](REQUESTS.json) · [Rules](RULES.json) · [Data](DATA.json) · [Predictions](PREDICTIONS.json) · [Opening ledger](OPENING.json) · [Bindings](BINDINGS.json) · [CPU tests](CPU_TESTS.json) · [Offline replay](REHEARSAL.json)

## Locked runs

| Order | Cell | Learning rate | Passes | Updates | Training input tokens | Forecast (USD) | Initial hold (USD) |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | R | 4.905e-6 | 16 | 1,024 | 2,048,064 | 1.642146868 | 1.658709268 |
| 2 | L | 1.635e-4 | 2 | 128 | 256,008 | 0.315751096 | 0.332313496 |

The third training set is C1 draw 20261204, file `gsm8k/20261204/p512_k1.jsonl`. It contains 512 distinct parents with one short solution each. It shares 45 parents with the first draw and 30 with the second. The [input widths](WIDTHS.json) sum to 128,004 training input tokens per pass. The largest batch has 2,653 input tokens. The [shuffle order](ORDER.json) and all 1,319 test prompts match [Addendum 17 revision 2](../amendment11_addendum17_review_v2/README.md). No private text or token sequences appear here.

The [registration](../../../operations/p012/a11_addendum18_plan.py) derives the two requests from the reviewed pair. Only identifiers, provenance, training data and token-based costs change. Seed 17, the first draw’s selected rates, rank 32, Adam parameters, cosine schedule, effective batch of eight, mask through the assistant terminator, non-thinking renderer, omi2 greedy scoring and question seeds stay fixed. There is no new selection or validation search. L requires a settled R, a full local replay and matching public files.

## Analysis fixed before execution

The [analysis](../../../operations/p012/a11_addendum18_analysis.py) reports L minus R on each draw and uses the equal-weight mean of the three draws as the primary estimate. For every question, first average seeds 17 and 29 on draw one. Give each draw one third of the total weight. In seed order 17, 29, 17, 17, the four integer weights are 1, 1, 2, 2 with denominator 6. Resample the 1,319 paired question indices 10,000 times with PCG64 seed 20261217 and use linear 2.5% and 97.5% quantiles. These intervals condition on the training draws.

The two accepted rows keep their existing labels. For the third draw and pooled estimate, equivalence requires the entire interval strictly inside ±3 percentage points. A clear difference requires an absolute gap of at least three points, an interval excluding zero and a common nonzero direction across all three draws. Other cases are indeterminate. G-a uses the supervised-token weighted loss on passes 2 and 16 of R. G-b uses the strict three-point cutoff. G-c and G-d concern equivalence. G-e requires a strictly positive lower endpoint and can hold together with G-d.

## Funds and recovery

The prior settled amount of USD 285.482324823 includes the interrupted 862-step MATH attempt and the two completed GSM8K jobs exactly once. The opening hold is zero. The pair is forecast to cost USD 1.957897964 for a cumulative USD 287.440222787. Storage is separate. Training, sampling, attempted work and outstanding reservations must fit within USD 288. R requires fresh credit exceeding USD 2.007897964 at admission. The latest R start is noon Pacific time on 3 January 2027. All paid entries must precede midnight Pacific time at the start of 4 January.

The [credit check](../../../operations/p012/a11_addendum18_ledger.py) uses the remaining exposure on recovery. Let H be the current job’s hold, C its journaled cost including unpaid maximum liabilities, and K the reserved amount for the later L job (zero when running L). A fresh reading must cover H − C + K. The original credit and the cumulative room before this job must still each cover H + K. These bounds also apply to extensions checked before dispatch. An unreturned sample counts at its prompt length plus 4,096 generated tokens. No future storage allowance is reserved.

The reviewed [execution loop](../../../operations/p012/a11_addendum17_v2_runtime.py) and [recovery state machine](../../../operations/p012/a11_addendum17_v2_state.py) are imported unchanged. The [service client](../../../operations/p012/a11_addendum18_transport.py) differs only in the plan import and data binding. Optimizer states are saved every 64 steps. Keep the newest two, allow four resumptions and stop if mean absolute loss disagreement exceeds 0.02. Only missing answers are reissued with their original seeds. Earlier draws remain sealed.

## Reproduction and approval

The [CPU tests](../../../tests/test_p012_a11_addendum18.py) cover exact reservation boundaries, falling balances, delayed charges, repeated disconnections, stale readings, previous settlement digests, the start cutoff, paired resampling and all five decision thresholds. The [offline rehearsal](../../../operations/p012/a11_addendum18_rehearsal.py) uses real private inputs, the renderer and scorer, simulated service replies and a disposable ledger. It interrupts R after 862 updates and again during evaluation, then loses L’s step-64 save receipt. Both jobs and their analysis must replay exactly. All rehearsal costs are synthetic.

```sh
python -m unittest discover -s tests -p 'test_p012_a11_addendum1[5678]*.py' -v
python -m operations.p012.a11_addendum18_rehearsal
```

The [entry point](../../../operations/p012/a11_addendum18.py) requires an unconditional `VERDICT_ADDENDUM18.json` on `claude/audit` targeting this exact release before any paid run or recovery.
