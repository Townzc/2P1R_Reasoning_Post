# T3 execution and replay

The pilot and both T0 parent files were accepted at 68dd15fc7. This package implements the [registered fits](../amendment11_addendum11_review_v1/REQUESTS.json) and the [corrected decision rule](../amendment11_addendum11_t3_scoring_v1/ANALYSIS.md). [CPU checks](CPU_TESTS.json) and [source hashes](CODE.json) cover the executable and tests. A separate data release is required before formal student inference.

## Current queue

| Order | Student | Training | Seed | Updates |
|---|---|---|---|---|
| 1 | Untuned Inkling-2-Mini-Base | None | Fixed question seeds | 0 |
| 2 | Short rewrite L | 512 × 2 | 17 | 128 |
| 3 | Long answer L | 512 × 2 | 17 | 128 |
| 4 | Thinking L | 512 × 2 | 17 | 128 |
| 5 | Short rewrite R | 512 × 16 | 17 | 1,024 |
| 6 | Long answer R | 512 × 16 | 17 | 1,024 |

The [entry point](../../../operations/p012/a11_addendum11_t3.py) checks that the code and data match a published commit, verifies earlier results against the remote tracking branch and checks the requested position. The [runner](../../../operations/p012/a11_addendum11_t3_runner.py) reconstructs all 14 phase 1 and 2 fit requests plus the untuned baseline. Only the six entries above can run in this release. Both thinking R fits await review of the program and seed 17 thinking L. Phases 3 and 4 have no requests in the executable. No additional teacher generation is enabled.

## Data and training

The [teacher](../../../operations/p012/a11_addendum11_t3_teacher.py) replays the original 64 parents and 126 attempts, including 53 eligible items. The remaining attempts use a 10,240-token cap. Seeds use the original one-based source position. No wave can cross the last needed parent. The [data builder](../../../operations/p012/a11_addendum11_t3_data.py) checks identical prompt prefixes across the three 512-parent sets. The 4,096 short rewrites put the common parents first and include every remaining T0 parent in order. The full 5,000-question MATH test set is excluded by ID and by whitespace-stripped problem text.

The [fit](../../../operations/p012/a11_addendum11_t3_fit.py) uses the pilot Inkling renderer, assistant loss mask including the stop token, batch normalization and Adam parameters. The epoch permutation uses the training seed plus the zero-based epoch. The learning rate follows the registered cosine schedule. Final sampler weights have no expiry. Each step records the row indices, learning rate, input and target counts, loss and a hash of the supervised log probabilities. Exact replay uses their private little-endian float64 representation. The [journal](../../../operations/p012/a11_addendum11_t3_io.py) records each request before submission. A missing reply blocks resubmission and keeps its reservation.

The [shared ledger](../../../operations/p012/a11_addendum11_ledger.py) checks the current Pacific day's prices before admission. Each student job forecasts the full training sequences, uncached prompt tokens and the 16,384-token evaluation ceiling on all 1,000 questions. The ledger reserves 1.5 times that forecast under the aggregate USD 280 limit. The reported conservative charge uses the full training sequence including the final token as in the pilot. The actual shifted input count is also reported. Completion charges use returned lengths. Posted billing and storage are tracked separately.

## Evaluation and audit

Every cell uses [the same inputs and sampling seeds](../amendment11_addendum11_review_v1/EVALUATION.json), one draw per question at temperature 0.7. Apply the [frozen answer scorer](../../../operations/p012/a11_addendum11_t3_scoring.py) to the complete response and separately to explicit body spans. Conditional accuracy uses only that cell's finished responses. Use [the new decision module](../../../operations/p012/a11_addendum11_t3_analysis.py) for sensitivity. The superseded function in the pinned scorer is unused. T3-c includes equality at −3 percentage points. Pilot student outputs remain unscored.

Run the CPU tests in the isolated Python 3.12 pilot environment with the [original version pins](../amendment11_addendum11_review_v1/PLAN.json). The SDK double uses synthetic replies and temporary databases. It exercises two optimizer steps and 1,000-question evaluation with and without an adapter. Tests cover score boundaries, data order, corruption, billing, duplicate admission and release gates.

~~~sh
python -B -m unittest discover -s tests -p 'test_p012_a11_addendum11_t3*.py'
~~~

After the data release, [public verification](../../../operations/p012/a11_addendum11_t3_public.py) works offline in a Git checkout with the accepted pilot history. It recomputes selection from the recorded attempt outcomes, token totals, optimizer schedules, score aggregates and ledger arithmetic. Private response content and supervised log probabilities are required to reproduce the underlying labels and losses.

~~~sh
python -B -m operations.p012.a11_addendum11_t3_public
~~~

With the private journals, frozen inputs and local audit references, use the following offline commands. RELEASE identifies the exact formal data release. CELL is one completed request id. The replay command cannot contact the service. It re-renders training examples, checks prompt hashes, recomputes optimizer inputs and losses and scores all 1,000 saved responses again.

~~~sh
python -B -m operations.p012.a11_addendum11_t3_teacher replay
python -B -m operations.p012.a11_addendum11_t3 verify --release "$RELEASE"
python -B -m operations.p012.a11_addendum11_t3 replay --release "$RELEASE" --cell "$CELL"
~~~

The operator prepares the four manifests with the prepare action, publishes the complete package and verifies that release. The paid run action takes the same release and cell arguments as replay. A result is exported only when a separate read-only pass reproduces it exactly. Public evidence omits text, adapter locations and provider identifiers.
