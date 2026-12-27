# T8 recovery and the loss-based R grid

[Original registration](../amendment11_addendum15_review_v1/README.md) · [First recovery](../amendment11_addendum15_recovery_v1/README.md) · [Requests](REQUESTS.json) · [Policy](RULES.json) · [CPU checks](CPU_TESTS.json)

The adaptive comparison was designed **after** the seed 17 GSM8K measurements at 1.635e-5. At that rate R answered 1,099 of 1,319 test questions correctly, compared with 1,193 for P. Its last-pass training loss was 0.00519. T8-a, T8-c and T8-d therefore failed. The [eight original predictions](ORIGINAL_PREDICTIONS.json) and the [seven follow-up predictions](PREDICTIONS.json) retain separate identities. The revised loss criterion and X-a were recorded at `75ae319d4` after inspecting C1 training and test outcomes. The proposal at `88cfd5fd6` incorporates the first Qwen MATH draw without changing the rule. The ratio is a follow-up criterion derived from those data. It is not an independent test of the relationship on C1. The original four observations and their recovery records keep their own registrations, fees and verdicts.

## What can run

| Order | Jobs | Required evidence |
|---|---|---|
| Original stage 1 | Four cells at 1.635e-5 | Preserve all original attempts. Only eligible interrupted work can resume. |
| R extensions | One to four short fits, seed 17 | Published training trace from the preceding rate on the same task. |
| Original stage 3 | MATH, then GSM8K. Within each task use R, P, L in order, seed 29 | All four original cells and every triggered R extension must be published, validated and settled. Prior seed 29 jobs may still be running with their own holds. |
| Original stage 2 | Long MATH R | Deferred until a separate owner decision after the other work and an account balance check. This entry point rejects that job. |

The [registry](../../../operations/p012/a11_addendum16_registry.py) derives every recipe from an existing T8 recipe. Internal stage number 4 labels the adaptive fits. They run before stage 3. The request file lists all potential jobs. It includes dormant rates to make the space of permitted requests explicit. The actual R choices depend on the completed training traces. T7 remains cancelled.

1. For GSM8K, add R at 4.905e-6. For MATH, add that rate only when the loss on pass 16 at 1.635e-5 is strictly below half the loss on pass 2.
2. For either task, add 1.635e-6 only if the loss on pass 16 at 4.905e-6 is strictly below half the loss on pass 2. Stop at 1.635e-6. For each pass separately, sum per-step losses times their target-token counts and divide by the total number of target tokens. Pass 2 uses steps 65 through 128. Pass 16 uses steps 961 through 1,024. The decision compares the exact fractions from the recorded decimal step losses. Equality stops expansion.
3. Select on the complete eligible holdout panel at seed 17. Maximize the number correct among 500 questions and use the lowest rate in a tie. Keep the three original L rates and four P rates. Selection reads training and validation evidence, with no dependency on test predictions or counts. Train one seed 29 run per allocation and task. Evaluate it on test questions only.

## Analysis

The [analysis](../../../operations/p012/a11_addendum16_analysis.py) retains the original four-rate R winner for the seed 17 comparison. If an added R rate wins on either task, the affected original comparison has no matched seed 29, so T8-e and T8-f have no two-task decision. The extended two-seed estimates then belong to X-f and X-g. T8-g and T8-h remain unavailable while long R is deferred.

X-a uses the first added rate on each task, even if a second rate is triggered. X-b through X-d use the lowest rate reached on the corresponding task. If MATH stops at 1.635e-5, X-a, X-d and the new-rate check in X-e use that rate for MATH. X-c is unavailable in that case because the protocol specifies no fallback for it. X-f is a signed P minus R comparison. X-d and X-g use absolute values. All point thresholds are evaluated on integer counts. For 95% intervals, bootstrap test questions 10,000 times using PCG64 seed 20261217 after averaging the paired differences within each question over seeds. A single seed supports only a numerical comparison.

## Execution and accounting

The [runner](../../../operations/p012/a11_addendum16.py) binds the registered code, data, prior T6 receipts, initial T8 review and approved first recovery. It includes the early-interruption handling from [the preceding draft](../amendment11_addendum15_recovery_v2/README.md). The only verdict that can open new cells is an unconditional `VERDICT_ADDENDUM15.json` targeting the new submission. An earlier approval cannot open any new job. Only the run and recover actions may submit model requests.

The [ledger](../../../operations/p012/a11_addendum16_limits.py) serializes admission and settlement across all versions. The project token ceiling in this proposal is USD 288. The original stage 1 admissions still show USD 280. Each new run reserves 1.5 times its uncached forecast, including training. Concurrent jobs cannot consume each other's holds. A pending hold causes a wait. A confirmation can be excluded for budget only when settled usage and its own reservation already exceed the ceiling. A separate real-credit check must also cover storage before launch. Account credit and payment settings are private.

Each job keeps its lock across execution and local replay. The two-recovery limit includes attempts from the first approved patch. An interruption requires a 20-minute quiet period, a stable local snapshot and service evidence. The review covers interruptions before the first training update, while loading or saving a final sampler and before the first evaluation response. Charge discarded work including each unanswered sampling call at its prompt length and 4,096 output tokens. A verified final state receives no further optimizer updates. Completed evaluation panels are retained. The public release omits service identifiers, private paths, prompts, answers and credentials.
