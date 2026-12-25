# Addendum 9 · B v3 measurement failures

[Implementation and test diff](ENTRY.diff) · [Test counts and source hashes](TESTS.json)

The standalone supervisor waits on the original C1 GPU lock. A normal finish, review hold or unrelated failure does not start a new run. To continue after an M1, M2 or M3 child exits unsuccessfully, the supervisor must match the latest measurement event, failing command, endpoint, original C1 release signal, B v3 child timing and log. It records their identities and hashes on the host. The original log and weights stay in place. There is no automatic retry. A failed measurement has no completion marker, release acknowledgement or permission to retire the weights.

The existing controller adopts successful work and proceeds with eligible C1 jobs. A failed measurement on an exact replay also defers the remaining replays to prevent a storage wait on the retained copy. The original space requirements still apply. An R fit needs 32 GiB free, so keeping an unverified checkpoint can delay the next R fit. A missing measurement keeps final reconciliation open. Weight mismatches, replay or control failures, validation errors in the controller and unexpected exits require inspection.

The two original M1 releases preceded this addition. The output projection stays in bfloat16, with float32 logits for comparison and cross-entropy and float64 reduction. The main training, evaluation, scoring, selection and measurement implementations are unchanged. Only the independent failure handling entry point and tests are new. Tests simulated failures in isolated temporary directories.
