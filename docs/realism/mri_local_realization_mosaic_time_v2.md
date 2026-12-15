# MRI Local-Realization Mosaic, Time-Evolving — Contract V2

Status: **contract. The gates below were approved by the user on 2026-12-15,
before the formal run, without change to the draft.**
Physics branch `feat/mri-mosaic-atlas`. Roles follow `06_ai_role_protocol.md`.

Related documents:

- `mri_local_realization_mosaic_time_v1.md`, the V1 contract. V2 keeps its
  geometry, motion, windows, time convention and image rules.
- `mri_mosaic_time_two_seed_characterization.md`, the unscored measurements
  that motivated V2 and set its thresholds.

## Purpose

V2 changes two things against V1: the source library and the one-point
marginal.

1. **Source library.**
   - V1 used one 1-orbit window (Mac, seed 1, orbits 19–20). That window
     decorrelates about 3 window-sd more slowly than the q = 1.9 ensemble.
   - V2 uses two seeds with six orbits each, so its temporal statistics rest
     on twelve 1-orbit windows.
2. **One-point marginal.**
   - V1 blends ln F. Its overlapping windows keep the variance but halve the
     skew: −0.64 against −1.22 in the source. So V1 under-represents dark
     patches and over-represents bright ones.
   - V2 blends per-map normal scores and maps the blend back through the
     source quantile function. The source distribution is then reproduced
     from its 0.1 % to its 99.9 % quantile.

V2 is still **not** a global disk simulation. The V1 statements hold
unchanged:

- No structure larger than one box is claimed.
- No coherence longer than one placement life is claimed.
- The content dynamics are those of the source box.
- The sidecar keeps `scientificPromotion = false`.

## Source data

- **Runs.**
  - Generalized AthenaK local boxes at 32 cells per H, q = 1.9,
    ν_z/Ω = 1.341641, t_cool·Ω = 1.5/q.
  - Seeds 1 and 2 (`rel32_q1.9_s1`, `rel32_q1.9_s2`), from the REL32 GPU run
    of 2026-12-15 on an H100 NVL.
- **High-cadence restarts.**
  - `hc32_q1.9_s{1,2}_o18` covers orbits 18–20. It restarted from the
    orbit-18 dumps.
  - `hc32_q1.9_s{1,2}_o20` covers orbits 20–24. It restarted from the
    orbit-20 dumps, used the same binary, and ran on a second H100 NVL pod.
  - Each restart reproduces its production map at every common output time
    (correlation 1.000).
  - Mass change was −0.33 % / −0.35 % over orbits 0–20 and −0.10 % / −0.06 %
    over orbits 20–24.
- **Joined sequences.**
  - Per seed, 300 cooling-flux maps every 0.02 orbit, orbits 18.02–24.00.
  - The 18–20 maps below orbit 19.99, plus the exact orbit-20 map, are
    followed by the 20–24 maps.
  - One near-duplicate seed-2 map (orbit 19.99998) is excluded.
  - The joined directories (`~/bh_toolchain/mri_work/seq_q19_o18_24/s{1,2}`)
    hold symlinks. The sidecar records the resolved paths and SHA-256 of all
    600 maps.
- **Zero flux.**
  - F/⟨F⟩ is floored at e⁻⁶, the renderer's ln F clamp, before the log.
  - The one-sided cooling function leaves 1.2e-5 of the cells at exactly zero
    flux.
  - 3.3e-5 of the cells lie below the floor. They render at the lower T_eff
    clamp under any floor ≤ e⁻⁶.

## Mapping (`local-realization-mosaic-time-v2`)

The builder `Blackhole/scripts/build_mri_mosaic_time_library.py`
(`--marginal anamorphosis`, the default) is normative. Its docstring and
`reference_ln_f` define the mapping.

Items 1–4 of V1 are unchanged:

1. the Kerr tile scale;
2. the placements and sin windows;
3. the Lagrangian motion;
4. the hash, the radial shift through the shearing-periodic boundary, and
   the shear-compensated, ρ₁-normalized interpolation.

V2 replaces item 5:

5. **Marginal (anamorphosis).**
   - **Normal scores.** Each source map l = ln(F/⟨F⟩), log-mean removed, is
     replaced by its normal scores g = Φ⁻¹((midrank + ½)/N). Ties share their
     mid rank. Snapshots store exp(g), and the content reader is unchanged.
   - **Blend.** z = Σ w_i v_i over the 8 placements, with **no ln M term**.
     Because Σ w² = 1 and each v is a standard normal score, z ≈ N(0, 1).
   - **Output.** ln F = Q(z), clamped to ±6, where
     Q(z) = Q_src(Φ((z − μ)/σ)).
     - Q_src is the pooled quantile function of the source ln F, with each map
       normalized to E[F] = 1.
     - μ and σ are the blend moments on a deterministic probe: 4 × 10⁵ points,
       seed 11, r from max(r_min, r_ISCO) to r_max, t from 0 to 5000 M.
   - Q is tabulated at 4096 points on z ∈ [−6, 6]. So E[F] = 1 holds, and the
     one-point distribution is the source's.
   - The instantaneous ring mean is not forced to 1, as in V1.
6. **Stored output.** Unchanged from V1: the T_eff factor
   x = clamp(exp(ln F/4), e^{±1.5}).

**What is traded.**

- Per-map normal scores equalize the contrast of the maps entering the
  blend.
- A void episode in one map keeps its morphology. Its depth, however, follows
  the pooled Q.
- Pooled scores, which keep per-map contrast, were tried and rejected: they
  overshoot the skew (−1.75 against −1.22).

**Time convention.** Unchanged from V1. The emission time is
t_e = 2√2 · diskFlowTime + ct/r_g, with ct < 0.

## Renderer selection

Atlas mode 4 is selected under profile 7 by a sidecar whose contract is
`local-realization-mosaic-time-v1` or `-v2`.

**Loader checks.**

- All V1 loader checks apply.
- `contract == mapping.contract`.
- Header texel 7.y is 1 for v2 and 0 for v1.
- A v2 library also needs 2 ≤ nQ ≤ 4096.

**Texture layout.**

- The v2 texture holds the header, radial tables, quantile table (one row),
  wrap offsets and snapshot blocks. It has no ln M block.
- New header fields: H4.x = zMax, H7 = (rowWrap, 1, rowQuantile, nQ).
- There is no Params ABI change and no new binding.

**Shader.** It skips the ln M sum when H7.y = 1 and applies the table lookup
after the blend.

## Sidecar schema (schemaVersion 1)

The V1 schema applies, with these additions and changes:

- `contract` is `local-realization-mosaic-time-v2`.
- `mapping.normalization` describes the anamorphosis.
- `mapping.marginal` is `anamorphosis`.
- `statistics` adds `blendMean`, `blendSd`, `calibrationPoints` and
  `sourceLnFQuantiles`.
- `builder.config` records `flux_floor` and `marginal`.

## Library under test

```bash
build_mri_mosaic_time_library.py \
  --seq <seq_q19_o18_24/s1>:18.0:24.01 <seq_q19_o18_24/s2>:18.0:24.01 \
  --source-provenance hc32_q1.9_2seed_o24.provenance.json --box-q 1.9 \
  --kerr-spin 0.9 --h-over-r 0.05 --rmin 0.5 --rmax 30 --life-orbits 0.75
```

The defaults apply: `--marginal anamorphosis`, `--flux-floor` e⁻⁶, tile 2H × 4H,
and 4096-entry radial tables.

## Acceptance gates (fixed before the formal run)

**Measurement harness.** `~/bh_toolchain/mri_tools/`:

- `eval_time_v1.py`, C1 part: C1. The reference handles v2 through the header.
- `char_mode4_ms.py`: D1, S1–S4.
- `char_v2_extra.py`: D2, S2b, S5.
- `char_mode4_img.sh` and `eval_mode4_img.py`: I1–I3.

The image rules, camera, resolution and `--disk-time 37` are those of V1.
Where V1 says "emulation", the emulation here applies the same quantile table
to its blend.

### Code and renderer gates

| Gate | Requirement |
|---|---|
| C1 parity | V1 C1 (a)–(d), unchanged, on the v2 library. |
| C2 sweep | V1 C2, unchanged, on the v2 library. |
| C3 regression | (a) V1.4 F1 float buffer byte-identical to `formal_v14/F1.f32`. <br>(b) M6 byte-identical to the `cbbe5a0` build. <br>(c) **v1 path.** The formal V1 library, rebuilt with `--marginal ln --flux-floor 1e-4`, is byte-identical to `formal_time_v1/lib.bin`. Its C1 collision buffers and PNGs at disk-time 0 and 50 are byte-identical to the V1 formal run's. |
| C4 loader | Each case below exits non-zero, and spin 0.9 is accepted. <br>• the V1 C4 cases, with the time atlas being the v2 library <br>• a v2 sidecar on a texture with H7.y set to 0 <br>• a v1 contract string in the sidecar of the v2 library |

### Data and builder gates

| Gate | Requirement |
|---|---|
| D1 wrap sign | V1 D1, unchanged, on the stored scores: median ≥ 0.9, opposite sign median ≤ 0.2. |
| D2 marginal construction | **(a) Scores.** The source maps are re-read from the sidecar paths and re-ranked independently, with ties averaged via `np.unique`. Every stored exp(g) gives max \|ln stored − Φ⁻¹(midrank)\| ≤ 1e-5. <br>**(b) Table.** The table is recomputed from an independently built Q_src with the builder's (μ, σ), using an `erfc`-based Φ. Max \|ΔQ\| ≤ 1e-5. <br>**(c) Calibration.** An independent probe (seed 999, 4 × 10⁵ points) gives \|Δμ\| ≤ 0.01 and \|σ_ind/σ − 1\| ≤ 0.005. |

### Statistical gates (reference evaluator on the library)

| Gate | Requirement |
|---|---|
| S1 expectation | V1 S1 unchanged: \|ln E[F]\| ≤ 0.005 in each of the 5 bins. |
| S2 one-point sd | V1 S2 unchanged: sd ln F within 3 % of the emulation in every bin. |
| S2b marginal | In each of the 5 bins (4 × 10⁵ points), the T_eff-factor quantiles differ from the pooled source by at most: <br>• 0.03 at q = 1e-3 <br>• 0.01 at 0.01, 0.5, 0.99 and 0.999 <br>Skew ln F lies within 0.2 of the source. <br>**Control:** the v1 (ln-blend) library built from the same maps and floor fails S2b. |
| S3 temporal | V1 S3 unchanged: \|ACF − emulation\| ≤ 0.03 at r = 1.5, 3 and 6 r_s, lags 1–12 snapshots. |
| S4 morphology | V1 S4 unchanged: 7 guards pass on slices t = 0 and 1234.5 M. The hash-zero control fails ≥ 1 guard. |
| S5 range | In every bin, the fraction of samples at the ±6 ln F clamp is ≤ 2 × the source floor fraction. That fraction (cells below e⁻⁶) is recomputed by the harness; it was 3.3e-5 in development. The V1 bound of 1e-5 is replaced, because v2 reproduces the source's floor mass by design. |

### Image gates

The V1 image gates apply unchanged:

| Gate | Requirement |
|---|---|
| I1 edges | Edge fraction ≤ 3 % of the interior. |
| I2 production SSAA | rms ln(U₂/U₄) ≤ 0.045 and \|mean\| ≤ 0.01. |
| I3 Doppler | M9′ of V1.1, unchanged. |

## Independence (openly stated)

**Which data were seen.**

- Every development value below was measured on the library under test, or on
  its exact rebuild. The formal run therefore confirms the values; it does not
  test them independently.
- S2b, S5 and D2 are new and were written after seeing the data.

**How the thresholds were set.**

- **S2b, quantile at 1e-3.** The development maximum is 0.017. The bound is
  0.03, while the v1 control is off by 0.060–0.065.
- **S2b, other quantiles.** The development maximum is 0.004. The bound is
  0.01, while the v1 control is off by up to 0.062 at 0.999.
- **S2b, skew.** The development offset is ≤ 0.11. The bound is 0.2, while the
  control is 0.57 off.
- **D2.** The bounds are about 2 orders above the float32 or sampling level
  for (a) and (b), and about 7 × the observed Δμ for (c).

All other thresholds are carried from V1 without change.

| Gate | Development value (v2 library) |
|---|---|
| C1 | ratio 2.6e-4; absolute 2.4e-4; flipped-sign rms 0.256 |
| C3 (c) | texture, collisions and PNG byte-identical; M6 byte-identical |
| D1 | median 0.962; opposite −0.099 |
| D2 | (a) 5.9e-8 <br>(b) 2.4e-7 <br>(c) Δμ 0.0015, σ ratio 1.3e-4 |
| S1 | max 0.0017 (standard error 0.0007) |
| S2 | +0.2 % to +1.0 % |
| S2b | Quantile differences: 1e-3 ≤ 0.017; 0.01 ≤ 0.004; 0.5 ≤ 0.001; 0.99 ≤ 0.002; 0.999 ≤ 0.003. <br>Skew −1.11 to −1.16 against the source's −1.22. <br>The control fails: 0.999 off by 0.057–0.062, skew −0.63 to −0.65. |
| S3 | max 0.0074 |
| S4 | slices pass; control fails 2 guards |
| S5 | max 2.8e-5 against the bound 6.6e-5 |
| I1 | 2.1 % |
| I2 | rms 0.0237, mean −0.0012 |
| I3 | slope −0.0005, rms 0.0095 |

C2 and C4 were not run in development on v2. They are determinism and
rejection checks with fixed expected outcomes.

## Reported, not gated

**Box ACF over the twelve 1-orbit source windows.**

| Lag (orbit) | 0.02 | 0.04 | 0.06 | 0.10 | 0.16 | 0.24 |
|---|---|---|---|---|---|---|
| Mean | 0.660 | 0.328 | 0.232 | 0.172 | 0.107 | 0.031 |
| Window sd | 0.058 | 0.084 | 0.080 | 0.074 | 0.063 | 0.069 |
| Synthesis at 3 r_s | 0.735 | 0.401 | 0.259 | 0.172 | 0.095 | 0.020 |

The interpolation raises the short-lag correlation, as in V1.

**Other quantities.**

- Ring-mean ln F sd over time is 0.028–0.034. V1 had 0.044–0.052.
- The deep dark tail is slightly short: P(ln F < −3) is 7e-4 against the
  source's 9e-4.
- The local-contrast spread over 0.1 rad arcs is reported. Its coefficient of
  variation is 0.48; the v1 blend gives 0.44.
- Aliasing at SSAA 1 is rms ln(U₁/U₄) = 0.14. SSAA 1 is not admitted.

## Limits (honest)

- **One shear, one resolution.** q = 1.9 content at every radius, at 32/H.
  Multi-q (q(r)) needs the q1.8, q1.7 and q1.6 high-cadence sequences.
- **Two seeds × six orbits.** Window-to-window ACF spread averages down only
  as √12. Coherence beyond one life T = 0.75 orbit is not represented.
- **Per-map contrast is not carried.** The marginal is pooled; see "What is
  traded".
- **No footprint filter.** SSAA ≥ 2 is required.
- **Observer clock.** The profile-8 convention.
- **Thermalized flux.** No scattering atmosphere and no color correction.
