# Packet C · Addendum 10 as revised by Addendum 11

The review covers rule E and the exploratory full fine-tuning blocks S1 and S2. Protocol `2148643bb` and revision `27effac9a` govern the packet. D1′ and D2 are cancelled. The [39 requests](REQUESTS.json) comprise 12 S1 fits and 27 conditional S2 fits. No new exploratory training has started. The review file is `VERDICT_ADDENDUM10.json` on the audit branch.

## E and prior work

[Rule E diff](E.diff) · [CPU edge cases](E_CHECKS.json) · [Host activation](E_ACTIVE.json)

E took effect on GSM8K with zero MATH results. Before the first MATH decision for each student, the untuned model uses the original prompt and 500 validation questions. A tie with or a higher score than all twelve first-draw finals suppresses lower extensions to 1e-7 for that student. The 1e-5 upper extension remains eligible. R intermediate checkpoints, alternate prompts, later draws and test scores do not enter the decision. The offline replay, endpoint inventory and Note 1 comparison all account for E. Boundary selections remain flagged. GSM8K follows the original rule.

## Inputs, flow and reporting

[Data hashes](DATA_CHECKS.json) · [Selection and release](FLOW.md) · [Synthetic trace](FLOW_CHECKS.json) · [Analysis](ANALYSIS.md) · [Predictions](PREDICTIONS.json)

The 14 distinct input files bind the original main-grid prefixes and three C1 redraws. Each S1 fit uses the complete greedy test once. S2 requires at least 683 of 5,000 correct on Llama Instruct MATH at N32 and 16 epochs, versus 533 at two epochs. The section 5 gate is independent of N16. S2 tests only nine validation winners, breaking ties in favor of the lower learning rate. The section 9 interpretation remains separate. C1 and Note 1 have priority and keep their own analyses.

[Budget checks](BUDGET_CHECKS.json) · [CPU checks](CPU_TESTS.json) · [Bindings](BINDINGS.json)

The revised A800 plan is 55 hours and the ceiling is 62. At each new block boundary, admission includes failed GPU attempts, controls, reconstruction and all remaining estimates. Drop S2 before S1 if needed. No running fit is preempted. C1 and Note 1 continue irrespective of this test. When no block can start, the owner is notified to shut down. Tinker has a separate budget.

Run `python -m pytest -q tests/test_p012_a11_addendum10*.py` from the repository root. All check data for new scores are synthetic. The paired controls and the E activation receipt use observed evidence.
