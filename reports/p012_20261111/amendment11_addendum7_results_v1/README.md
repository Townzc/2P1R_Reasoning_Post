# Amendment 11, Addendum 7 · Execution record

The first platform check passed. The F1 run with 4,096 questions, one solution and one epoch reached a first-step loss of **0.4926**. All five retained references for Llama Instruct, the same training file and seed 17 also gave 0.4926. The maximum absolute difference was 0.0000 against a tolerance of 0.0002. The run used 512 optimizer updates at 3e-6.

This is a new two-A800 server instance with a restored environment. Treat the host and system volume as changed from Addendum 6. The previous card was `GPU-2ce00b18-0986-ac24-ed28-55f9be4c333b`. Card 0 now uses `GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb`. The prior checkout and environment files have new creation times on the system volume. The provider's physical disk identity is unavailable. The retained data and the first-step comparison provide the reproducibility checks across the migration.

## Review and evidence

Packet A runs on `ffc0c32fc8fbe6e51270bd3164952d3b7ff54567` under the acceptance at `4cf96117053386c758af6f17e6e19839e8ddd690` on the review branch. The reviewer required the F1 platform check before H5. The remaining five F1 cells follow H5, then T2. [Packet A](../amendment11_addendum7_review_a_v1/README.md) · [Native CPU checks](verification/native-a.json) · [Scientific checkout](verification/a-checkout.json)

The [numeric evidence index](INDEX.json) links to each evaluated checkpoint. Each `VERIFIED.json` records the original archive digests, measured storage, phase order, routing and first-step references. The public archives preserve the training data, effective recipe, trainer state, question order, raw numeric-task responses and labels. Runtime logs and machine-specific configuration files stay on the host. The archives use repository-relative template names and a portable worker command. The generation-manifest and sampled-source digests are rebound to these public bytes. The registered checkpoint names use the fixed project mount defined in the evaluation code. The receipt lists every changed or omitted member by digest.

Each `RETIREMENT.json` records the public evidence commit, independent Git tree and SHA-256 checks on the host, and UTC times for each removed weight shard. Other checkpoints remain protected. The LogiQA release uses a separate index and the B3 choice-only schema. Its private input and raw response text stay on the host.

All blocks are exploratory. The final decisions will use the frozen comparisons in revision 1 of Addendum 7.
