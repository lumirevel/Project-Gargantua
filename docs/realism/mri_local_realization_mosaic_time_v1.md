# MRI Local-Realization Mosaic, Time-Evolving — Contract V1

Status: **contract. The gates below were approved by the user on 2026-12-15,
before the formal run, without change to the draft.**
Physics branch `feat/mri-mosaic-atlas`. Roles follow `06_ai_role_protocol.md`.

Related documents:

- Static mosaic contract: `mri_local_realization_mosaic_v1.md` (atlas mode 3, V1–V1.4).
- Design and prototype: `mri_time_evolving_mosaic_v1_design.md`.

## Purpose

The static mosaic (mode 3) stores one frozen arrangement of shearing-box
flux maps. Each tile comes from a map saved every 0.25 orbit, and those maps
are almost independent in time. Mode 3 therefore cannot say how the disk
surface changes between video frames.

Atlas mode 4 synthesises `ln F(r, φ, t)` per disk hit, at the hit's own
emission time. It uses a library of high-cadence flux sequences. Two
consequences:

- The primary image and a lensed image of the same patch show the patch at
  different emission times.
- Every feature moves with the exact Kerr angular velocity of its radius.

It is **not** a global disk simulation:

- No structure larger than one box is claimed.
- No coherence longer than one placement life is claimed.
- The content dynamics are those of the source box.
- The sidecar keeps `scientificPromotion = false`.

## Source data

- **Run.** `hc_q1.9_s1`: AthenaK relativistic local box at 32 cells per H,
  q = 1.9, ν_z/Ω = 1.341641. It was restarted from the orbit-19 restart file
  of `rel32_q1.9_s1`.
- **Flux maps.** The cooling-flux map of the V1 definition, written every
  0.02 orbit for orbits 19.02–20.00 (50 maps, 128 × 64 cells, 2H × 4H).
- **Storage.** Each map is stored as `F/⟨F⟩`, with `ln` mean removed. The
  per-map contrast is not equalized: sd ln F ranges 0.36–0.73 between maps,
  and that variation is part of the box's time dependence.
- **Provenance.** Carried in the sidecar `sourceProvenance`. Every map path
  and SHA-256 is recorded and checked by the loader.

## Mapping (`local-realization-mosaic-time-v1`)

The builder is `Blackhole/scripts/build_mri_mosaic_time_library.py`. Its
docstring and `reference_ln_f` are the normative definition. In summary:

1. **Radial and azimuthal tile scale.** The V1.4 Kerr relativistic local box
   (`kerr-relativistic-local-box-v1`), with tiles uniform in the stretched
   coordinate s(r). It is bound to one spin.
2. **Placements and windows.**
   - Bands have half overlap in s.
   - Each band has n_φ placements with half overlap in φ.
   - Epochs have life T and half overlap in local box time τ = β(r_c)·t, with
     β = Ω_f/u^t.
   - All windows are sin windows, so Σ w² = 1 at every point and time.
3. **Motion.**
   - A placement is born aligned at its band-centre angular velocity.
   - After birth each row moves with its own BL angular velocity
     Ω(r) = 1/(r^{3/2} + a).
   - Content is read at its Lagrangian label, with the box shear q_b x τ
     removed.
4. **Content.**
   - **Snapshot choice.** Each placement draws a sequence, a start time, an
     azimuthal shift and a radial shift. All come from a 32-bit integer hash
     of (band, epoch, azimuthal index, purpose).
   - **Radial shift.** Content beyond the box edge is read through the
     shearing-periodic boundary: F(x + L_x, y) = F(x, y + q L_x t_n).
     Without this, every placement would share the box's zonal flux profile,
     which carries 34 % of the per-cell variance.
   - **Between snapshots.** Interpolation is shear-compensated and divided by
     √((1−f)² + f² + 2f(1−f)ρ₁). Here ρ₁ is the measured adjacent-snapshot
     correlation.
5. **Normalization (expectation).**
   - `ln F = Σ w_i v_i − Σ ln M(w_i | seq_i, n0_i, f_i)`.
   - ln M is the exact log-expectation of `exp(w v)` over tile position,
     conditioned on the snapshot pair (n0, n0+1) and the fraction f.
   - So E[F] = 1 at every point and time, whatever start times the hash
     picks.
   - The instantaneous ring mean is **not** forced to 1. It fluctuates, as a
     real disk's ring luminosity does. This replaces gate M3 of the static
     contract.
6. **Stored output.** The T_eff factor `x = clamp(exp(ln F / 4), e^{-1.5}, e^{1.5})`.
   The renderer multiplies the thin-disk T_eff by `x`. Redshift, Doppler and
   transfer are unchanged.

**Time convention.**

- The emission time of a record is `t_e [M] = 2√2 · diskFlowTime + ct / r_g`.
- `ct` is the record's coordinate time with the backward-integration sign, so
  it is negative and `t_e < t_obs`.
- The `2√2 · diskFlowTime` observer clock is the profile-8 convention.
- `--disk-time` sets `diskFlowTime`. `--disk-time-sweep` re-evaluates only the
  T_eff lane on the cached transport, frame by frame.

## Renderer selection

- Atlas mode 4 is selected only under profile 7, by a sidecar with
  `contract == "local-realization-mosaic-time-v1"`. There is no
  environment-variable route.
- **Loader checks.** The loader rejects the library unless all of these
  hold:
  - schema 1, model `mri-shearing-box-disk-v1`, width 4096, float4;
  - payload SHA-256 matches;
  - `scientificPromotion` false, `arbitraryNoiseInjected` false;
  - builder name and SHA-256 equal the active builder;
  - every source map is present with its recorded SHA-256;
  - header texel 0 equals (4, nSeq, nSnap) of the sidecar;
  - `mapping.kerrSpin` equals the render spin.
- **Texture.** One float4 texture holds header, radial tables, ln M, wrap
  offsets and snapshot blocks. It is read with `read()`. No mip chain, no
  Params ABI change, no new binding.
- **Contributions.** Each disk hit evaluates 8 placements (2 bands × 2 epochs ×
  2 azimuthal), each with 2 snapshot samples.

**No footprint filter in V1.** Point sampling aliases at SSAA 1. The
production setting is SSAA ≥ 2, verified by gate I2. A footprint filter
(level-dependent ln M) is future work.

## Sidecar schema (`<library>.json`, schemaVersion 1)

| Key | Content |
|---|---|
| `contract` | `local-realization-mosaic-time-v1` |
| `width`, `height`, `format` | 4096, rows, `float4` |
| `rNormMin`, `rNormMax` | radial table range in r_s |
| `atlasSHA256` | payload SHA-256 |
| `scientificPromotion`, `arbitraryNoiseInjected` | false, false |
| `mapping` | contract, kerrSpin, hOverR, tile Lx/Ly in H, tileScale, boxQ, life, snapshot Δτ, ρ₁, normalization, windows, radial content shift, sequence counts, `kerr_local_box_params.py` SHA-256 |
| `statistics` | probe mean F, sd ln F, clamp fraction |
| `sourceProvenance`, `sources` | run description; every map path, SHA-256 and orbit |
| `builder` | name, script SHA-256, full config |

## Library under test

Build command:

```bash
build_mri_mosaic_time_library.py --seq <hc_q1.9_s1>:19.0:20.01 --box-q 1.9 \
  --kerr-spin 0.9 --h-over-r 0.05 --rmin 0.5 --rmax 30 --life-orbits 0.75
```

Defaults: tile 2H × 4H, 4096-entry radial tables, ln M quadrature with 2 points
per texel per axis.

## Acceptance gates (fixed before the formal run)

**Measurement harness.** `~/bh_toolchain/mri_tools/`:

- `check_mode4.py`: C1.
- `char_mode4.py`: D1, D2, S1–S5.
- `char_mode4_img.sh` and `eval_mode4_img.py`: I1–I3.

Image measurement rules are those of V1.1:

- float linear buffers;
- SSAA references as box means;
- 3-pixel eroded interior mask;
- edge mask `|∇ ln I_ref| ≥ 0.5`.

Here `I_ref` is the SSAA-4 buffer, and `U_s` is a mode-4 render at SSAA s.
All renders use a = 0.9, the V1.2 camera, 1920 × 1080, and `--disk-time 37`
unless stated otherwise.

### Code and renderer gates

| Gate | Requirement |
|---|---|
| C1 parity | Two SSAA-1 480×270 debug collision buffers at `--disk-time` 0 and 50. Every disk hit is checked against `reference_ln_f`. <br>(a) Time ratio: max \|ln(T₅₀/T₀) − Δ ref\| ≤ 1e-3. <br>(b) Absolute: on r ∈ [1.3, 8.5] r_s, `ln T − ref/4` minus a per-bin (0.005 r_s) linear trend in r is ≤ 1e-3. <br>(c) Discrimination: the same comparison with the sign of ct flipped has rms ≥ 0.05. <br>(d) Every disk-hit ct < 0. |
| C2 sweep | Frames 0, 50 and 119 of `--disk-time-sweep 0:119:1` are byte-identical PNGs to direct renders at the same `--disk-time` (1280 × 720, `--trace-hdr-direct off`). |
| C3 regression | (a) The V1.4 F1 float buffer (mode 3, v5 atlas) is byte-identical to `formal_v14/F1.f32`. <br>(b) M6: the default profile-7 axisymmetric route is byte-identical to the `cbbe5a0` build. |
| C4 loader | Each of the following exits non-zero: <br>• payload byte flip <br>• builder SHA change (run from a checkout with another builder) <br>• missing source map <br>• wrong contract string <br>• header/sidecar count mismatch <br>• spin 0 and spin 0.95 <br>• `--disk-time-sweep` under profile 7 with a non-time atlas <br>Spin 0.9 is accepted. |

### Data and builder gates

| Gate | Requirement |
|---|---|
| D1 wrap sign | Over all snapshots, the last box column is compared with the first column read through the stored wrap offset. Median correlation ≥ 0.9. With the opposite sign, median ≤ 0.2. |
| D2 ln M | An independent Monte Carlo (seed 999, 4 × 10⁵ random positions) at snapshots {0, 12, 24, 36, 48} and every (f, w) node agrees with the table: max \|Δ ln M\| ≤ 5e-3. The Monte Carlo standard error at w = 1 is about 1e-3. |

### Statistical gates (reference evaluator on the library)

"Emulation" is an independent simulation of the epoch-window structure. It
uses independent random placements per epoch, no hash and no spatial windows,
and the same content reader and ln M. It defines what the synthesis should
reproduce.

| Gate | Requirement |
|---|---|
| S1 expectation | In 5 radial bins from 1.05 r_ISCO to 20 r_s, 4 × 10⁵ random (r, φ, t) each: \|ln E[F]\| ≤ 0.005. |
| S2 one-point | sd ln F in every bin is within 3 % of the emulation sd ln F. |
| S3 temporal | Comoving ACF at r = 1.5, 3 and 6 r_s, at lags of 1, 2, 3, 5, 8 and 12 snapshots (0.02–0.24 orbit). <br>• 160 origins, with the epoch phase spread by a golden-ratio fraction. <br>• \|ACF − emulation\| ≤ 0.03 at every radius and lag. |
| S4 morphology | The 7 high-order periodicity guards of `mri_morphology_metrics.py` pass on `ln F` slices at t = 0 and t = 1234.5 M (4096 × 1536, r 0.5–30 r_s, V1.4 per-row mapping). The negative control (every hash value 0) fails ≥ 1 guard. |
| S5 range | Over the S1 samples, the fraction of points where the ±6 ln F clamp or the e^{±1.5} T_eff clamp is active is ≤ 1e-5. |

### Image gates

| Gate | Requirement |
|---|---|
| I1 edges | Edge fraction ≤ 3 % of the interior. |
| I2 production SSAA | Full interior: rms ln(U₂/U₄) ≤ 0.045 and \|mean\| ≤ 0.01. These are the V1.1 M7c thresholds, carried unchanged. |
| I3 Doppler | M9′ of V1.1 on the SSAA-1 debug collisions and U₁, with unchanged definition and thresholds. |

## Independence (openly stated)

**Which data were seen.**

- All gate quantities were measured during development on libraries built
  from the same 50 maps, so the formal run confirms rather than independently
  tests them.
- S1–S5, D1 and D2 were measured on the per-snapshot ln M library (the one
  under test).
- C1 was measured on both libraries.
- I1–I3 were measured on the earlier v0 library, which used one pooled ln M
  table.

**How the thresholds were set.**

- I2, I3 and the image measurement rules are carried from V1.1 unchanged.
- C1 and D2 are precision bounds: about 8 × and 3 × the observed float32 or
  Monte Carlo level.
- S1–S3 and D1 were written after seeing the data.

**Development findings.**

- The pooled ln M table of v0 gave a 5-σ E[F] bias of −0.006. This led to
  the per-snapshot table.
- The first ACF harness used origins locked to one epoch phase, and S3 now
  requires phase spreading.

Neither is a gate relaxation: the gates are new.

| Gate | Development value |
|---|---|
| C1 | ratio 1.3e-4; absolute 9.4e-5; flipped-sign rms 0.26 |
| D1 | median 0.96; opposite −0.07 |
| D2 | 1.6e-3 |
| S1 | max 0.0011 (standard error 0.0008) |
| S2 | 0.519 vs 0.518 |
| S3 | max 0.009 (standard error ≤ 0.007) |
| S4 | slices pass; control fails 1 guard (globalDominantHighModeFraction 0.118 > 0.08) |
| S5 | 0 |
| I1 | 1.2 % (v0) |
| I2 | rms 0.024 (v0) |
| I3 | slope −0.0003, rms 0.0094 (v0) |
| C2, C3 | byte-identical |

## Reported, not gated

**Box versus synthesis ACF.** Linear interpolation between snapshots raises
short-lag correlation above the box value:

| Lag (orbits) | 0.02 | 0.04 | 0.06 | 0.10 | 0.16 | 0.24 |
|---|---|---|---|---|---|---|
| Box | 0.75 | 0.53 | 0.47 | 0.40 | 0.27 | 0.16 |
| Synthesis | 0.83 | 0.66 | 0.60 | 0.46 | 0.29 | 0.13 |

The box row is shear-compensated. The synthesis row includes the epoch window
factor. The difference is a property of the interpolation and is not
corrected.

**Other quantities.**

- **Ring-mean ln F.** Its sd over time is 0.044–0.052 at r = 1.5–6 r_s. The
  box-mean ln F of a single box has sd 0.071.
- **Frame brightness.** Frame-mean luminance of the 720p sweep has sd 0.58 %.
- **Aliasing at SSAA 1.** rms ln(U₁/U₄) = 0.10. SSAA 1 is not admitted.

## Debug outputs

- The collision buffer carries ct, r, φ and T per hit. C1 uses it to recompute
  every hit's factor on the CPU.
- The sweep writes one PNG per frame with exposure and physics sidecars.

## Limits (honest)

- **One sequence.** All placements share one 1-orbit, 32/H sequence of 50
  maps.
  - Content repeats across the disk.
  - The life T = 0.75 orbit is bounded by the sequence span.
  - Production needs several seeds with ≥ 2 orbits each
    (`CODEX_GPU_PROMPT_REL32.md` plus a high-cadence restart).
- **Resolution and shear.** The library is 32/H at q = 1.9, while the static
  tiles are 64/H at q = 1.5. Small-scale decorrelation may be faster at
  64/H. Placements carry q = 1.9 content at every radius.
- **No footprint filter.** SSAA ≥ 2 is required.
- **Longer coherence.** Nothing longer than one life is represented. The box
  data show power at 1 cycle per orbit that the synthesis does not reproduce
  beyond T.
- **Observer clock.** The 2√2 · diskFlowTime convention is inherited from
  profile 8.
- **Thermalized flux.** As in V1: no scattering atmosphere, no color
  correction.
