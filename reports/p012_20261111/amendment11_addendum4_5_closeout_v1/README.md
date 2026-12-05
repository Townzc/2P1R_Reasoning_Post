# Single-A800 batch closeout

P1, H2 and V1 produced 39 endpoints. B3 Addendum 5 produced five more. The three earlier B3 seed-17 endpoints were independently reviewed before the extension. All 44 endpoint archives were published and checked against their native SHA-256 receipts.

| Stage | Completed endpoints | Results |
|---|---:|---|
| P1 | 18 | [Small-problem ladders](../amendment11_p1_s17_v1/README.md) |
| H2 | 8 | [Learning-rate grid](../amendment11_h2_s17_v1/README.md) |
| V1 | 13 | [Sampled evaluations](../amendment11_v1_s17_v1/README.md) |
| B3 A | 3 | [Second training seed](../amendment11_b3_addendum5_v1/A_RESULTS.md) |
| B3 B | 2 | [Two and four solutions per question](../amendment11_b3_addendum5_v1/B_RESULTS.md) |

These runs produced 242,398 new responses. The combined P1 and H2 packet accounts for 78,466, the five additional B3 endpoints for 7,860 and the thirteen sampling evaluations for 156,072. [Combined P1 and H2 review packet](../amendment11_p1_h2_review_v1/README.md).

The host verified every file in the five additional protected LogiQA checkpoints (28.83 GiB). The 15 P1 checkpoint retirements each followed independent evidence publication. [Five-checkpoint capture](B3_A5_ALL_CAPTURED.json) · [Endpoint capture](A11_ALL_ENDPOINTS_CAPTURED.json) · [Public archive and retirement hashes](A11_ALL_PUBLIC_ACK.json).

The host recorded the file-manifest digest and amount of storage reclaimed for each checkpoint retirement. [Per-run disk checks and all retirement receipts](../amendment11_checkpoint_storage_v1/TRAINING_SPACE_FINAL.json).

The 32 GiB host-memory check paused L29, S2 before their first update. The host released clean file cache and admitted all five runs after verifying the original CUDA probe. [Five host-memory admissions](../amendment11_b3_addendum5_v1/preflight/HOST_ADMISSIONS.json).

GitHub returned a reference-service error on the first push of one V1 subset evaluation. The second push published the same commit and evidence hash. A busy local Git index delayed publication of the seed-17 4,096-question D-G1 packet until the index became available. Both packets match their original A800 captures. [Recovered subset publication](https://github.com/Townzc/2P1R_Reasoning_Post/commit/c09ce748303cd5d41a45faab28dd8d5f082da0f5).

The AutoDL instance console showed the A800 powered off at the observation recorded at 2026-12-04T16:35:44+00:00. [Provider state](POWER_VERIFICATION.json).

The provider console showed 74.03% of the system disk and 91.55% of the data disk in use.

The return directory displayed the uploaded public ACK. The Jupyter connection closed before the separate native shutdown-request file could be retrieved. The power verification records the provider console observation.

After the owner restarted the instance on December 4, the original request was recovered. The host requested shutdown at 08:35:18 PST, 25.494 seconds before the console observation. It recorded an empty GPU process list and confirmed the public ACK. The hashes match the previously published capture of 39 endpoints, the ACK and all 15 individual P1 retirement receipts. [Original shutdown request](A11_ADD4_SHUTDOWN_REQUEST.json).
