# Amendment 11 Addendum 8 · Review C

[Protocol](https://github.com/Townzc/2P1R_Reasoning_Post/blob/9a5e80486c38bc9c796adfd2612bea408f902f61/audit/claude/20261212h/P012_AMENDMENT_11_ADDENDUM_8.md) · [Diff](CODE_AND_ENTRY.diff) · [Bindings](BINDINGS.json) · [Checksums](SHA256SUMS)

S5 compares Qwen2.5 Instruct students on GSM8K. Every fine-tune uses seed 17, the frozen Qwen template, the full 1,319-question greedy evaluation and eight V1 draws per question. Two additional greedy evaluations use the untuned snapshots. This packet contains CPU checks and previously released results.

## Pinned models and research use

| Student | Upstream revision and license | Snapshot inventory |
|---|---|---|
| Qwen2.5-0.5B-Instruct | [7ae55760 · Apache License 2.0](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/7ae557604adf67be50417f59c2c2f167def9a775/LICENSE) | [10 files](../c1/Qwen__Qwen2.5-0.5B-Instruct_FILES.json) |
| Qwen2.5-3B-Instruct | [aa8e7253 · Qwen Research License Agreement](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/aa8e72537993ba99e69dfaafa59ed015b17504d1/LICENSE) | [12 files](../c1/Qwen__Qwen2.5-3B-Instruct_FILES.json) |

This is noncommercial research and evaluation. The 3B license defines the licensed materials in §1, restricts use to research and evaluation in §2, and addresses redistribution and output-based model development in §§3–4. We found no restriction on publishing generated responses as research evidence for this evaluation. The release covers the evaluation outputs, configuration records and hashes. It excludes model weights and optimizer states. Built with Qwen.

The execution host downloaded both snapshots anonymously. [Model bindings](MODEL_BINDINGS.json) record the Git blob identities, large-file SHA-256 values and license hashes. The repository file identities were checked against the official pinned revisions. The four tokenizer files match the existing Qwen2.5-1.5B-Instruct snapshot byte for byte. [Offline checks](OFFLINE_CACHE.json) verify that both environments can load the pinned tokenizer and model config without network access. [Native data](DATA.json) and [source references](SOURCES.json) bind the original files and recipes.

## Admission and timing

| Student | Main grid | Conditional extra rate |
|---|---|---|
| 0.5B | L, P, K8 and R at 3e-6, 1e-6, 1e-5 | For P or R individually, one 3e-5 fit if 1e-5 is the unique greedy winner |
| 3B | L, P, K8 and R at 3e-6, 1e-6, 1e-5 | For P or R individually, one 3e-7 fit if 1e-6 is the unique greedy winner |

The first 1,024-update 3B fit is P at 3e-6. Its time is the trainer wall time plus both evaluation wall times including scoring, excluding publication. A total strictly over 3,000 seconds restricts 3B to 1e-6 and 3e-6, including no boundary extension. The timer never interrupts a run. The nominal 24 fits become 20 if this rule fires, before any eligible extensions.

Both A800s support all three phases. The sampled launcher verifies the physical device reported by training and greedy evaluation before forwarding the unmodified V1 worker to the same device. Both volumes are checked before training. Each 3B fit requires at least 15 GiB for training and 3 GiB for evaluation. Removal of a new checkpoint requires published evidence and a host-side match.

## Review and reproduction

- [Check outputs](CHECKS.json) include both untuned evaluations and all 28 possible trained endpoints. Both physical routes return identical checks. Each training config matches the same-shape 1.5B recipe apart from the student, its revision and the rate.
- [Sampling comparison](SAMPLING.json) binds the implementation and all 10,552 ordered seeds per sampled evaluation to V1 and H5. Temperature is 0.7, top-p is 1 and the seed is 20261203 + 8 × question position + draw, both indices starting at zero.
- [CPU suite](CPU_TESTS.json) checks seed and rate restrictions, the exact 50-minute cutoff, strict boundary maxima, storage reserves, device consistency and prediction direction.
- [H5 replay](H5_REPLAY.json) matches the Qwen portions of the [published H5 analysis](../amendment11_addendum7_results_v1/h5/ANALYSIS.json), including 28 Qwen endpoints, the two-seed greedy and seed-29 sampled comparisons, fold choices and bootstrap draws. The actual S5 comparison uses the [seed-17 H4](../amendment11_addendum6_results_v1/ANALYSIS.json) greedy reference for 1.5B.

```sh
python -B -m operations.p012.a11_addendum8_s5_review --private "$SCRATCH"
python -B -m operations.p012.a11_addendum8_s5_analysis --h5-replay --output "$SCRATCH/replay.json"
```

Use `--index` and `--output` for a cleared S5 result index. The primary estimator selects on the opposite fold for each arm and metric. The full-test maxima and fixed-rate contrasts are also recorded. Every grid-edge selection is flagged.

[Regression checks](PREVIOUS_CHECKS.json) also reproduce all 26 packet A and 20 packet B check payloads under the packet C code. Active A and B runs keep their own reviewed commits.
