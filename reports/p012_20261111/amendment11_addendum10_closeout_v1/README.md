# C1 retrospective validation after rate expansion

[Offline entry point](../../../operations/p012/a11_addendum10_e_replay.py) · [Tests](../../../tests/test_p012_a11_addendum10_e_replay.py) · [CPU checks](CPU_TESTS.json) · [Decision receipts](REPLAY.json)

## Failure and correction

At data cut `13a6ababd`, replay of the Llama MATH L, P and R decisions raised `Need exactly the original three validation counts`. The live scheduler made each decision before fitting any outer rate. During later replay the original verifier read the completed first draw. It used the twelve original final checkpoints for the untuned comparison, then passed **all** rates to the function that expects three rates per allocation.

The new entry point calls the original `initial` function and sends those same twelve final validation counts to both calculations. The underlying comparison, treatment of ties and suppression of only the lower MATH edge remain unchanged. The full inventory still has to contain every required outer checkpoint, with its decision digest. Extra, missing or misbound results fail the final check.

The change is confined to offline verification. This submission leaves every existing source file, run, decision, weight receipt, prediction and endpoint unchanged. It adds no GPU work.

## Reproduction

Run from the repository root. The first command can run as soon as all sixteen decisions are public.

```sh
python -B -m operations.p012.a11_addendum10_e_replay decisions
python -B -m pytest -p no:cacheprovider -q tests/test_p012_a11_addendum{9_analysis,9_closeout,9_reconcile,10_e,10_e_replay}.py
```

The second command uses shell brace expansion. The regression fixture includes the already published fourth rates in its first-draw directories. It reproduces the failure before checking corrected results and rejection of tampered or missing evidence.

At the recorded cut all sixteen decisions reproduce, including the suppressed Qwen MATH R extension. The original untuned prompt yielded 307/500 and the best of twelve final validation endpoints yielded 275/500. L, P and K8 each extend to 1e-5. The separately selected M2 prompt has no role in E.

The 241 available endpoints include 237 trained checkpoints and four untuned baselines. The replay verified 1,663,277 responses. C1 requires 171 training runs and 288 trained checkpoints. The incomplete inventory correctly failed the final check.

## Final inventory

Once all 292 endpoints are available, the complete offline check is

```sh
python -B -m operations.p012.a11_addendum10_e_replay full
```

For the release, enter `a11_addendum10_e_replay.closeout()` around the existing publisher's `closeout()` call in a dedicated CPU process. This preserves the original archive checks, live host reconciliation, prior inventory checks and publication rules. The context restores the prior bindings even on exceptions.
