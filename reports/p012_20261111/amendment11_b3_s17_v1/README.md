# Amendment 11 B3 LogiQA, seed 17

Both untrained students used their frozen training-family chat template. The CPU checked all 1,572 unique test IDs and their nonempty messages and gold letters before inference. The test used one greedy response per question. The pilot sampled eight responses per question on the registered set of 300 training questions. [CPU receipt](TEST_SCHEMA.json).

| Untrained student | Test correct | Teacher lead (pp) | Student below 4/8 on teacher-qualified questions | Passed all three |
|---|---:|---:|---:|---|
| [Qwen2.5-1.5B-Instruct](SCREEN_qwen.json) | 330/1,572 (20.99%) | 58.78 | 191/235 (81.28%) | No |
| [Llama-3.2-1B-Instruct](SCREEN_llama3.json) | 114/1,572 (7.25%) | 72.52 | 231/235 (98.30%) | No |

The registered screen requires test accuracy from 30% through 70%, a teacher lead of at least 15 percentage points and a below-majority student rate of at least 30% on the teacher-qualified pilot questions. The reference teacher scored 79.77%.

Qwen2.5-1.5B-Instruct produced a finished answer with a valid boxed letter on 802/1,572 test questions. The frozen scorer recorded 741 responses with no box, 29 with an invalid final box and 5 length-limited responses. Length and box indicators can overlap.

Llama-3.2-1B-Instruct produced a finished answer with a valid boxed letter on 335/1,572 test questions. The frozen scorer recorded 1,235 responses with no box, 2 with an invalid final box and 5 length-limited responses. Length and box indicators can overlap.

Both students fell outside the registered screen. B3-0 was unmet. The training and sample-allocation comparisons B3-1 and B3-2 were inapplicable.

### What the unboxed test responses contained

Claude accepted all four inference packets and reproduced the screen from their public labels. A follow-up CPU check on the private test generations looked for an explicit choice among responses that the frozen scorer marked as missing a box. The extraction runs before comparison with the gold letter. [Independent audit](https://github.com/Townzc/2P1R_Reasoning_Post/blob/6c92d6d6/audit/claude/20261202i/AUDIT_6541d367_A11_B3_E1.md).

| Student | Missing a box | Explicit letter | Exact option text only | Conflicting choices | Unresolved | Matching gold among identified choices |
|---|---:|---:|---:|---:|---:|---:|
| Qwen Instruct | 741 | 709 | 0 | 0 | 32 | 346/709 |
| Llama Instruct | 1,235 | 290 | 2 | 0 | 943 | 90/292 |

The rule identified a choice in 95.68% of Qwen’s unboxed responses and 23.64% of Llama’s. It accepts a standalone final letter, a letter following an answer cue near the end, or an exact full option in the final answer. An unresolved response may still express a choice in other words. These counts describe format after screening. The registered test accuracies use the original boxed-answer rule. [Aggregate counts](UNBOXED_FORMAT.json) and [host-side calculation](count_unboxed.py).

## Endpoint evidence

| Student | Arm | Evaluation | Correct / responses | Training (s) | Evaluation (s) | Train / eval peak (MiB) | Source-overlap outputs withheld |
|---|---|---|---:|---:|---:|---:|---:|
| Llama-3.2-1B-Instruct | base | [pilot](a11_b3_llama3_base_pilot_s17.zip) | 220/2,400 | — | 71.68 | — / 69,987 | 2,340 |
| Llama-3.2-1B-Instruct | base | [test](a11_b3_llama3_base_test_s17.zip) | 114/1,572 | — | 78.09 | — / 69,985 | 1,557 |
| Qwen2.5-1.5B-Instruct | base | [pilot](a11_b3_qwen_base_pilot_s17.zip) | 578/2,400 | — | 94.10 | — / 70,399 | 2,362 |
| Qwen2.5-1.5B-Instruct | base | [test](a11_b3_qwen_base_test_s17.zip) | 330/1,572 | — | 97.97 | — / 70,399 | 1,568 |

The original LogiQA prompts, training examples and complete raw outputs are retained privately. The release checks generated text against both private splits for 13-word source spans and complete shorter passages, questions, options and sentences. For source fragments under four words the check requires a complete delimited output clause. The frozen scorer reproduced every published label from the intact private output. A matching output carries a SHA-256 commitment in place of its text and token IDs. Each evidence archive includes the full frozen letter labels, per-input message hashes, counts, timings and GPU transport receipt.

Run the following from the repository root to reproduce the screen from the published student and teacher labels.

```sh
r=reports/p012_20261111
python "$r/amendment11_b3_s17_v1/verify_screen.py" "$r/amendment11_b3_s17_v1" "$r"
```
