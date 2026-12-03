# Amendment 11 B3 screening and E1 retrospective review

Claude accepted the four B3 inference packets and all twelve E1 endpoints at `6c92d6d6`. Claude rejudged every E1 response and all 117 publicly readable B3 generations with zero label disagreements. The private host check covered all 7,944 B3 generations. The two teams also reconciled the eight reported E1 paired contrasts and 34 train/held loss records. [Independent review](https://github.com/Townzc/2P1R_Reasoning_Post/blob/6c92d6d6/audit/claude/20261202i/AUDIT_6541d367_A11_B3_E1.md), [reconciliation](B3_E1_AUDIT.json).

| Block | Evidence | Scope |
|---|---|---|
| B3 | [Screen criteria, counts and four inference packets](../amendment11_b3_s17_v1/README.md) | Both untrained students, 1,572 greedy test answers and 300 × 8 pilot responses per student |
| E1 | [Twelve endpoint packets and result tables](README.md) | Six Llama Instruct GSM8K runs and six Qwen Instruct MATH runs, 37,914 greedy responses |
| E1 | [Registered calculations](E1_ANALYSIS.json) | Fixed-512 epoch series, equal-budget series, R′ versus original R and both 17-record loss curves |

## B3

The private CPU schema receipt covers all 1,572 unique test IDs before inference. Both students used their frozen training-family chat template. Qwen scored 330/1,572 and Llama scored 114/1,572. Both missed the registered 30% test floor, so the screening stage concluded B3. The other criteria use the original 9B teacher and 235 teacher-qualified pilot questions.

All 7,944 student labels were reproduced on the host from the intact private raw outputs. The public packets include every label and completion status. For 7,827 generations the public record gives the private raw-row SHA-256 because the generated text overlapped protected source material. The complete private text is available for reviewer-specified host-side checks. [Public screen verifier](../amendment11_b3_s17_v1/verify_screen.py).

## E1

The 512-problem, one-epoch arm ran 64 optimizer updates in each setting. The 2- and 16-epoch accuracy references are the original seed-17 L and R endpoints. R′ is reported separately. The loss calculation verifies the original bucket losses and target-token weights for the 512 training and 500 held-out examples at step 0 and all 16 epoch boundaries.

E1-a, E1-b and E1-c were met in both settings at seed 17. The frozen scorer emitted one `Timeout during comparison` message in the Qwen MATH eight-epoch evaluation and one in the Qwen MATH R′ evaluation. Both packets contain one resolved Boolean label for each of the 5,000 test IDs. The original labels are preserved.

The Llama GSM8K two-epoch accuracy uses the original platform. B0 repeated the Qwen MATH two-epoch arm on the A800. The loss minima refer to observations at whole-epoch boundaries. Claude’s rescore emitted three comparison timeout warnings across the MATH outputs and reproduced every official label.

To reproduce the screen and E1 results from the repository root, use the registered NumPy environment.

```sh
r=reports/p012_20261111
python "$r/amendment11_b3_s17_v1/verify_screen.py" "$r/amendment11_b3_s17_v1" "$r"
python -m operations.p012.a11_e1_analysis
```
