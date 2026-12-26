# T3 formal training data and request ledger

The [execution program](../amendment11_addendum11_t3_execution_v1/README.md) was published at 25a85a1ef. This data release precedes the untuned evaluation and every formal fit. [The full data receipt](DATA.json), [source and file hashes](BINDINGS.json) and [CPU checks](CPU_TESTS.json) identify the frozen inputs.

| Dataset | Parents | Total sequence tokens | Max sequence | Supervised tokens | Ordered private dataset SHA-256 |
|---|---:|---:|---:|---:|---|
| [concise_512](concise_512.jsonl) | 512 | 166,285 | 1,067 | 123,030 | `96e74e8a027b23203220c9b5349b9ad08c562fa56d711ca5ed36922a2666e50f` |
| [long_512](long_512.jsonl) | 512 | 355,314 | 2,211 | 312,059 | `6427495d053f87140fc539ded25cbbe9c66708d88b93c014222911157ab5e41d` |
| [thinking_512](thinking_512.jsonl) | 512 | 2,330,677 | 8,161 | 2,287,422 | `1b25bc7b1606e666f6d15dda5145e9edf593d12fa50eb697ed24abfaa4156271` |
| [concise_4096](concise_4096.jsonl) | 4,096 | 1,708,343 | 1,713 | 1,281,997 | `4e38b672f935c054cc7c53727cbc1c72c54ad8abba7138f428bb7be35f7e9cc2` |

Each JSONL line identifies the T0 rank, original question number, parent ID, token counts and the hashes of the rendered example, prefix and supervised target. Dataset hashes use the ordered list of private examples with ids and prefix length. All hashes use SHA-256 over compact sorted UTF-8 JSON with a final newline. The public manifest file hashes are separate. Teacher lengths for short and long answers use the teacher tokenizer on the T0 solution. For thinking they count returned tokens except a final teacher stop token. Student sequence lengths include the entire chat prefix, assistant content and stop.

## Selection and costs

The common set uses the first 512 qualifying parents through T0 rank 699. The 53 eligible pilot responses were replayed, with no new calls for the first 64 parents. There were 1,410 new teacher attempts and 459 new eligible parents. The new cap was 10,240 tokens. The original pilot cap was 16,384. New teacher charges are bounded by USD 9.339837258 at uncached rates. The pilot is accounted for separately. See the [plan](TEACHER_PLAN.json), [attempts](TEACHER_CALLS.jsonl) and [wave admissions](TEACHER_BUDGET.json).

The three 512-parent sets have identical question order and tokenized prompt prefixes. All 187 skipped T0 parents are retained in the remaining 3,584 short rewrites, in T0 order. The full set has 4,096 distinct IDs. T0 ranks 161, 3582 have equal problem text after stripping whitespace. Both distinct originals were retained in the approved inventory. No training parent matches any of the 5,000 MATH test questions by ID or whitespace-stripped text. No sequence exceeds 8,192 student tokens.

## Execution

The [request inventory](REQUESTS.json) binds one untuned evaluation and 14 fits to the common [1,000-question roster](../amendment11_addendum11_review_v1/EVALUATION.json). Only the six requests with an active order may run, one at a time. Each new cell requires a fresh ledger admission. Both thinking R fits await independent review. No phase 3 or 4 training data were requested.

Use the [public and private replay commands](../amendment11_addendum11_t3_execution_v1/README.md) in the isolated pilot environment. Formal observations are pending independent review.
