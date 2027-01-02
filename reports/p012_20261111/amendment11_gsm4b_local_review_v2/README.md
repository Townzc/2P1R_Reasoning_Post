# Independent A800 comparison of two GSM8K training schedules · Revision 2

**Review requested for the revision of [e5b6a8e02](https://github.com/Townzc/2P1R_Reasoning_Post/tree/e5b6a8e02e30978ab56310d67acb1873a2612eb4/reports/p012_20261111/amendment11_gsm4b_local_review_v1).** In response to [64189e1cf](https://github.com/Townzc/2P1R_Reasoning_Post/blob/64189e1cfe367b94d28c682f44c750280ae88810/audit/claude/20270102c/REVIEW_GSM4B_LOCAL.md), we changed the BF16 export and added pre-generation checks. The owner confirmed that S1 stays in the queue and approved a 3,600-second planning allowance for this pair within the 62-hour cap. Neither local arm has started.

The owner authorized local GPU work if service credit fell short. The [status review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/05ae602cfaad2e21a6182ae2e04347e1f9568028/audit/claude/20270102b/REVIEW_SECOND_DRAW_AND_STATUS.md) rules out substituting a different backend for Addendum 18. This packet registers a separate, descriptive comparison within one A800. Addendum 18 remains unexecuted, with zero steps, charges and holds. None of the earlier Tinker labels enter this analysis.

[Plan](PLAN.json) · [Data fingerprints](INPUTS.json) · [Model files](BASE.json) · [Code and evidence bindings](BINDINGS.json) · [CPU checks](CPU_TESTS.json) · [Rounding simulation](MERGE_PROBE.json) · [Offline rehearsal](REHEARSAL.json)

## Question and fixed contrast

How far apart are the test accuracies of the two schedules on training draw 20261204, using the same local implementation? The owner had already seen earlier draws. We will report both arms regardless of sign or magnitude. The contrast changes both the learning rate and the number of passes. This design cannot isolate a backend effect or a draw effect by comparing with earlier runs. It has no selection step, equivalence decision or pooled inference. None of the Addendum 18 predictions are scored here.

| Order | Arm | Peak learning rate | Passes | Updates | Supervised tokens | Seed |
|---|---|---:|---:|---:|---:|---:|
| 1 | R | 4.905e-6 | 16 | 1,024 | 1,286,416 | 17 |
| 2 | L | 1.635e-4 | 2 | 128 | 160,802 | 17 |

**Both rates carry over from the first Tinker draw. There was no local learning-rate selection.** Each arm starts from the same [Qwen3.5-4B revision](https://huggingface.co/Qwen/Qwen3.5-4B/tree/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a) with a freshly initialized adapter. The exact same 512 questions and short solutions, chat formatting, loss positions, 1,319 test prompts, shuffle order and cosine rates come from the [earlier input specification](../amendment11_addendum18_review_v1/README.md). The [offline renderer](../../../operations/p012/a11_gsm4b_local/inputs.py) checks the shifted targets, weights and assistant terminator directly against the original datums. Each pass has 128,004 model inputs and 80,401 supervised targets. L uses R's first two permutations. A single digest covers all IDs, masks, batches and rates. Only digests and lengths leave private storage.

## Local implementation

- [Training](../../../operations/p012/a11_gsm4b_local/phase.py) uses the 426 language tensors. The base remains frozen. Rank 32, alpha 32 and zero dropout apply to every chosen projection. The independent input-side matrices start uniform on ±1/√fan-in and the output-side matrices start at zero. The [adapter code](../../../operations/p012/a11_gsm4b_local/adapter.py) separates Q, K and V even when fused in the base, includes Z and the output of linear attention, and adapts the full attention projections, MLP projections and language output. It freezes the input embedding and uses a separate delta for the output. There are 72,908,800 trainable scalars. These local choices draw on the [LoRA study](https://thinkingmachines.ai/blog/lora/). Proprietary service internals and numerical parity are unknown.
- The base keeps its checkpoint dtypes, including the 48 FP32 tensors. Adapter parameters, optimizer state and cross-entropy reduction use FP32. Projection arithmetic uses BF16. Each update sums the losses for two contiguous groups of four rows and normalizes by all eight rows' supervised tokens. Right padding and prompt tokens have zero weight. AdamW uses β₁ = 0.9, β₂ = 0.999, ε = 1e-8, weight decay 0 and gradient norm clipping at 1. Each pass ends with a local optimizer and adapter checkpoint. The most recent two are retained for each arm.
- Each final adapter is exported with seeded stochastic rounding after adding its update in FP64. The untied output projection is included in the temporary evaluation model. Greedy vLLM evaluation consumes the registered prompt IDs, one completion per question, temperature 0, top-p 1, top-k disabled, at most 4,096 new tokens and an explicit stop on token 248046. Question seeds are 17 plus the zero-based question index. R completes training and evaluation before L starts. A score cannot affect L.
- [Analysis](../../../operations/p012/a11_gsm4b_local/analysis.py) runs offline with the original omi2 last-box scorer. Publish per-question indicators, counts, token lengths, response and label digests, step losses, supervised-token weighted pass losses and timing. Compute 100 times the mean paired L minus R correctness difference. Resample the 1,319 paired questions 10,000 times using PCG64 seed 20261217 and linear 2.5% and 97.5% quantiles. This descriptive interval conditions on the two fitted models. Report discordant counts in both directions.

## Pre-generation checks

Ordinary nearest rounding of a BF16 base plus a small update can erase the update. This risk is larger at R's lower rate. For each element, the export chooses one of the two neighboring BF16 values. It selects the upper neighbor with probability equal to the fractional distance from the lower one. Exactly representable values remain fixed. A separate PyTorch generator starts at seed 20261204 for each arm. The traversal is sorted by shard, then tensor name, then Q/K/V slice and row, followed by the output layer. Stochastic rounding preserves the expectation of the update and adds noise to an individual realization.

After saving each final model, [preflight](../../../operations/p012/a11_gsm4b_local/adapter.py) reloads the exported tensors from disk. The [acceptance checks](../../../operations/p012/a11_gsm4b_local/quality.py) run before generating any test answer for that arm.

1. For each updated projection, form the FP64 target update Δ = BA and actual change D = reloaded weight minus frozen weight. Report the ratio Σ⟨D, Δ⟩ / Σ⟨Δ, Δ⟩ separately for attention (104 projections including fused QKV), the MLP (96), the output head (1) and the whole model (201). Each of the four values must lie in **[0.98, 1.02]**. A zero denominator fails.
2. With the same HF forward routine, score all 512 training answers once with separate adapters and once with the reloaded, untied BF16 export. Each mean uses the same 80,401 supervised tokens including the terminators. Require an **absolute mean loss difference ≤ 0.01**. This checks the weights before the separate vLLM generation step.
3. Save both checks in `MERGE.json` and verify their digest and bounds again before starting the inference engine. A failure stops the pair before generation for that arm. Retain the measurements and do not inspect test accuracy. Both arms' checks must pass again before offline scoring.

The [reviewer's CPU simulation](https://github.com/Townzc/2P1R_Reasoning_Post/blob/64189e1cfe367b94d28c682f44c750280ae88810/audit/claude/20270102c/probe_merge.py) gave retention from 0.998 to 1.004 across its 24 conditions using the revised merge. Two runs reproduced every printed value. This is a simulation. The actual retention and loss checks are still required for both trained models.

## Four predictions from the review

These predictions are frozen before any local training. Evaluate them only if both local results are available. They have no role in launch, selection or analysis of Addendum 18.

| ID | Criterion | Confidence |
|---|---|---:|
| LP-a | R's pass-16 supervised training loss reaches at least half its pass-2 loss | 92% |
| LP-b | Absolute L minus R difference below three percentage points | 85% |
| LP-c | L at 87–94% and R at 86–93% accuracy | 85% |
| LP-d | L answers more questions correctly than R | 65% |

## Admission and failure handling

The two arms form one block after C1, Note 1, B and S1. They have no priority over the existing work. Both [the host guard](../../../operations/p012/a11_gsm4b_local/gate.py) and [the launcher](../../../operations/p012/a11_gsm4b_local/dispatch.py) require a separate unconditional acceptance for the exact release. The host obtains the existing GPU lock, checks the same A800 and recomputes the strict ledger against the S1 closeout. At admission the prior total plus **3,600 planned seconds** must fit within 62 GPU hours. In other words, S1 must finish at or below 61 GPU hours. Actual process durations determine the charge at closeout. For context, the two earlier GSM8K arms generated 465,793 tokens in total. Application of the cap follows the owner's block-boundary rule. A block already admitted runs to completion. The exclusive latest start is 2027-01-04 00:00 Pacific time. New Tinker cost is USD 0.

The [worker](../../../operations/p012/a11_gsm4b_local/worker.py) times all four subprocesses, including initialization, export and failed processes. Instance uptime includes waiting. The host can finish the pair during an SSH outage. A failed child stops the pair and retains its logs and checkpoints. No automatic retry or second launch is allowed. Interrupted work requires a new accounting and review before recovery. GPU outputs are private until collected and verified. The publication program compares two offline replays and then replays the public panel. Results remain pending independent review.

## Reproduction and requested verdict

The [64 public tests](../../../tests/test_p012_a11_gsm4b_local.py) require no GPU or private problem text. The [CPU model checks](../../../operations/p012/a11_gsm4b_local/checks.py) exercise actual layer implementations with synthetic inputs. The [full-pair rehearsal](../../../operations/p012/a11_gsm4b_local/rehearsal.py) uses the real renderer and scorer with synthetic optimizer and sampling replies. It tests an interruption at each phase and refusal of duplicate starts. CPU checks provide no evidence of CUDA throughput or exact service parity.

```sh
python -m unittest discover -s tests -p test_p012_a11_gsm4b_local.py -v
python -m operations.p012.a11_gsm4b_local.dispatch check "$PACKET_COMMIT"
# Private offline environment, with service credentials unset
python -m operations.p012.a11_gsm4b_local.rehearsal
```

The host uses Python 3.11.14. [Training overrides](train.txt) sit on the existing PyTorch 2.8.0 CUDA 12.8 environment. [Evaluation packages](eval.txt) are isolated. The required training and evaluation versions are checked by each child. The original control, C1, Note 1, B, S1 and Tinker programs are unchanged.

Please record the decision under `audit/claude/<review>/VERDICT_GSM4B_LOCAL.json` on `claude/audit`. Admission requires `verdict` equal to `accepted`, the full `target_commit` of this packet, and no unresolved conditions. If provided, `packet` must equal `amendment11_gsm4b_local_review_v2`.
