# Addendum 14 · Two more GSM8K rates and the remaining MATH predictions

**The owner approved a 12-fit replacement for S2.** The existing GSM8K results and the first Llama MATH draw motivated the change. The [N and B predictions](PREDICTIONS.json) retain the dates and scope of the two protocol revisions in [BINDINGS.json](BINDINGS.json). Subsequent Llama rows were already available when this implementation was tested. This submission leaves the original C1 results, decisions and forecasts unchanged.

## Additional training

| Arm | Students | Draws per student | Rate | Updates | Evaluated epochs | Fits |
|---|---|---:|---:|---:|---|---:|
| R | Qwen and Llama Instruct | 3 | 3e-7 | 1,024 | 2, 4, 8, 16 | 6 |
| L | Qwen and Llama Instruct | 3 | 5e-6 | 128 | 2 | 6 |

Both arms use 512 GSM8K questions, seed 17, batch eight and the same deterministic full fine-tuning recipe as C1. [REQUESTS.json](REQUESTS.json) contains all twelve configurations. [ADMISSIONS.json](ADMISSIONS.json) includes the input hashes, M1 masks and the 30 checkpoint names. R uses explicit Addendum 14 authority. The original first-draw rule did not trigger that extension. L receives one new rate under the separate [registration](../../../operations/p012/a11_addendum14.py).

The [worker](../../../operations/p012/a11_addendum14_runtime.py) uses the reviewed C1 training callback and generation routines. Its temporary run-name binding accepts only the twelve registered coordinates. The original control file is read at its published digest and remains bound to `045c27ce9`. Each new manifest carries the separate release, protocol, control and admission digests. Intermediate R snapshots contain model weights only. A failed scientific check preserves the evidence. A recognized infrastructure failure allows one retry per training cell across training and generation.

All 30 checkpoints receive greedy validation on 500 questions, greedy evaluation on the 1,319 test questions and the original M1 teacher-forced pass over both splits. Each final R checkpoint also receives the eight V1 draws. L is scored on validation first. Only a winning L receives eight draws. The program records the complete validation decision before the first L test request. A failed M1 measurement is logged and its weights are kept while other eligible fits proceed. The [evidence verifier](../../../operations/p012/a11_addendum14_evidence.py) reconstructs scores, training traces, sampled seeds and M1 labels. The collector checks the remote Git blobs before authorizing retirement. Checkpoints stay isolated from the original C1 directory.

## Selection

The [original 135 checkpoints](C1_GSM.json) supply the frozen validation counts. Each student and draw selects an arm's rate by its final validation count, with a tie going to the lower rate.

| Arm | Llama Instruct | Qwen Instruct |
|---|---|---|
| L | 1e-6, 3e-6, 5e-6, 1e-5 | 1e-6, 3e-6, 5e-6, 1e-5, 3e-5 |
| R | 3e-7, 1e-6, 3e-6, 1e-5 | 3e-7, 1e-6, 3e-6, 1e-5 |
| P | 1e-6, 3e-6, 1e-5 | 1e-6, 3e-6, 1e-5 |
| K8 | 3e-7, 1e-6, 3e-6, 1e-5 | 3e-7, 1e-6, 3e-6, 1e-5 |

R* follows the original checkpoint rule. It maximizes validation correct, breaking ties by earlier epoch and then lower rate. R@2 uses epoch two of the chosen final R rate. Unavailable sampled intermediate endpoints remain missing. The expanded grid goes in the main GSM8K comparison. The original grid goes in the appendix. Both fixed-rate and individually selected comparisons are identified.

## Analysis and interpretation

The [analysis](../../../operations/p012/a11_addendum14_analysis.py) uses the original paired question bootstrap with 10,000 draws and PCG64 seed 20261217. Three training draws are averaged within each question. A clear effect requires all three signs to agree, a pooled absolute difference of at least 3 pp and an interval excluding zero. Equivalence requires a 95% interval strictly inside ±3 pp. B-c requires a positive clear effect. B-d tests absence of a clear effect. N-e and B-f test equivalence.

N-a, b, c and g cover the last two Llama MATH draws and all three Qwen MATH draws. N-f covers the last two Llama draws. N-d, e and h pool all three draws per student. G sums the logged learning rates up to the checkpoint. Equal G values are averaged before interpolation in log G. The twelve R knots use the three original rates and four epochs. The ten targets use L at 1e-6 and 3e-6. The baseline averages R at update 128 over those three rates. No extrapolation is allowed. N-g uses the unrounded, token-weighted M1 training loss. In a tie for the highest test count, all tied losses are shown and a mixed threshold result remains unresolved.

Note 1 restricts the interpretation to short solutions. The summed-rate measure and the early similarity between new and repeated data are replications of prior ideas. The 0.1 loss pattern concerns C1 full fine-tuning only. The main question is whether independently selecting rates closes the gap between repetition and short training. Report long reasoning separately. The results do not explain differences across published long-reasoning settings.

## Admission, time and review

The [order](ORDER.json) is C1 with Note 1, then B, then the twelve previously reviewed S1 fits. S2 and both D blocks are cancelled. The [budget code](../../../operations/p012/a11_addendum14_budget.py) counts failed attempts and applies the 62 GPU-hour limit at block boundaries only.

| Accelerator hours after C1 and Note 1 | Decision at that boundary |
|---|---|
| At most 58.2 | Admit B and retain S1 for a fresh check |
| Over 58.2 through 59.7 | Admit B and cancel S1 |
| Over 59.7 | Cancel S1 and B |

S1 requires at most 60.5 cumulative GPU hours after B and a surviving prior reservation in the plan. Running blocks are never stopped for this forecast. The [dispatcher](../../../operations/p012/a11_addendum14_dispatch.py) checks the shared GPU lock and the original control, adopts an active worker after a lost launch reply, preserves unpublished weights on conflicts and reports accelerator hours and instance uptime separately. It has no S2 launch path. An empty queue triggers an immediate shutdown notice to the owner.

Please record the decision in `VERDICT_ADDENDUM14.json` with the full submission commit in `target_commit`. The [CPU checks](CPU_TESTS.json) include original C1 inputs and disposable synthetic outcomes. The first two commands below use published evidence and the audit branch. The third is available once both original MATH analyses have been published.

```sh
PYTHONPATH=.:tests python -m unittest test_p012_a11_addendum14
python -m operations.p012.a11_addendum14_dispatch verify "$RELEASE"
python -m operations.p012.a11_addendum14_dispatch math "$RELEASE"
```

Only the reviewed deployment may start the finite queue. All new analyses remain pending independent review. The S1 report identifies the two-epoch controls that predate deterministic training and leaves individual differences below 3 pp uninterpreted.
