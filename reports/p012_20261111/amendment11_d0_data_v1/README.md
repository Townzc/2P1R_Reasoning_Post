# Shared A11 D training data

These three gzip streams reconstruct the 11 frozen D0 training files. Each row appears once across the release. The two first-solution streams hold the largest K=1 files in original parent order. The GSM8K second-solution stream supplies the alternate solution for each of the first 8,192 parents. INDEX.json binds every compressed stream and every reconstructed JSONL file to the frozen D0 statistics.

To materialize one file, run the following command from the repository root with a new output path.

```sh
python3 operations/p012/a11_d_public_data.py materialize \
  reports/p012_20261111/amendment11_d0_data_v1 gsm8k p8192_k2.jsonl ./p8192_k2.jsonl
```

The materializer verifies both the compressed bytes and the exact JSONL bytes. Later public D endpoint evidence records the shared index digest, task, filename and hash in training/inputs/SHARED_DATA.json. The private training inputs remain on the execution host.

The source is NVIDIA's OpenMathInstruct-2, revision `469216e3f46f4dacf476b382e192485ea51a143e`, licensed under CC BY 4.0. The A11 builder selects the two augmented source tags, filters contaminated or unusable examples, binds token lengths and provenance, and orders questions and solutions deterministically. [NVIDIA source and attribution](https://huggingface.co/datasets/nvidia/OpenMathInstruct-2/tree/469216e3f46f4dacf476b382e192485ea51a143e) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
