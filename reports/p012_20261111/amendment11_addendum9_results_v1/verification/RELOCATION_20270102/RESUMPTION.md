# January restart and service status

[Independent review accepted the transfer](https://github.com/Townzc/2P1R_Reasoning_Post/blob/529a9e065b5848cf96ff97f9287c17684b90e51f/audit/claude/20270102/VERDICT_A800_TRANSFER.json). The [reproduction](README.md) and the [retained inventory](RETAINED.json) cover separate checks. All 97 weight shards, 39 private streams and 358 numeric streams matched the earlier inventory.

## Queue stop on December 29

The owner requested a shutdown after Qwen Instruct R on MATH draw 20261204 at 3e-7. The host completed all four evaluations and M1 measurements before closing admission at **14:19:50 PST**. The shutdown receipt followed in the same second. The next fit started on January 1 at **23:56:32 PST**, with L at 1e-5 on the same draw. No fit was repeated to bridge the pause.

The [connection record](RESUMPTION.json) gives the first and last failed publication calls and the next confirmed main receipt in UTC. The long gap includes the intentional shutdown and a later pause in reconnection attempts. It cannot establish provider uptime. During the shorter January 2 connection gap, the host finished P and started K8. Publication caught up after reconnection.

## Addendum 18 on Tinker

As of 00:47 PST on January 2, R had completed **0/1,024** updates and L **0/128**. The account failed the [approved pair admission check](../../../amendment11_addendum18_review_v1/README.md) before either job started. The pair had zero reservations and zero expenditure. Cumulative training and sampling charges remained USD 285.482324823, including the earlier interrupted MATH run. Storage is accounted for separately.

Any local run on a different training backend requires separate identification. No Tinker result has been imputed for this draw.
