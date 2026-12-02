# A11 dual-A800 environment checks

The confirmed host exposes two A800-SXM4-80GB devices with a shared filesystem. GPU-1 is physical index 0 and GPU-2 is index 1. The launcher resolves each physical index to its CUDA UUID. Only the owner operates instance power.

The two Python 3.11 environments use the P012 training and evaluation lockfiles. Training uses the original flash-attention wheel SHA-256 and the reviewed LLaMA-Factory Git object. A local Git mirror can supply that identical object. The asset verifier checks each snapshot file against C1 before constructing the offline Hugging Face snapshot paths. Main-grid files use C6 hashes, and LogiQA files use the A9/A10 accepted bindings. The public receipts omit task text, login details and tokens.

Run `python -m experiments.p012.a11_setup_check assets --make-snapshots --receipt FILE` on the staged host. Run the same module with `train` and `eval` in their respective interpreters. The runtime receipt requires package-version parity, the Git revision, successful dependency and import checks, and both physical devices.
