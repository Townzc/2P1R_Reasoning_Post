# Addendum 17 · Qwen3.5-4B on a second training draw

**Review before execution.** This packet tests whether the learning rates selected on the first set of 512 training problems transfer to a second set. The first draw's two seeds shared training problems. The new draw uses seed 17 only. Each comparison holds training problems fixed across L (two passes) and R (sixteen passes).

[Four requests](REQUESTS.json) · [Data hashes](DATA.json) · [Costs](FORECAST.json) · [Rules](RULES.json) · [Predictions](PREDICTIONS.json) · [Source bindings](BINDINGS.json) · [CPU tests](CPU_TESTS.json) · [Offline rehearsal](REHEARSAL.json)

## Scope and lineage

The approved protocol is `audit/claude/20261228b/P012_AMENDMENT_11_ADDENDUM_17.md` at `a3469d46c` on `claude/audit`. The runner inherits [Addendum 16](../amendment11_addendum16_review_v1/README.md) at `327ef1003`. The [first-draw analysis](../amendment11_addendum15_results_v1/analysis/ANALYSIS.json) at `d7a1c259d` received acceptance at `cc3cbc43e`. Its best two GSM8K R rates were separated by one validation question, 460 versus 459. Both learning rates are fixed here. The four requests exclude validation, rate selection, P, long solutions and additional seeds.

The [registry](../../../operations/p012/a11_addendum17_registry.py) checks the eight original test panels, the two selected rates per task and the [C1 manifest](../amendment11_addendum9_review_a_v1/DATA.json). Each new request uses the accepted T8 short-run code path (internal stage 4) with a separate run identifier and verdict. The model revision, non-thinking renderer, LoRA rank 32, optimizer, batch of eight, cosine schedule, training mask, greedy sampler and scorer follow the selected T8 recipes. No previous result is overwritten.

## Training and test inputs

Use `<task>/20261203/p512_k1.jsonl` relative to the C1 data directory. Both files have 512 distinct parent problems. The specified draws overlap on 35 MATH and 30 GSM8K parent IDs. We kept those rows. The paired intervals quantify uncertainty over test questions conditional on these training draws.

| Task | Input tokens per pass | Test questions | Test positions in original file |
|---|---:|---:|---|
| MATH | 220,382 | 2,500 | 1, 3, 5, …, 4,999 |
| GSM8K | 129,988 | 1,319 | All in order |

MATH source SHA-256 is `19019b07cca9bedc519149cef9fad8765cc40cb0fc1129b28485dab0d750848d`. Read the bytes, check the digest and 5,000 nonempty lines, then concatenate `lines[::2]` with the original line endings. The resulting SHA-256 is **`2ce17d3946e98d3784c714dd8337369099199939b7b2ea565ae8108e1fab4273`**. The new runs use seed 17 plus the zero-based position in the evaluated file. The analysis takes the same odd positions from each full first-draw MATH trace and checks prompt lengths across all six panels per task. No input text or completions are included.

## Order, reservations and recovery

| Order | Task | Arm | Rate | Updates | Forecast USD | Hold USD | Margin at opening USD |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | MATH | R | 4.905e-6 | 1,024 | 3.329326 | 4.993989 | 1.692892 |
| 2 | GSM8K | R | 4.905e-6 | 1,024 | 1.665542 | 2.498313 | 0.859241 |
| 3 | MATH | L | 1.635e-4 | 128 | 1.060265 | 1.590397 | 0.101615 |
| 4 | GSM8K | L | 1.635e-4 | 128 | 0.318676 | 0.478013 | 0.153734 |

The opening ledger has USD 281.313119047 settled. Measured training input lengths and selected seed 29 test usage give a forecast of **USD 6.373808720** and a cumulative **USD 287.686927767**. For MATH, halve both prefill and completion counts and round each up. These estimates replace the proposal's preliminary USD 6.22. Margins assume earlier runs settle exactly at forecast. An extra USD 0.102 across the R runs would block the third reservation.

The [entry point](../../../operations/p012/a11_addendum17.py) requires an unconditional `accepted` in the latest `audit/claude/<date>/VERDICT_ADDENDUM17.json` on `claude/audit` with this packet's full commit as `target_commit`. It rechecks the verdict and the current day's rates at admission. Before live execution, check available provider credit including storage separately. The training and sampling limit stays at USD 288.

Run one job at a time, only after all predecessors have published complete receipts matching settled ledger records. An unfinished R blocks L. Reserve 1.5 times each forecast, including on a retrain. Use exact decimal amounts and include prior charges, pending holds and discarded work. Stop if the reservation does not fit. No new attempt may start at or after 2027-01-04 00:00 Pacific time.

Keep interrupted work and its hold. The T8 recovery path requires at least 1,200 quiet seconds and provider evidence, with at most two recoveries per job. Reuse a verified final state or sampler where possible. A discarded training prefix counts against the limit before a new reservation. An interrupted evaluation retains the fit and charges discarded calls separately. Every attempt and charge remains in the replay record.

## Frozen analysis

The [analysis](../../../operations/p012/a11_addendum17_analysis.py) pairs questions and computes L minus R in percentage points. The first draw averages seeds 17 and 29 within each question. The combined estimate gives one half to each draw, with weights 1/4, 1/4 and 1/2 on the three seed panels. For each estimate, resample paired questions 10,000 times with PCG64 seed 20261217 and linear 2.5% and 97.5% quantiles.

For the new and combined panels, **equivalent** requires both interval endpoints strictly inside ±3. **Clear** requires an absolute point estimate of at least 3, an interval excluding zero and the same nonzero sign in both draws. All remaining cases are **indeterminate**. Report both draws, their combined estimate and the pass-16 to pass-2 R loss ratio. Each pass weights step losses by supervised target tokens. Only a ratio strictly below one half counts as continued memorization.

| Prediction | Criterion | Confidence |
|---|---|---:|
| D-a | Neither new R run meets the memorization criterion | 95% |
| D-b | New GSM8K absolute gap below 3 points | 94% |
| D-c | New MATH absolute gap below 3 points | 94% |
| D-d | Both new comparisons equivalent | 65% |
| D-e | Both combined comparisons equivalent | 88% |

If D-b and D-c hold, report that the inherited rates again show no loss of three points or more from repetition, together with the separate interval decisions. A new L advantage of at least three points makes that task an exception to the 4B claim and raises a transfer concern. A new R advantage of at least three points counts as a benefit from repetition. These directions use unrounded gaps.

## Verification

From the repository root in the locked T8 environment, the CPU suite uses public inputs. Preparation and the [rehearsal](../../../operations/p012/a11_addendum17_rehearsal.py) also need the private datasets, cached model assets, the archived price page and the original ledger.

```sh
python -m unittest discover -s tests -p 'test_p012_a11_addendum1[567]*.py'
python -m operations.p012.a11_addendum17 prepare
python -m operations.p012.a11_addendum17_rehearsal
python -m operations.p012.a11_addendum17 verify "$REVISION"
```

Set `REVISION` to the full review submission commit. The offline rehearsal disables socket connections and replaces the SDK service with synthetic replies. It exercises the renderer, optimizer loop, sampling requests, scoring, settlement, publication checks, independent replay and analysis on a temporary ledger and a local repository without remotes. Synthetic measurements are discarded.

After acceptance, the same module takes `run "$REVISION" "$RUN_ID"` for one registered request, `replay` to reconstruct its receipt and `public` to verify published files. For a disconnect use `inspect` before `recover`. Use `analyze "$REVISION"` after all four results are published. The results directory is `amendment11_addendum17_results_v1/`. The analysis starts pending independent review.
