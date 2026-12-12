# Amendment 11, Addendum 7 · Execution record

The first platform check passed. The F1 run with 4,096 questions, one solution and one epoch reached a first-step loss of **0.4926**. All five retained references for Llama Instruct, the same training file and seed 17 also gave 0.4926. The maximum absolute difference was 0.0000 against a tolerance of 0.0002. The run used 512 optimizer updates at 3e-6.

This is a new two-A800 server instance with a restored environment. Treat the host and system volume as changed from Addendum 6. The previous card was `GPU-2ce00b18-0986-ac24-ed28-55f9be4c333b`. Card 0 now uses `GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb`. The prior checkout and environment files have new creation times on the system volume. The provider's physical disk identity is unavailable. The retained data and the first-step comparison provide the reproducibility checks across the migration.

## Completed reports

| Report | Scope | New fits | Verified contrasts | Analysis |
| --- | --- | --- | --- | --- |
| [H5](h5/README.md) | GSM8K, second seed | 24 | [100](h5/RECONCILIATION.json) | [JSON](h5/ANALYSIS.json) |
| [F1](f1/README.md) | GSM8K, six formula targets | 6 | [1](f1/RECONCILIATION.json) | [JSON](f1/ANALYSIS.json) |
| [T2](t2/README.md) | GSM8K, fixed exposure | 8 | [48](t2/RECONCILIATION.json) | [JSON](t2/ANALYSIS.json) |
| [M1](m1/README.md) | MATH, full test set | 22 | [50](m1/RECONCILIATION.json) | [JSON](m1/ANALYSIS.json) |
| [B4-1](b4/b4_1/README.md) | LogiQA, L/P/R lower rates | 6 | [60](b4/b4_1/RECONCILIATION.json) | [JSON](b4/b4_1/ANALYSIS.json) |
| [B4-2](b4/b4_2/README.md) | LogiQA, S4 | 2 | [68](b4/b4_2/RECONCILIATION.json) | [JSON](b4/b4_2/ANALYSIS.json) |
| [B4-3](b4/b4_3/README.md) | LogiQA, upper rate | 3 | [74](b4/b4_3/RECONCILIATION.json) | [JSON](b4/b4_3/ANALYSIS.json) |
| [B4-4](b4/b4_4/README.md) | LogiQA, final second-seed decisions | 2 | [76](b4/b4_4/RECONCILIATION.json) | [JSON](b4/b4_4/ANALYSIS.json) |

Each report uses its frozen evidence index. LogiQA snapshots include the preceding B4 steps. The new-fit count refers to the named step. The comparison count includes fixed rates and descriptive full-test maxima.

## Review and evidence

Packet A runs on `ffc0c32fc8fbe6e51270bd3164952d3b7ff54567` under the acceptance at `4cf96117053386c758af6f17e6e19839e8ddd690` on the review branch. The reviewer required the F1 platform check before H5. The remaining five F1 cells follow H5, then T2. [Packet A](../amendment11_addendum7_review_a_v1/README.md) · [Native CPU checks](verification/native-a.json) · [Scientific checkout](verification/a-checkout.json)

The [numeric evidence index](INDEX.json) links to each evaluated checkpoint. Each `VERIFIED.json` records the original archive digests, measured storage, phase order, routing and first-step references. The public archives preserve the training data, effective recipe, trainer state, question order, numeric-task token sequences and labels. Two decoded responses have generated directory prefixes masked as described below. Runtime logs and machine-specific configuration files stay on the host. The archives use repository-relative template names and a portable worker command. The generation-manifest and sampled-source digests are rebound to these public bytes. The registered checkpoint names use the fixed project mount defined in the evaluation code. The receipt lists every changed or omitted member by digest.

Each `RETIREMENT.json` records the public evidence commit, independent Git tree and SHA-256 checks on the host, and UTC times for each removed weight shard. Other checkpoints remain protected. The LogiQA release uses a separate index and the B3 choice-only schema. Its private input and raw response text stay on the host.

All blocks are exploratory. The final decisions will use the frozen comparisons in revision 1 of Addendum 7.

## Two-card generation checks

Packet B runs on `ac69f89b9192043998736c4c16b0ef2594337c6e` under acceptance `88c5eed75457ba01ad87b4d42e1f3002de35cf32`. Both devices returned the same UUID from CUDA and NVML. Each worker saw exactly one card. [Packet B](../amendment11_addendum7_review_b_v1/README.md) · [Timestamped probe outputs](verification/GPU_PROBES.json)

| Probe | CUDA UUID | NVML UUID |
| --- | --- | --- |
| `--probe 0` | `GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb` | `GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb` |
| `--probe 1` | `GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08` | `GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08` |

The standalone check on card 1 preceded its first B4 training. Card 0 completed its first F1 evaluations under Packet A before the Packet B verdict arrived. Both F1 workers ran the identical `bind_numeric_device` check before generation. The standalone check on card 0 followed F1 and preceded the first H5 evaluation and all Packet B evaluations.

## F1 training exposure and platform result

Greedy scoring found 724 of 1,319 correct (54.89%). The frozen eight-draw sample yielded 49.05% across 10,552 responses. The formula predicted 55.22%, an observed error of −0.33 percentage points.

The [F1 comparison](f1/README.md) spans three training budgets. The P reference uses 1,024 optimizer steps with eight examples per step. Three holdouts used 512 steps, two used 2,048 and one used 4,096. All six differ from P in training exposure. The nearest anchor was more accurate for (2048, 1, 2) and (512, 4, 2), both at half the exposure of P. The formula had lower RMSE across the full set. The comparison between four solutions per question and one at 4,096 questions quadrupled training exposure. T2 holds exposure fixed at 8,192 examples.

## Recount and current evidence

[Independent checks](verification/README.md) · [GSM8K and MATH index](INDEX.json) · [LogiQA choice index](b4/INDEX.json)

## Public text masks for two generated responses

Privacy screening found directory-like strings in two Llama base samples at 1e-6. Both originated in generated text. The public copy replaces only the directory prefixes with `[generated-directory]`. The complete native files remain on the host. Each receipt records the hashes of the original and published streams and affected records.

| Cell and receipt | GSM8K question | Draw (zero-based) | Replacements |
| --- | --- | --- | --- |
| [K8](cells/h5_llama_base_gsm8k_p512_k8_e2_lr1em06_s29/VERIFIED.json) | 0912 | 4 | 108 |
| [R](cells/h5_llama_base_gsm8k_p512_k1_e16_lr1em06_s29/VERIFIED.json) | 0229 | 7 | 1 |

Both runs retain all 10,552 samples. Token IDs, prompts, seeds, lengths, termination flags and labels are unchanged. On the host, the frozen scorer reproduced the same extracted answer and label on each rendering. The generation-completion and scoring manifests bind the released response bytes. Each model was trained and evaluated once. Export resumed after the privacy checks.

## M1 device routing

[Packet C](../amendment11_addendum7_review_c_v1/README.md) was accepted at `a1a739d45b9b51cbcf3fe9c374a699b7fd81801b` for `fedc82205a8dfcaa3679e8ac7dfd342e4d88125f`. The scheduling change permits an idle card to take one eligible, unstarted cell from the tail of the other queue. Card 1 takes only M1 after B4. Card 0 can take B4 after the numerical queue. H5, F1 and T2 remain on card 0 under A. B4 remains on B. Each M1 student uses a single approved commit. Each training run and its evaluation stay on the same card.

All 32 M1 CPU checks matched packet B on the host under each device argument. [M1 bindings](verification/m1-bindings.json) · [Host checks](verification/native-c.json) · [Checkout verification](verification/c-checkout.json)
