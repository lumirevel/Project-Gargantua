# MRI Local-Realization Mosaic, Time-Evolving — Formal Run V1

Contract: `mri_local_realization_mosaic_time_v1.md`. The gates were approved
by the user on 2026-12-15 before this run and are applied unchanged.

## Run

- **Code.** Commit `fec33cf` on `feat/mri-mosaic-atlas`, clean worktree.
- **Build.** Isolated derived data `~/bh_toolchain/mri_work/dd_mosaic`.
  - Binary SHA-256 `c82c72f1808e…`.
  - `default.metallib` `707bf5374bf1…`.
- **Library.** `formal_time_v1/lib.bin`, SHA-256 `c621b1d70a3d…`, built
  fresh with the contract's build command.
  - It is byte-identical to the development library `mosaic_time_v1_kerr09.bin`.
  - 50 maps, ρ₁ = 0.747.
- **Harness.** `~/bh_toolchain/mri_tools/formal_time_v1.sh`, then
  `eval_time_v1.py`.
  - Output in `~/bh_toolchain/mri_work/formal_time_v1/`.
  - `gates.json` holds the decisions. `inputs.sha256` holds the hashes of
    the binary, metallib, library, baselines and every harness script.

## Gates

| Gate | Result | Value |
|---|---|---|
| C1 parity | PASS | 21,963 disk hits, geometry identical between the two times. <br>(a) max \|Δ\| 1.3e-4 (rms 1.3e-5). <br>(b) absolute residual 9.5e-5 over 19,998 hits. <br>(c) flipped-sign rms 0.26. <br>(d) max ct = −2.08e9 m (−28 M), so every hit has ct < 0. |
| C2 sweep | PASS | Sweep frames 0, 50 and 119 are byte-identical to direct renders. 120 frames at 0.10 s per frame. |
| C3 regression | PASS | (a) V1.4 F1 float buffer byte-identical. <br>(b) M6: the default profile-7 probe PNG is byte-identical to the `cbbe5a0` build. |
| C4 loader | PASS | Accepted at spin 0.9 (exit 0). <br>Each negative case exits non-zero; see below. |
| D1 wrap sign | PASS | Convention median 0.961 (min 0.867). Opposite median −0.069. |
| D2 ln M | PASS | Max \|Δ\| 1.6e-3 (limit 5e-3). |
| S1 expectation | PASS | ln E[F] per bin: −0.0011, +0.0006, +0.0005, −0.0009, +0.0005 (limit 0.005). |
| S2 one-point | PASS | sd ln F / emulation − 1: +0.2 % to +0.3 % (limit 3 %). |
| S3 temporal | PASS | Max \|ACF − emulation\| 0.0094 over 18 radius-lag pairs (limit 0.03). |
| S4 morphology | PASS | All 7 guards pass at t = 0 and t = 1234.5 M. The control fails 1 guard (globalDominantHighModeFraction 0.118 > 0.08). |
| S5 range | PASS | Clamp fraction 0 over 2 × 10⁶ samples. |
| I1 edges | PASS | 1.20 % of the interior. |
| I2 production SSAA | PASS | rms ln(U₂/U₄) 0.0235, mean −0.0012. |
| I3 Doppler | PASS | s_pred 2.307, slope −0.0003, rms 0.0092, no-Doppler slope 2.306. |

**C4 negative cases.** Each line is one case and its loader message.

| Case | Exit | Loader message |
|---|---|---|
| Payload byte flip | 3 | hash-bound sidecar check |
| Sidecar builder SHA | 3 | hash-bound sidecar check |
| Project root with a one-byte different builder | 3 | hash-bound sidecar check |
| Missing source map | 3 | named source missing |
| Wrong contract string | 3 | falls through to the schema-v3 single-atlas validator |
| Header/sidecar count mismatch | 3 | header mismatch |
| Spin 0 | 3 | spin binding |
| Spin 0.95 | 3 | spin binding |
| Sweep with the v5 static atlas | 2 | sweep needs a time library |

**All 14 gates pass.**

## Independence

As stated in the contract, every quantity was measured during development on
the same 50 maps.

- For S1–S5, D1, D2 and C1, the formal library is byte-identical to the
  development library, so the formal values reproduce the development values.
- I1–I3 were rerun on the formal library. The values agree with the
  development measurement on the earlier v0 library: I2 0.0235 vs 0.0235,
  I3 rms 0.0092 vs 0.0094.

This run confirms the pipeline and the frozen thresholds. It is not an
independent statistical test.

## Reported, not gated

**Comoving ACF.** Each cell is mosaic ± standard error.

| Lag (orbits) | 0.02 | 0.04 | 0.06 | 0.10 | 0.16 | 0.24 |
|---|---|---|---|---|---|---|
| Emulation | 0.826 | 0.655 | 0.604 | 0.458 | 0.289 | 0.127 |
| r = 1.5 r_s | 0.825 ± 0.002 | 0.656 ± 0.002 | 0.604 ± 0.004 | 0.458 ± 0.004 | 0.290 ± 0.007 | 0.120 ± 0.007 |
| r = 3 r_s | 0.825 ± 0.002 | 0.656 ± 0.003 | 0.608 ± 0.002 | 0.462 ± 0.004 | 0.294 ± 0.005 | 0.122 ± 0.007 |
| r = 6 r_s | 0.828 ± 0.003 | 0.655 ± 0.003 | 0.603 ± 0.004 | 0.459 ± 0.004 | 0.289 ± 0.004 | 0.118 ± 0.006 |
| Box (shear-compensated, no window) | 0.75 | 0.53 | 0.47 | 0.40 | 0.27 | 0.16 |

At short lags the synthesis is more correlated than the box, because of the
linear interpolation between snapshots. At long lags the life window lowers
the correlation. Neither is corrected.

**Other quantities.**

- **Ring-mean ln F.** Its sd over time is 0.044 at r = 1.5 r_s, 0.045 at
  3 r_s and 0.052 at 6 r_s. The box-mean value is 0.071.
- **Aliasing at SSAA 1.** rms ln(U₁/U₄) is 0.127 over the full interior and
  0.100 outside the edge mask. SSAA 1 is not admitted.

## Remaining limits

These are unchanged from the contract.

- One 1-orbit, 32/H, q = 1.9 sequence for every placement.
- Life T = 0.75 orbit.
- No footprint filter, so SSAA ≥ 2 is required.
- The observer clock is the profile-8 convention.
- `scientificPromotion = false`.
- The production library needs the multi-seed high-cadence GPU runs.
