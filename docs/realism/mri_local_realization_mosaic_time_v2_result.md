# MRI Local-Realization Mosaic, Time-Evolving — Contract V2 Formal Run

Contract: `mri_local_realization_mosaic_time_v2.md`. Its gates were approved on
2026-12-15, before this run, without change to the draft.

**Result: all 15 gates pass.**

## Run

- **Code.** Branch `feat/mri-mosaic-atlas` at `fd09a1e`, with a clean worktree.
  The renderer was built into an isolated derived-data path.
- **Harness.** `~/bh_toolchain/mri_tools/formal_time_v2.sh` runs the gates and
  `eval_time_v2.py` decides them. Outputs go to
  `~/bh_toolchain/mri_work/formal_time_v2/`, with `gates.json` and
  `inputs.sha256`.
- **Library under test.** Built by the contract command. It is
  byte-identical to the development library, so this run confirms the
  development values and is not an independent test (see the contract's
  Independence section).

  | File | SHA-256 prefix |
  |---|---|
  | `lib.bin` | 793b4a1c0b7d |
  | sidecar | 1a7841aea4cb |
  | renderer binary | 7ddefa3cd0a6 |
  | metallib | 056a22389ffa |

- **S2b control.** The same maps and floor, built with `--marginal ln`.
- **Harness fix before the run.** Before this run, `char_v2_extra.py` was
  changed so that D2(b) uses the builder's (μ, σ) and D2(c) is reported
  separately, both as the contract text defines them. The development
  number 0.0315 had mixed the two: it was the table difference with the
  independent (μ, σ).

## Gates

| Gate | Result | Threshold | Pass |
|---|---|---|---|
| C1 parity | ratio 2.60e-4; absolute 2.36e-4; flipped-sign rms 0.256; all 21 963 hits have ct < 0 | 1e-3, 1e-3, ≥ 0.05, ct < 0 | ✓ |
| C2 sweep | frames 0, 50 and 119 byte-identical to direct renders | identical | ✓ |
| C3 regression | F1 identical; M6 identical; v1 path identical (texture, both collision buffers and both PNGs) | identical | ✓ |
| C4 loader | all 11 negatives exit non-zero; spin 0.9 is accepted | — | ✓ |
| D1 wrap sign | median 0.962; opposite sign −0.099 | ≥ 0.9; ≤ 0.2 | ✓ |
| D2 marginal construction | (a) 5.9e-8 <br>(b) 2.4e-7 <br>(c) Δμ 0.0015, σ ratio 1.3e-4 | 1e-5; 1e-5; 0.01 and 0.005 | ✓ |
| S1 expectation | max \|ln E[F]\| 0.0017 | 0.005 | ✓ |
| S2 one-point sd | +0.2 % to +1.0 % | 3 % | ✓ |
| S2b marginal | q 1e-3 ≤ 0.017; other quantiles ≤ 0.004; skew −1.11 to −1.16 against the source's −1.22. The control fails (max \|ΔQ\| 0.065, skew −0.63 to −0.65). | 0.03, 0.01, 0.2; control fails | ✓ |
| S3 temporal | max \|ACF − emulation\| 0.0074 over 18 radius-lag pairs | 0.03 | ✓ |
| S4 morphology | both slices pass; control fails 2 guards | — | ✓ |
| S5 range | clamp 1.3e-5 to 2.8e-5; source floor fraction 3.3e-5 | ≤ 6.6e-5 | ✓ |
| I1 edges | 2.1 % | 3 % | ✓ |
| I2 production SSAA | rms 0.0237, mean −0.0012 | 0.045, 0.01 | ✓ |
| I3 Doppler | slope −0.0005, rms 0.0095 | V1.1 | ✓ |

## C4 messages

- **Byte flip, builder SHA, other project root.** "requires a hash-bound
  local-realization-mosaic-time sidecar from the active builder".
- **Missing source.** "source snapshot is missing or changed".
- **Wrong contract (v0).** Not recognized as a time library. It falls through
  to the schema-v3 atlas check and is rejected there.
- **Header count, v1 contract on the v2 texture, H7.y set to 0.** "header does
  not match its sidecar".
- **Spin 0 and 0.95.** The spin mismatch message.
- **Sweep with a non-time atlas.** "needs a local-realization-mosaic-time
  library", exit 2.

## Reported

- **Aliasing at SSAA 1.** rms ln(U₁/U₄) = 0.14, mean −0.012. SSAA ≥ 2
  remains required.
- **Ring-mean ln F.** Its sd over time is 0.028, 0.031 and 0.034 at r = 1.5,
  3 and 6 r_s.
- The emulation ACF and the box-window ACF are in `gates.json` and the
  contract's "Reported" table.

## What this establishes

Atlas mode 4 can now render the two-seed, six-orbit q = 1.9 library under
contract V2. The synthesized one-point brightness distribution matches the
source box from the 0.1 % to the 99.9 % quantile, where V1 halved the skew.
Expectation, temporal correlation, periodicity guards and image gates are all
held. The v1 path is unchanged.

The contract's limits apply unchanged:

- one shear (q = 1.9) and one resolution (32/H);
- no coherence beyond one life;
- per-map contrast is not carried;
- `scientificPromotion = false`.
