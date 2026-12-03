# Amendment 11 minimum delivery for retrospective review

B0, B1 and D-G1 comprise 17 seed-17 greedy evaluations on the dual-A800 instance. The archives contain 59,233 scored responses. Fifteen endpoints used full-parameter fine-tuning, and two B1 endpoints used the untrained students.

| Block | Endpoints | Evidence | Numeric checks |
|---|---:|---|---|
| B0 | 4 | [Packets, timing and transport](../amendment11_b0_results_v1/README.md) | [Platform reconciliation](../amendment11_b0_results_v1/B0_RECONCILED.json) |
| B1 | 8 | [Packets and primary metrics](../amendment11_b1_s17_v1/README.md) | [Paired contrasts and four predictions](B1_ANALYSIS.json) |
| D-G1 | 5 | [Packets and timing](../amendment11_d_g1_s17_v1/README.md) | [Ladder predictions and paired contrasts](D_G1_ANALYSIS.json) |

## B0

The largest absolute change from the four original seed-17 scores was 0.540 percentage points. The per-endpoint threshold was 2.0 points. The first GSM8K-L evaluation ended during device initialization with zero model outputs. Its recorded second evaluation used the original weights. [Incident and retained file hashes](../amendment11_b0_results_v1/INCIDENT.json).

## B1

Both the full-test and MATH-500 primary metrics use the R1 exact-or-math-verify rule. Contrasts use all 5,000 paired IDs with the registered 10,000-replicate bootstrap. Intervals condition on training seed 17.

| Student | P − L (pp, 95% CI) | R − L (pp, 95% CI) | P − untrained (pp, 95% CI) |
|---|---:|---:|---:|
| qwen_instruct | -0.56 [-1.78, +0.62] | -8.18 [-9.48, -6.92] | +0.84 [-0.56, +2.22] |
| llama_instruct | +1.84 [+0.58, +3.12] | -7.64 [-8.86, -6.46] | +10.76 [+9.38, +12.10] |

Qwen short-CoT L minus the formal main-grid L was +7.96 [+6.64, +9.28] pp. The training source and the evaluation protocol differ in that registered contrast.

The registered decisions were B1-a unmet, B1-b met, B1-c met, B1-d met.

## D-G1

The 512- and 4,096-problem results fixed the extrapolations before either larger endpoint reported. The registered GSM8K hit band was ±4 pp. [Timestamped forecast](../amendment11_d_g1_s17_v1/D1_FORECAST.json).

| Problems | Linear forecast | Flat forecast | Observed | Observed − linear (pp) | Within band |
|---:|---:|---:|---:|---:|---|
| 16,384 | 38.92% | 29.72% | 42.30% | +3.39 | Yes |
| 65,536 | 48.12% | 29.72% | 52.92% | +4.80 | No |

The 65,536-problem result exceeded the upper edge of the registered band by 0.80 pp. The registered saturation criterion requires an observation below the forecast.

The 4,096-problem augmented endpoint minus the original P endpoint was -0.99 [-3.64, +1.67] pp. The equal-budget two-solution endpoint minus the 16,384-problem one-solution endpoint was -1.82 [-4.47, +0.83] pp.

D-2 was met and D-3 was met on this seed.

## Provenance

[INDEX.json](INDEX.json) lists the digest of each archive, counts, run times, peak memory, device index and scientific checkout. B0 used clean science commit `0ed61b4d` under review `bdb20e9c`. B1 and D-G1 used clean `5fd386d4` under review `e8a0bb07`. Each cell used the same scientific commit for training and evaluation. All 17 evaluation transport receipts bind adapter commit `5fee21cc` and the SHA-256 accepted in `ac2a422d`. Every D-G1 archive references the [shared D0 training files](../amendment11_d0_data_v1/INDEX.json), accepted at `claude/audit 33c64505`.

On the release workstation, the B1 primary counts and numerical decisions reproduced the A800 CPU result from the public packets. The D-G1 comparisons use the formal same-seed P archive and the published D-G1 labels.

## Reproduction

From the repository root, use the registered NumPy 2.5.4 environment for the two contrast calculations. Each command prints JSON.

```sh
r=reports/p012_20261111
v=$r/amendment11_minimum_review_v1
python "$v/verify_index.py"
PYTHONPATH=. python "$v/compute_b1.py" "$r/amendment11_b1_s17_v1" "$r"
PYTHONPATH=. python "$v/compute_d.py" d_g1 "$r/amendment11_d_g1_s17_v1" "$r"
```

## Independent audit

Claude accepted all 17 endpoints in audit commit `8fb36ac9`. The 39 B1 differences against math-verify alone all satisfy the registered Li exact-match normalization. The original labels and decisions stand. The independent audit did not remeasure token counts, memory or time. [Audit report](https://github.com/Townzc/2P1R_Reasoning_Post/blob/8fb36ac9/audit/claude/20261202f/AUDIT_680c5446_A11_MINIMUM.md), [acceptance receipt](AUDIT_STATUS.json).
