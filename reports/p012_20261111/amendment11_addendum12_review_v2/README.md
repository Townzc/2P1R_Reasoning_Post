# Addendum 12, revision 2 · Inkling recovery and T6 · pending independent review

This revision addresses the four items in review 924f9aec6 and implements the approved Note 1. The [request inventory](REQUESTS.json) retains all 15 original T3 experiments and adds six T6 comparators. Positions 1–6 are byte-identical to the original requests. In the other T3 requests only the reservation amount changes. Each entry links back to its original request hash in the [order file](ORDER.json). [Admission order](ORDER.json) controls the continuation. The legacy active-order fields in T3 requests describe the original six-cell release. The two thinking P fits were cancelled under addendum 12. The [predictions](PREDICTIONS.json) mark T3-h as unexecuted.

The initial six stay in their released sequence. The first new fit, thinking R with seed 17, requires independent approval of this patch, review of the seed 17 thinking L result and a passing [real-service restore check](../../../operations/p012/a11_addendum12_check.py). The [earlier accepted recovery](../amendment11_addendum11_t3_recovery_v1/README.md) stays available for the initial six. The [step-64 check](../amendment11_addendum11_t3_recovery_v1/service_check/README.md) passed the tolerance specified in 8a32ae916 and was confirmed by 924f9aec6. Two runs with identical data, training seed, order and schedule differed in loss starting at step 2. This comparison checks for a large discontinuity after recovery. It cannot establish numerical reproducibility.

Only JSON verdicts with an exact positive decision and matching full revision enable continuation. The packet review uses VERDICT_ADDENDUM12.json with target_commit. A separate positive verdict can identify the thinking L result by target_commit. A joint verdict can use thinking_l_commit alongside the packet target. A Markdown mention or an unrelated hash in comments never authorizes a fit. No later job was submitted to prepare this package.

## Order and budget

| Position | Request | Stage | Learning rate | Updates | Training USD | Reservation USD |
|---:|---|---|---:|---:|---:|---:|
| 1 | t3_untuned | Initial | — | 0 | 0.0000 | 12.3143 |
| 2 | t3_concise_l_s17 | Initial | 4.725e-4 | 128 | 0.2494 | 12.6884 |
| 3 | t3_long_l_s17 | Initial | 4.725e-4 | 128 | 0.5330 | 13.1137 |
| 4 | t3_thinking_l_s17 | Initial | 4.725e-4 | 128 | 3.4960 | 17.5583 |
| 5 | t3_concise_r_s17 | Initial | 4.725e-4 | 1,024 | 1.9954 | 15.3074 |
| 6 | t3_long_r_s17 | Initial | 4.725e-4 | 1,024 | 4.2638 | 18.7099 |
| 7 | t3_thinking_r_s17 | Continuation | 4.725e-4 | 1,024 | 27.9681 | 36.1776 |
| 8 | t3_thinking_l_s29 | Continuation | 4.725e-4 | 128 | 3.4960 | 11.7055 |
| 9 | t3_thinking_r_s29 | Continuation | 4.725e-4 | 1,024 | 27.9681 | 36.1776 |
| 10 | t3_concise_l_s29 | Continuation | 4.725e-4 | 128 | 0.2494 | 8.4590 |
| 11 | t3_concise_r_s29 | Continuation | 4.725e-4 | 1,024 | 1.9954 | 10.2049 |
| 12 | t6_concise_l_s17 | Continuation | 1.575e-4 | 128 | 0.2494 | 8.4590 |
| 13 | t6_concise_r_s17 | Continuation | 1.575e-4 | 1,024 | 1.9954 | 10.2049 |
| 14 | t6_concise_l_s29 | Continuation | 1.575e-4 | 128 | 0.2494 | 8.4590 |
| 15 | t6_concise_r_s29 | Continuation | 1.575e-4 | 1,024 | 1.9954 | 10.2049 |
| 16 | t6_thinking_r_s17 | Conditional | 1.575e-4 | 1,024 | 27.9681 | 36.1776 |
| 17 | t6_thinking_l_s17 | Conditional | 1.575e-4 | 128 | 3.4960 | 11.7055 |
| 18 | t3_concise_p_s17 | Continuation | 4.725e-4 | 1,024 | 2.5625 | 10.7720 |
| 19 | t3_concise_p_s29 | Continuation | 4.725e-4 | 1,024 | 2.5625 | 10.7720 |
| 20 | t3_long_l_s29 | Continuation | 4.725e-4 | 128 | 0.5330 | 8.7425 |
| 21 | t3_long_r_s29 | Continuation | 4.725e-4 | 1,024 | 4.2638 | 12.4733 |

The training amount uses all sequence tokens. The maximum combines training and prefill with all 1,000 answers reaching 16,384 tokens. The first six cells and all interruption debits retain the 1.5 multiplier. Positions 7–21 reserve exactly the maximum in the [shared ledger](../../../operations/p012/a11_addendum12_ledger.py). Each settlement replaces its own hold with the measured uncached charge. The shared ledger serializes admissions and checks settled charges, outstanding holds and the proposed reservation against USD 280. A temporary shortage from active holds waits for settlement. When settled charges alone leave too little to cover a cell, the exclusion records the time, settled amount, outstanding holds, required reservation and request hash. T6 thinking R precedes L. If R cannot fit, L is skipped and the next independent cell remains eligible. A missing result with no applicable exclusion fails verification. No new fit starts after January 3 Pacific time.

The [entry point](../../../operations/p012/a11_addendum12.py) checks the previous results, approval records and queue order. Distinct cells may execute concurrently after their ordered admissions. The six initial results must be published before any continuation. The [plan](../../../operations/p012/a11_addendum12_plan.py) accepts only 2e8b8a069 and 57bdbd7c5 as earlier execution releases for those initial cells. The full revisions are in the order file.

## Recovery and replay

The [journal](../../../operations/p012/a11_addendum12_io.py) uses an exclusive lock for each request and retains compatibility with the initial runner. On recovery it first connects to the service. If the connection fails, the original log, debit history and retry count remain unchanged. A successful recovery creates a separate copy from the immediately preceding journal. Up to three recoveries are allowed in a cell. Each has a public position, receipt, list of abandoned updates or lost sample IDs and separate accounting. A zero-loss event records zero. When the latest journal contains only answered requests or is an empty recovery copy, live execution continues there with no additional copy, debit or attempt. This works with or without the recovery flag. The original and all subsequent journals are required for offline replay, which infers the chain from the files. A second or third interruption never resets the count.

The [fit](../../../operations/p012/a11_addendum12_fit.py) saves model and Adam state every 256 steps on R. Recovery checkpoints expire in 14 days and never enter evaluation. A return to the last durable state discards and charges the subsequent updates, including any uncertain batch. Missing answers are reissued only with matching prompt, adapter, seed and sampling parameters. A lost attempt is charged at the full prefill and 16,384 output tokens. The [runtime](../../../operations/p012/a11_addendum12_runtime.py) checks public evidence for the complete chain and reports the combined charge. No scientific result is retried. Public verification compares recomputed cosine learning rates with relative tolerance 1e-12 and zero absolute tolerance. Trace hashes still use exact stored bytes. All files pinned at 2e8b8a069 and 57bdbd7c5 remain unchanged.

## Interpretation

T6 reuses the T3 parents, batches, optimizer settings, sampling inputs and seeds. The only experimental change is the initial learning rate. Run the two T6 thinking fits if the absolute difference between the thinking and short-rewrite R minus L gains at the default rate, seed 17, reaches 50 correct answers out of 1,000. The trigger is inclusive and uses the registered full-output labels. T6-e separately requires the low-rate thinking gain to exceed the low-rate short-rewrite gain by at least five points. The [analysis](../../../operations/p012/a11_addendum12_analysis.py) reports the two rates side by side without choosing a rate from test scores. The [selection note](../amendment11_addendum11_t3_results_v1/README.md) applies to both rates.

T3 keeps its registered primary definition. [Natural stopping and first-box accuracy](../amendment11_addendum11_t3_descriptive_v1/README.md) are computed offline. T3-b and T3-f are reported under both stop definitions. T3-a, T3-c and T3-d retain their full versus body-only checks. The [offline reader](../../../operations/p012/a11_addendum12_descriptive.py) uses the frozen definitions with the new receipts. A missing seed leaves its per-seed companion visible and any dependent two-seed decision unexecuted. Independent decisions remain available. Zero conditional denominators, untriggered pairs, budget exclusions and cancelled T3-h have separate labels.

## CPU verification

[Source and input hashes](BINDINGS.json) · [Test report](CPU_TESTS.json) · [Recovery and gate tests](../../../tests/test_p012_a11_addendum12.py) · [Integration probe](../../../operations/p012/a11_addendum12_probe.py)

The 70 CPU tests include the earlier suites. Recovery tests cover a failed reconnect, two training interruptions, an interruption in training followed by another in evaluation, repeated lost replies, a third recovery and refusal of a fourth. The registered-input integration probe uses simulated responses and a temporary SQLite ledger. It replays the full short T6 training and 1,000-question evaluation, preserves 511 answers, reissues the missing one and requests the 488 previously unissued answers. It checks each of the three simulated charges. The tests include continuation after a recovered fit cannot create a sampler, failure before reissuing a lost sample, a process exit just after copying and an exit between complete waves. They also cover JSON-only approvals, cross-platform cosine rounding, paired budget exclusions, an exact USD 280 boundary and rejection above it. No model service is used by these tests.

Replaying the independent probes from 924f9aec6 produced zero discrepancies on 20,000 decision tables. Both missing-cell examples completed. All 14 permitted scenarios using this packet's journal matched the uninterrupted losses and 1,000 answers. A fourth recovery was refused. The four additional reference scenarios with the reviewer's wrapper also matched.

Run in the isolated pilot environment. The integration probe requires private inputs. RELEASE is this packet's full revision.

~~~sh
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum11_t3*.py'
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum12*.py'
PYTHONPATH=.:tests python -B -m operations.p012.a11_addendum12_probe
python -B -m operations.p012.a11_addendum12 verify --release "$RELEASE"
~~~
