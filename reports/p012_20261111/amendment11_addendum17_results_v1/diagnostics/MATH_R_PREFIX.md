# MATH R · training before the interruption

[862 redacted steps](MATH_R_862.jsonl) · [Per-pass statistics](MATH_R_PASSES.json) · [Interruption and billing evidence](README.md)

The second complete pass had a mean training loss of 0.424146 per supervised token. The last complete pass, number 13, had a mean loss of 0.355623. Their ratio was 0.838445. The first 30 updates of pass 14 are kept separate. The prefix accounts for 99.3514% of the sum of all 1,024 scheduled learning rates.

Each line gives the update number, learning rate, mean loss, shifted training input count and supervised target count. The input counts sum to 2,966,764. The per-pass means weight each step by its number of supervised targets. The original data order and batch widths were checked against the registered draw.

These numbers describe the available prefix only. Pass 16 and evaluation were never reached. The registered pass-16 rule has no MATH outcome. No score or missing loss was imputed.

## Owner decision on 29 December

For [revision 2](https://github.com/Townzc/2P1R_Reasoning_Post/blob/70e0f6104e443f249bde9d6a98ba44a3006ad4ab/audit/claude/20261229a/P012_AMENDMENT_11_ADDENDUM_17_REVISION_2.md), the owner authorized only the two Qwen3.5-4B GSM8K runs on draw 20261203, R followed by L, with the original cumulative limit of USD 288. The current balance cannot cover the proposed three-run plan. Both MATH runs and the proposed 9B run are excluded. The recovery and accounting changes require a separate reviewed submission before either GSM8K run starts. This evidence release makes no ledger change.
