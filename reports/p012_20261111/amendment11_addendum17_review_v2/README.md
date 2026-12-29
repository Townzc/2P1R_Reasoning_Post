# Addendum 17 revision 2 · second-draw GSM8K comparison

**Review requested before any paid execution.** The [owner's decision](../amendment11_addendum17_results_v1/diagnostics/MATH_R_PREFIX.md) narrows the [29 December proposal](https://github.com/Townzc/2P1R_Reasoning_Post/blob/70e0f6104e443f249bde9d6a98ba44a3006ad4ab/audit/claude/20261229a/P012_AMENDMENT_11_ADDENDUM_17_REVISION_2.md) to two Qwen3.5-4B runs on GSM8K. The cumulative ceiling stays at USD 288. The proposed 9B run and both MATH endpoints are excluded. There will be no top-up or further rate selection. The two original GSM8K jobs have never started.

[Requests](REQUESTS.json) · [Rules and costs](RULES.json) · [Data](DATA.json) · [Predictions](PREDICTIONS.json) · [Interrupted MATH](INTERRUPTION.json) · [Bindings](BINDINGS.json) · [CPU tests](CPU_TESTS.json) · [Offline rehearsal](REHEARSAL.json)

## Scientific comparison

| Order | Allocation | Learning rate | Passes | Updates | Forecast (USD) | Initial hold (USD) |
|---|---|---:|---:|---:|---:|---:|
| 1 | R | 4.905e-6 | 16 | 1,024 | 1.665542196 | 1.682104596 |
| 2 | L | 1.635e-4 | 2 | 128 | 0.318675512 | 0.335237912 |

Both jobs retain the two GSM8K requests in [revision 1](../amendment11_addendum17_review_v1/REQUESTS.json), including the selected rates, seed 17, C1 draw 20261203, 512 short solutions, rank 32, AdamW parameters, cosine schedule, batch of eight, supervised mask through the assistant terminator, non-thinking chat template, omi2 greedy scoring and all 1,319 questions. Changes concern authorization, reservations, checkpoint recovery and concurrency. The [ordered batch layout](ORDER.json) and [token counts](WIDTHS.json) contain no reversible token streams. The live renderer verifies them against the private inputs. Each answer uses seed 17 plus the zero-based question index.

The [analysis](../../../operations/p012/a11_addendum17_v2_analysis.py) reuses the [paired inference functions](../../../operations/p012/a11_addendum17_analysis.py). It reports L minus R on each draw and the equal-weight average of the two draws. The original seed 17 and seed 29 each receive a quarter of the pooled weight. Paired intervals resample question indices 10,000 times with PCG64 seed 20261217. Equivalence requires the entire 95% interval strictly within ±3 percentage points. The clear-difference rule requires an absolute gap of at least three points, an interval excluding zero and aligned nonzero signs across draws. Other cases are indeterminate.

D-a applies only to GSM8K. It compares pass 16 to pass 2 using the supervised target count of each step as its weight. D-b and F-e use the second draw. D-c through D-e need MATH and F-a through F-d need 9B. These have no outcome. All final decisions remain pending review.

## Interruption and budget

The [interrupted fit](../amendment11_addendum17_results_v1/diagnostics/README.md) returned [862 updates](../amendment11_addendum17_results_v1/diagnostics/MATH_R_862.jsonl), without a checkpoint or evaluation. The original exports and failed attempt stay intact. The [registration](../../../operations/p012/a11_addendum17_v2_plan.py) rechecks the two provider exports, their hashes, the local rows and the T4 batch widths. It removes exactly one extra IN-FLIGHT marker from each export in memory. The name must correspond to the ordinary span and every annotation must match, including the request ID. Ordinary training duplicates fail.

The [ledger](../../../operations/p012/a11_addendum17_v2_ledger.py) will close the original open hold for 2,966,764 tokens at USD 0.737 per million, or USD 2.186505068, in the same transaction that admits R. A rejected admission rolls both operations back. Settlement would bring the opening amount to USD 283.499624115. Another USD 1.984217708 is forecast for this pair and the cumulative forecast is USD 285.483841823. All interrupted work counts. Storage is separate.

A new portal balance reading is required before each start and recovery. Before R, the balance must exceed USD 2.034217708, which includes USD 0.05 above both forecasts. R also preserves L's initial hold when checking remaining credit. The maximum wave of eight outstanding requests costs USD 0.0165624 at the largest observed prompt length of 223 and a 4,096-token response limit. This covers the largest single training batch as well. Exposure is committed before a call. Additional coverage, when needed, must fit both the available credit and cumulative ceiling. L requires a verified, published and settled R result. The deadline for new starts is 4 January 2027 at midnight Pacific time.

## Recovery and verification

The [runtime](../../../operations/p012/a11_addendum17_v2_runtime.py), [state transitions](../../../operations/p012/a11_addendum17_v2_state.py) and [SDK client](../../../operations/p012/a11_addendum17_v2_transport.py) save an optimizer checkpoint after each 64th update and retain the two newest states. Retirement is confined to obsolete intermediate states created in the same registered journal. A lost save reply is checked against the provider listing. Only the final sampler can be evaluated.

Up to four resumptions per job are allowed. Recovery verifies the closed provider trace, reloads the last state with its optimizer, then continues the original step schedule. Every repeated loss pair is retained. A mean absolute difference above 0.02 stops further work. Interrupted sampling preserves received answers and charges outstanding prompts plus 4,096 answer tokens before resubmitting only missing seeds. The diagnostic entry can publish sanitized error categories and overlap deltas even if a job stops.

The [tests](../../../tests/test_p012_a11_addendum17_v2.py) exercise interruptions at updates 1, 63, 64, 65, 862, 1,023 and 1,024, evaluation gaps, missing Adam state, duplicate trace identities, replay differences, decline and rollback, cumulative and credit limits, and analysis boundaries. The [full rehearsal](../../../operations/p012/a11_addendum17_v2_rehearsal.py) uses an in-memory ledger copy and the real rendering and scoring paths with synthetic SDK responses. It injects a failed forward after update 862, a missing answer in an otherwise successful wave and a lost save acknowledgement at L step 64. No training or sampling service is contacted. Rehearsal costs are synthetic.

```sh
python -m unittest discover -s tests -p 'test_p012_a11_addendum1[567]*.py' -v
python -m operations.p012.a11_addendum17_v2_rehearsal
```

Rehearsal and local evidence replay need the private inputs and the pinned environment. The [entry point](../../../operations/p012/a11_addendum17_v2.py) requires a fresh, unconditional `VERDICT_ADDENDUM17_V2.json` for the exact submitted commit before `run` or `recover`. The old verdict cannot admit these jobs.
