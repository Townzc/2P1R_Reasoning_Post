# Packet C follow-up · Dispatcher

The [dispatcher changes](DISPATCH.diff) address the conditions on packet C at `2f087bf44`. The [source commit](https://github.com/Townzc/2P1R_Reasoning_Post/commit/93dd17fa127bdc24b492d0a8c66113839e18ac94) is relative to dispatcher `1f8a22e0f`. The A800 training and evaluation process continued without a restart. The original C1 control remains bound to `045c27ce9`.

All three cases in the [unchanged audit probe](PROBE_DISPATCH.txt) stayed alive. The [CPU suite](TESTS.txt) passed 67 checks. The [receipt](CHECKS.json) binds the probe, tests, code and the CPU checks on the training host. All 39 inputs were rechecked. No S1 or S2 training was triggered by verification.

- A successful call clears its outage clock. Repeated failures of the same operation trigger a notification and exit only after 30 continuous minutes. A lost start response triggers a check for the original worker before any new launch attempt.
- A stopped event starts a 10-minute observation window. A later event resets it. The final event is checked again with a shared nonblocking lock. An active scheduler or a running replacement prevents the shutdown alert. Zombie processes count as exited.
- Publication conflicts are logged and retried. The collector keeps verified release receipts and checks evidence integrity before cleanup.
- Both exploratory analyses are marked pending per-run review. Every S1 two-epoch control is labeled as predating deterministic training. Differences below three percentage points in absolute value receive no interpretation.
- Each block reports accelerator time, cumulative accelerator time, elapsed wall time and instance uptime. The container init process provides the instance start estimate. Scoring and receipt waits count toward elapsed time. C1 and Note 1 share one wall interval because their work interleaves. The final handoff lists unresolved Note 1 measurements.

Reproduce with the Python 3.12 CPU environment from the repository root.

```sh
git show 1602f703a:audit/claude/20261225e/probe_a11_addendum10_dispatch.py | python -B -
python -B -m pytest -q tests/test_p012_a11_addendum10*.py
git apply --check --reverse --unidiff-zero reports/p012_20261111/amendment11_addendum10_dispatch_fix_v1/DISPATCH.diff
```
