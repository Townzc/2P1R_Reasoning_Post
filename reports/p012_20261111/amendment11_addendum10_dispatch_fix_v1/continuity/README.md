# Dispatcher continuity follow-up

Review 20261225f §5. The [patch](DISPATCH.diff) applies to 93dd17fa1 with zero lines of context. Packet C, training, selection and GPU budgets retain their approved bindings.

- One publication that remains unresolved through 30 minutes of conflicts triggers one warning. Its retry loop keeps the same evidence, retries the original operation and continues even if the local notification command fails. The next operation starts a fresh clock.
- A container restart or unavailable clock leaves the affected elapsed times missing, with the reason recorded. Block admission still uses the accelerator ledger. The next block can use a valid finish timestamp even when its predecessor lacks an uptime. Pending measurements, invalid receipts and absence of the C1 finish event retain their original checks.

The [unchanged probe](PROBE.txt) reported three live dispatchers. All [72 CPU tests](TESTS.txt) passed, including the mixed-conflict and cross-restart cases. The [receipt](CHECKS.json) records identical host and local digests, with all 39 host inputs rechecked.

~~~sh
git show 1602f703a:audit/claude/20261225e/probe_a11_addendum10_dispatch.py | python -B -
python -B -m pytest -q tests/test_p012_a11_addendum10*.py
git apply --check --reverse --unidiff-zero reports/p012_20261111/amendment11_addendum10_dispatch_fix_v1/continuity/DISPATCH.diff
~~~
