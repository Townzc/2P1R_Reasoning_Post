# A11 local grid launcher prereview

The B0 pre-review at `bdb20e9c` accepted the four-cell launcher and asked for a common submission for subsequent endpoints. This candidate implements Amendment 11 and Addendum 1. B0 remains on its reviewed checkout. The original training CLI, generation, scoring, checkpoint and termination modules retain their reviewed contents.

## Training inputs and updates

`python -m experiments.p012.a11_grid list` lists the endpoint names. Use `check ARM` to validate the input digest, dose, model family and evaluation reference on CPU. The `train` and `eval` commands require a clean Git checkout whose HEAD equals `P012_CODE_COMMIT`. GPU-1 serves B1, E1, G1, S1 and H1. GPU-2 serves D. Each endpoint uses the reviewed B0 training function and phase memory sampler. D requires the independent review's exact STATS.json digest and enforces its per-task admission floor and top. Separate attempt numbers retain previous training or evaluation artifacts.

The A11 cell registry extends the configuration lookup while preserving the original 4,096-parent freeze iterator. Learning rate changes apply only to H1. C1 binds all model, tokenizer and snapshot bytes. C6 binds the original ordered parents, eight selected solutions per parent and holdouts. MAIN_DATA.json binds the derived files. The original L and P files reproduce byte-for-byte for both tasks. S1 uses the full C6 eligible GSM8K pool minus its 500 held-out parents. For parents outside the original training selection it retrieves the original first solution from the two C5 databases after checking their SHA-256 hashes. The redraws at seeds 20261203, 20261204 and 20261205 share 30, 45 and 38 parents with the original L file, respectively.

B1 uses the approved 512- and 4,096-row files, seed 17, batch size 8, cutoff 4,096 and 128/1,024/1,024 updates. It checks full training lengths with the frozen LLaMA-Factory encoder before training. Its generation uses R1's prompt, stop strings, 1,024-question submission batches, model-family template setting and 16,384-token generation limit. Its 5,000 inputs and 500 subset identifiers come from the frozen full MATH packet. Both trained and untrained students use the original exact-or-math-verify score. RESULTS.json records the primary all-question and subset scores. The original scorer's exact-only diagnostics remain available. The existing generation and scoring modules accept the full input directly.

## E1 loss accounting

R-prime retains the original R training rows and training hyperparameters. Its evaluation configuration uses evaluation at step zero and each epoch, single-example batches, prediction loss only and named evaluation datasets. Each of the two evaluation sets is partitioned by the exact number of supervised tokens computed by the frozen LLaMA-Factory encoder. Within a bucket every sample has equal target length. The Trainer's bucket mean therefore weights each token equally. The reduction weights each bucket by its target-token count to recover the corpus mean for the train-512 and held-out-500 sets separately. It checks all buckets at steps zero through 1,024 in increments of 64. NLL_BUCKETS.json and NLL.json retain the denominators, source hashes and 17 pairs of measurements. The scientific modules and trainer source require no changes.

The 512-parent one-epoch arm gives 64 updates at the registered batch size. Amendment 11 lists 32. That arm awaits an owner decision. The launcher supports the 64-update interpretation with an explicit option. The remaining E1 doses are unambiguous.

## CPU checks

All 34 non-D endpoint specifications passed data and evaluation preflight, including both untrained B1 students. The remaining 22 listed specifications include the conditional 32,768/65,536 D alternatives. Their actual training files depend on D0. The tests cover input and subset identity, all step counts, the historical freeze boundary, D0 hash and size admission, source checkout binding and the token-weighted NLL reduction. B1 is first in the GPU-1 queue after the four-cell B0 report and platform check. The common launch path awaits independent review.
