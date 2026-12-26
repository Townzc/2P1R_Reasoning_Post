# S2 validation record checks

All 27 registered S2 fits use the same 500 MATH validation questions as C1. The [S2 adapter](../../../../operations/p012/a11_addendum10_heading_policy.py) applies the [reviewed C1 check](../../amendment11_addendum9_results_v1/verification/MATH_HEADING_POLICY.md) to those files. S1 has no validation stream. Its original worker and all test answers retain the full scanner.

The host and client rerun the original packet verifier with a decision scoped to one exact byte stream. Host packaging records the three hashes and short contexts. The client compares its independent record to the host copy and adds it to the evidence commit before acknowledgement. Host retirement compares the record again and still requires the original native evidence, decision, score and weight checks. The source for training, evaluation, selection, budget admission and the previously reviewed dispatch loop remains unchanged.

The client enters `client()` before calling the original dispatcher's `watch()`. Only S2 start and S2 retirement requests use the new module. It delegates launch and retirement to the registered worker. The S1 condition and the budget test still decide whether S2 is run. The one-card dispatcher waits for the completed C1 queue before launching S1.

All 223 CPU checks passed, including [10 S2 adapter tests](../../../../tests/test_p012_a11_addendum10_heading_policy.py). The 39 registered requests retained their expected scope. With the adapter installed, the three original dispatcher probes from `1602f703a` again reported `alive` after separate connection failures, a measurement worker failure with standby takeover, and a publication conflict.
