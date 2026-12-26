# Addendum 12, Note 2 · revision 3 for independent review

The owner approved all clauses of Note 2 at 20:16 Pacific on December 25. This packet implements the budget change at audit revision 0f7dac4fb. The [accepted revision 2](../amendment11_addendum12_review_v2/README.md) stays in effect until review and reconciliation are complete. No fit or sampling request was made to prepare this revision.

Please record the verdict in **VERDICT_ADDENDUM12_NOTE2.json** with a verdict of **accepted** and this packet's full revision in **target_commit** if the review passes. An earlier approval or an elapsed waiting period cannot enable this release. The earlier continuation review, thinking L review and optimizer restoration criterion remain mandatory.

## Scope

[Requests](REQUESTS.json) · [Order](ORDER.json) · [Predictions](PREDICTIONS.json) · [Source bindings](BINDINGS.json) · [CPU results](CPU_TESTS.json)

All 21 positions retain their order and sampling configuration. Only the reservation field in the last four requests changes. The full training cost plus USD 3 for evaluation replaces the earlier maximum hold at these positions. The evaluation limit remains 16,384 tokens per question. The default learning rate is 4.725e-4, and T6 uses 1.575e-4. The T6 thinking pair is conditional on an absolute seed-17 gap of at least five percentage points between the two default-rate repetition gains. R goes first. If R cannot fit, L is omitted too. P on thinking traces and T3-h remain cancelled. The [original T3 scoring](../amendment11_addendum11_t3_scoring_v1/README.md) and the [two descriptive checks](../amendment11_addendum11_t3_descriptive_v1/README.md) remain frozen.

| Position | Request | Training USD | Prior hold USD | New hold USD |
|---:|---|---:|---:|---:|
| 1 | t3_untuned | 0 | 12.31428405 | 12.31428405 |
| 2 | t3_concise_l_s17 | 0.2494275 | 12.68842530 | 12.68842530 |
| 3 | t3_long_l_s17 | 0.532971 | 13.11374055 | 13.11374055 |
| 4 | t3_thinking_l_s17 | 3.4960155 | 17.55830730 | 17.55830730 |
| 5 | t3_concise_r_s17 | 1.99542 | 15.30741405 | 15.30741405 |
| 6 | t3_long_r_s17 | 4.263768 | 18.70993605 | 18.70993605 |
| 7 | t3_thinking_r_s17 | 27.968124 | 36.1776467 | 36.1776467 |
| 8 | t3_thinking_l_s29 | 3.4960155 | 11.7055382 | 11.7055382 |
| 9 | t3_thinking_r_s29 | 27.968124 | 36.1776467 | 36.1776467 |
| 10 | t3_concise_l_s29 | 0.2494275 | 8.4589502 | 8.4589502 |
| 11 | t3_concise_r_s29 | 1.99542 | 10.2049427 | 10.2049427 |
| 12 | t6_concise_l_s17 | 0.2494275 | 8.4589502 | 8.4589502 |
| 13 | t6_concise_r_s17 | 1.99542 | 10.2049427 | 10.2049427 |
| 14 | t6_concise_l_s29 | 0.2494275 | 8.4589502 | 8.4589502 |
| 15 | t6_concise_r_s29 | 1.99542 | 10.2049427 | 10.2049427 |
| 16 | t6_thinking_r_s17 | 27.968124 | 36.1776467 | 36.1776467 |
| 17 | t6_thinking_l_s17 | 3.4960155 | 11.7055382 | 11.7055382 |
| 18 | t3_concise_p_s17 | 2.5625145 | 10.7720372 | 5.5625145 |
| 19 | t3_concise_p_s29 | 2.5625145 | 10.7720372 | 5.5625145 |
| 20 | t3_long_l_s29 | 0.532971 | 8.7424937 | 3.532971 |
| 21 | t3_long_r_s29 | 4.263768 | 12.4732907 | 7.263768 |

[Entry](../../../operations/p012/a11_addendum12_note2.py) · [Plan](../../../operations/p012/a11_addendum12_note2_plan.py) · [Ledger](../../../operations/p012/a11_addendum12_note2_ledger.py) · [Billing](../../../operations/p012/a11_addendum12_note2_bill.py)

All earlier execution files are unchanged. Revisions 2e8b8a069 and 57bdbd7c5 remain valid for the initial six. Revision d17cb6e6f is an accepted prior execution revision at all 21 positions. Its evidence is checked against its original request, emission rules and hold. The next unadmitted fit will use the new version after approval and reconciliation. Existing jobs finish under the version that admitted them. If an older process still needs to settle, new commitments stay within its lower ceiling as well. Before the switch, a shortage at USD 280 leaves the request pending. No pre-switch exclusion is published. Position 16 and later require the new version.

## One billing reconciliation

The read-only billing actions are **tinker billing usage** and **tinker billing checkpoint-storage** in the isolated Inkling environment. The window starts at 2026-12-25 13:00 UTC. The public statement contains only the adjusted bill, the settled ledger total and their difference D, in USD. No user, session, account or event information is published.

The bill includes priced usage and storage, less the charges for unsettled work. Active model charges are removed by the session identifier of a verified fit. An active run starting after all posted hours has nothing to remove. A missing or ambiguous active session, a lagging model billing window, missing paid usage prices, missing storage coverage or a change in settlements during the query postpones the switch. The service's cost_data_through field separates pricing methods. Coverage is checked from the hour boundaries. The CLI reports no monetary amount for checkpoint operation counts. Storage is a separate charge. The current monthly storage estimate, divided by 720, covers the interval between the final metered storage hour and January 4 at midnight Pacific, including any storage reporting lag. The actual cost of storage can change as models are saved or expire.

The new ceiling is USD 288 when D is at most USD 1. Otherwise the ceiling is floor(289 − D) USD. Calculations use decimal amounts. A single successful statement is frozen locally and the three totals must be published and verified before new admissions. The cap and the statement revision are bound into each new result. A failed billing check leaves all jobs and holds unchanged.

## Spending and recovery

The ledger serializes reservations, settlements and any increases in coverage inside SQLite transactions. Admission compares settled charges plus every open hold, including outstanding increases, with the active ceiling. A temporary shortage waits. A permanent budget exclusion needs the settled amount plus the requested initial hold to exceed the ceiling. The record includes the limit, settled total, open reservations and requested amount. A missing second seed leaves individual measurements visible and dependent predictions undecided.

[Journal](../../../operations/p012/a11_addendum12_note2_io.py) · [Execution and replay](../../../operations/p012/a11_addendum12_note2_runtime.py) · [Descriptive checks](../../../operations/p012/a11_addendum12_note2_descriptive.py)

For each fresh sampling wave the program checks the amount already returned plus the maximum cost of all new replies. If the total exceeds the current hold, only the difference is reserved before submission. Each increase is retained in the admission receipt. A wave without enough headroom is left unissued and previously received responses stay on disk. The charge at settlement is the returned usage, including any amount over USD 3. The original reservation remains visible. Reconnecting after an infrastructure failure still requires a successful service handshake before copying logs or billing any discarded work. There are at most three recoveries. Each loss has its own receipt and a 1.5× hold. Recovery snapshots are never evaluated.

## Verification

The [new test cases](../../../tests/test_p012_a11_addendum12_note2.py) include 300 simulated schedules, competing admissions and competing sampling waves, mixed versions, incomplete and stale bills, privacy checks, a single immutable reconciliation, both conditional branches and exact cap boundaries. The [registered-input CPU probe](../../../operations/p012/a11_addendum12_note2_probe.py) used a temporary ledger with a simulated USD 281 already settled. For long L at seed 29 the 1,000 synthetic answers cost USD 3.1695227 in evaluation, requiring three increases. The probe interrupted training once and evaluation once, preserved 511 answers, reissued one lost request and sent the 488 previously unissued requests to the simulated service. The final ledger was USD 285.12566520. Offline replay reproduced the evidence.

The eight independent process-exit cases from a5c95fdd2 were rerun with a simulated USD 279 starting balance. Each recovered all 1,024 training losses and all 1,000 responses, matched its recovery charges, closed every hold and passed offline replay. The [adapter diff](HARDKILL.diff) is against audit/claude/20261225l/probe_a12_hardkill.py at that revision. The CPU test report gives the source and adapted hashes. All amounts in the tests are synthetic.

Use the original isolated environment. RELEASE is this packet's full published revision. Verification and the CPU probes require no paid service. The registered-input probe uses the private training inputs.

~~~sh
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum11_t3*.py'
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum12*.py'
PYTHONPATH=.:tests python -B -m operations.p012.a11_addendum12_note2_probe
python -B -m operations.p012.a11_addendum12_note2 verify --release "$RELEASE"
~~~

After review, use the reconcile action once and publish its three totals before the first new admission. The run action processes a single registered request. The replay, verify and analysis actions use existing evidence. The exclude action requires a permanent shortage and issues no model request.
