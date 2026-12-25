# Addendum 11 T3 pilot for independent review

The pilot evaluated response format and termination only. It did not estimate accuracy or launch a full training run.

Of 64 frozen T0 pairs, **53** passed the generation criteria. Their mean length was **4198.81 teacher tokens**. The uncached pilot cost upper bound was $1.305583237 against the $5 cap.

The pilot used the first 64 paired T0 rows, with one-based source indices for the four possible seeds. Every eligibility check used the first successful answer, including both the teacher thinking prefix and returned tokens. The 8,192-token length limit covers the entire student sequence. Mean length uses the selected teacher completions without the prompt or terminal token.

The student uses the [cookbook training recipe](https://github.com/thinking-machines-lab/tinker-cookbook/blob/v0.9.0/tinker_cookbook/recipes/sl_basic.py) and its Inkling2 renderer. Each paired training prefix matches the sampling prompt token for token. All assistant tokens carry loss through token 200006. The same shuffled parent order is used for both pilot fits. When fewer than 64 qualify, the next seeded permutation fills the last batch.

| Pilot adapter | Normal stop with terminal | Parsed text and end | Began with assistant |
|---|---:|---:|---:|
| concise | 20/20 | 18/20 | 19/20 |
| thinking | 14/20 | 13/20 | 20/20 |

Gate (c) requires token-matched training prompts and an observed terminal stop on each adapter. The table also reports parsing failures. No accuracy filter was used for these sampled checks.

## Costs and review

Other work spent and remaining is projected at $101.38. The budget table uses the latest non-overlapping work estimates. The live ledger still checks actual charges, outstanding reservations and 1.5 times the next job at admission.

Projected total with all stages is $355.22. The forecast retains phases [1, 2].

Before generating teacher data for phase 3, replace phase 1 and 2 estimates with actual charges. Full data hashes are pending generation. The pilot hashes identify the reviewed prefix only.

The projected aggregate for the retained phases is USD 226.34 including the pilot and other registered work. The T1 forecast includes USD 22 for the four P jobs conditional on acceptance of the T0 data. T4 includes validation of all six prior samplers.

The schedule retains only rows marked `retained_for_review`. All rows are inactive pending review. The budget test removes phase 4 first, followed by phase 3 if needed. Predictions for an unrun comparison remain untested.

Please record the decision against the packet commit in `VERDICT_ADDENDUM11.json`.

[Official pricing](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) · [Pilot evidence](PILOT.json) · [Rendering checks](RENDERING.json) · [Evaluation IDs](EVALUATION.json) · [Requests](REQUESTS.json) · [Budget](BUDGET.json) · [Predictions](PREDICTIONS.json)
