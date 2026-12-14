# MRI Local-Realization Mosaic — Contract V1

Status: contract, physics branch `feat/mri-mosaic-atlas`.
Owner roles follow `06_ai_role_protocol.md`.

## Purpose

`mri-shearing-box-disk-v1` (profile 7) has so far mapped only axisymmetric
local moments of a shearing box onto the disk (`axisymmetric-local-moments-v1`).
In that mapping the disk surface has no MRI morphology. This contract adds a
second, explicitly labelled mapping. It places independent local realizations
of the box surface-brightness field on the disk, so the image carries the
filament scale, anisotropy and one-point contrast that the simulation actually
produced.

It is **not** a global disk simulation:

- No structure larger than one box is claimed.
- The tile arrangement is not a time-evolved flow.
- The sidecar keeps `scientificPromotion = false`.

## Source data

- **Simulation.** A stratified, vertically gravitating shearing box with net
  toroidal field (β = 100) and beta cooling `t_cool = 1/Ω`. The reference
  runs use AthenaK `c5a0d7f9` with the `strat_cool` user problem at 64 cells
  per H, a 2H×4H×8H box and Alfvén limiter `va_max = 10 c_s`. Provenance is
  carried verbatim in the sidecar `sourceProvenance`.
- **Surface flux.** For every snapshot the cooling flux of the upper half
  column is
  `F(x,y) = Σ_{z>0} max(e − ρ T0/(γ−1), 0) / t_cool · dz`.
  This is the energy the cooling term removes, which is the flux leaving
  the surface in the optically thick, locally thermalized limit.
- **Saturation.** Only snapshots inside a declared saturated orbit window
  are used: 64/H boxes from orbit 8.5 onward. Each snapshot gives one tile,
  stored as `ln(F/⟨F⟩)` with zero mean.

## Mapping (`local-realization-mosaic-v1`)

1. **Coordinates.** The disk atlas lives in `(u = ln r, φ)`. A box of
   `Lx × Ly` scale heights covers `Δu = Lx·h` and `Δφ = Ly·h`, where
   `h = H/r` is held constant (`hPower = 0`).
2. **Overlap.** Tiles overlap by half in both directions with sin windows, so
   `Σ w² = 1` at every point. Independent tiles therefore preserve the
   one-point variance of `ln F`.
3. **Randomization.** Each tile draws a random saturated snapshot and a random
   periodic azimuthal shift. Each radial row gets a random φ offset. The seed
   is recorded.
4. **Normalization.** `F` is renormalized so each ring has mean 1, so the
   analytic radial flux profile of the renderer is unchanged.
5. **Stored channel.** The stored value is the effective-temperature factor
   `x = F^{1/4}` in channel 0, with channels 1–3 = (0, 0, 1). The renderer
   multiplies the local emitted temperature by `x`. Redshift, Doppler and
   transfer are unchanged.

## Renderer selection

- Atlas mode 3 is selected only by a sidecar with
  `contract == "local-realization-mosaic-v1"` under profile 7. There is no
  environment-variable route.
- Mode 3 forbids an atlas stack. Temporal playback of a mosaic is out of scope
  for V1.
- The mode-3 source is `clamp(x, e^{-1.5}, e^{1.5})`. The builder must
  produce `x` inside that range, so the clamp never activates.

### Footprint filtering

The mosaic carries structure down to the box grid scale. One sample per pixel
aliases it. Mode 3 therefore prefilters the atlas over the pixel footprint:

- **Mip chain.** The atlas texture gets a 2×2 box-filtered mip chain, built
  once on the CPU at setup. It is periodic in φ and clamped in r.
- **Ray cone.** At the hit, the footprint width is
  `w = (|planeX|/d) · |Δt_coord|`. It is projected onto the disk plane:
  - major axis `w/μ` along the in-plane photon direction,
  - minor axis `w` across it,
  - `μ = max(|n_z|, 0.02)`.
- **Sampling.** The two axes become texture gradients for trilinear 16×
  anisotropic sampling.
- **Known approximation.** Lensing magnification of the footprint is ignored,
  and coordinate time stands in for affine path length.

This is a pixel-integral estimate of the same field, not a change to the
field. It must converge to the unfiltered supersampled image.

## Sidecar schema (`<atlas>.json`, schemaVersion 1)

**Required fields:**

- Identity: `contract`, `schemaVersion = 1`, `model = "mri-shearing-box-disk-v1"`.
- Layout: `width`, `height`, `format = "float4"`,
  `channels = ["teffFactor","zero","zero","one"]`.
- Radial range: `rNormMin`, `rNormMax`, `rNormWarp = 1`.
- Payload: `atlasSHA256`.
- Labels: `scientificPromotion = false`, `arbitraryNoiseInjected = false`,
  `scientificLabel`.
- Content: `mapping`, `statistics`, `guards`, `sourceProvenance`.
- Sources: `sources[]`, each with path, sha256 and orbit.
- Builder: `name = "build_mri_mosaic_atlas.py"`, `scriptSHA256`, `config`.

**The loader rejects the atlas unless all of these hold:**

- the payload hash matches;
- the builder hash equals the active `Blackhole/scripts/build_mri_mosaic_atlas.py`;
- `guards.metricsScriptSHA256` equals the active `scripts/mri_morphology_metrics.py`;
- `guards.pass` is true and `guards.mosaicFailures` is empty;
- `guards.negativeControlFailures` is non-empty;
- every source file exists with its recorded hash;
- there are at least 8 source tiles.

## Acceptance gates (fixed before the formal run)

| Gate | Requirement |
|---|---|
| M1 guards | All 7 high-order periodicity guards of `mri_morphology_metrics.py` pass on the built `ln F` map with mapping keys (r0, hOverR, hPower, lxH, lyH). |
| M2 control | A single-tile, unshifted, unoffset mosaic fails at least one guard. |
| M3 ring flux | `max_r abs(mean_φ x⁴ − 1) ≤ 1e-4` on the stored float32 atlas. |
| M4 range | `x` lies inside `[e^{-1.5}, e^{1.5}]`, so the clamp never activates. |
| M5 provenance | The loader rejects each of: atlas byte flip, builder hash change, missing source, guards.pass false, wrong contract string. |
| M6 regression | Profile-7 renders with the axisymmetric atlas are byte-identical before and after this change. |
| M7 convergence | At 1920×1080, fixed exposure, on interior disk pixels: <br>• rms `ln(I_SSAA1,filtered / I_SSAA4,filtered)` ≤ 0.045 <br>• rms `ln(I_SSAA4,filtered / I_SSAA4,unfiltered)` ≤ 0.015 <br>• mean bias magnitude ≤ 0.01 |
| M8 aliasing | Interior rms `ln(I_SSAA1 / I_SSAA4)` with filtering is at most 0.75× the value without filtering. |
| M9 Doppler | On the debug collision buffer, mean disk brightness increases monotonically across g-factor deciles. |

M7 and M8 use the prototype numbers only as a sanity reference:

| Measurement (prototype) | rms |
|---|---|
| filtered SSAA 1 vs unfiltered SSAA 4 | 0.035 |
| unfiltered SSAA 1 vs unfiltered SSAA 4 | 0.058 |
| filtered SSAA 4 vs unfiltered SSAA 4 | 0.0057 |

## Gate amendment V1.1 (approved by the user on 2026-12-12, before formal run 2)

Formal run 1 failed M7a and M9 (see `mri_local_realization_mosaic_v1_result.md`).
The diagnosis showed both gates were mis-specified, not that the field or
Doppler path is wrong. V1.1 replaces M7a, M8 and M9 as below and adds M7c.
All other gates and every threshold value carried over from V1 are unchanged.

**Openly stated limitation.** The edge threshold (0.5) and the M9 tolerances
were chosen after characterizing the formal-run-1 data. The deterministic
renderer reproduces that data exactly, so run 2 is a confirmation of the
pipeline, not an independent test. M7c is the new, untuned requirement.

### Measurement rules

- All image gates are measured on the float linear buffer
  (`--linear32-intermediate --hdr-out`), never on 8-bit display PNGs.
- SSAA references are a 4×4 (or 2×2) box mean of the full-resolution
  buffer, i.e. the linear pixel integral of contract 18.
- **Interior mask.** Pixels where both images are positive and the
  reference exceeds 1e-2 of its maximum, eroded by 3 pixels.
- **Edge mask E.** Interior pixels where `|∇ ln I_ref|` ≥ 0.5 per pixel
  (central differences). `I_ref` is the filtered SSAA-4 buffer.
  - E marks geometric edges: occlusion boundaries, the inner edge and the
    photon ring. The footprint filter cannot act on these.
  - E must be at most 3 % of the interior mask, or the gate fails.

### Amended gates

| Gate | Requirement |
|---|---|
| M7a′ | On interior \ E: rms ln(F1/F4) ≤ 0.045 and abs(mean) ≤ 0.01. |
| M7b′ | Unchanged definition (rms ln(F4/U4) ≤ 0.015, abs(mean) ≤ 0.01), on the float buffers over the full interior. |
| M7c (new) | Production setting is SSAA 2 with filtering. On the full interior, edges included: rms ln(F2/F4) ≤ 0.045 and abs(mean) ≤ 0.01. |
| M8′ | On interior \ E: rms ln(F1/F4) ≤ 0.75 × rms ln(U1/U4). |
| M9′ | See below. |

Notation: `F_s` = filtered render at SSAA s; `U_s` = the same with the mip
chain disabled (a measurement-only build).

### M9′: Doppler consistency with intrinsic emission controlled

Inputs are the SSAA-1 debug collision buffer and the float buffer of the
same frame. For every disk-hit pixel, an independent CPU model predicts the
luminance:

```
P = Y_bb(f_col · T · g) · f_col^-4 · (0.5 + 0.75 μ)
```

- `T` and `g` are taken from the record.
- `μ` is the record's encoded limb cosine.
- `Y_bb` is the Planck spectrum weighted by the CIE ȳ multi-lobe fit
  over 380–750 nm.

Requirements:

1. The least-squares slope of `ln(I/P)` against `ln g` is at most
   0.05 × `s_pred` in magnitude. `s_pred` is the slope of
   `ln(P / P_noDoppler)` against `ln g`.
2. rms of `ln(I/P)` about its mean is ≤ 0.03.
3. Sensitivity check: the same slope computed with `P_noDoppler`
   (g = 1 in P) is ≥ 0.8 × `s_pred`.

## Kerr extension V1.2 (approved by the user on 2026-12-12, before the Kerr formal run)

The mosaic and footprint filter need no code change for `--metric kerr`.
Both Kerr surface-hit routes commit through the same `trace_store_surface_hit`:

- **Atlas coordinates.** The atlas is addressed in Boyer–Lindquist
  coordinates: `dxy = r_BL · M`, and `φ` is the BL azimuth wrapped to
  [0, 2π).
- **Footprint length.** The ray-cone length is the BL coordinate time from
  the observer event.

V1.2 states this mapping and adds Kerr gates. No earlier gate or threshold
changes.

### Gates

| Gate | Requirement |
|---|---|
| K1 | All V1.1 image gates (edge fraction, M7a′, M7b′, M7c, M8′, M9′) at spin a = 0.9, with the formal-run camera and the V1.1 thresholds and measurement rules. M9′ uses the Kerr record's g, T and encoded μ in the same CPU model. |
| K2 radial coverage | At a = 0.998, the smallest disk-hit `r_BL / r_s` is at least the atlas `rNormMin`, so no clamped atlas rows are sampled. Atlases intended for Kerr therefore use `rNormMin ≤ r_ISCO(a)/r_s`. |

### Independence

The M9′ tolerances and the edge threshold were characterized on
Schwarzschild data only. The Kerr run is the first measurement of these gates
on Kerr frames.

## T_eff backbones V1.3

Mode 3 applies the footprint-filtered mosaic factor **once**, for every thin
T_eff backbone:

1. **`grmhd-hybrid` (default profile-7 pipeline route).**
   - Radial shape: Kerr Page–Thorne `f(r, a)` for the actual spin.
   - Normalization: `T_eff(r0) = T0`, a calibration. The absolute level does
     not follow M, Ṁ or spin.
2. **Physically normalized Page–Thorne (`--teff-model parametric` → `thin_teff`).**
   - The absolute flux comes from `--bh-mass`, `--disk-mdot-edd` and η.
   - Ṁ = ṁ_Edd · L_Edd / (η c²), with κ_es = 0.04 m² kg⁻¹.
   - η is a fixed definition parameter (default 0.1), not the spin-dependent
     efficiency.

Mode 3 never supplies atlas kinematics, and never supplies a second,
unfiltered temperature scale (`tempScale`).

**Verification** (after implementation; not pre-registered gates):

- **Regression.** These routes are byte-identical to their outputs before
  V1.3:
  - default axisymmetric profile-7 (`cbbe5a0`),
  - Kerr a = 0.9 mosaic on the grmhd-hybrid route.
- **Same residual field.** On both backbones the mosaic residual field
  (ln T minus its radial median) is the same: correlation 0.9995 at
  640×360, a = 0.9.
- **Absolute level.** Against an independent Page–Thorne implementation, at
  M = 1e9 M☉ and ṁ_Edd = 0.1:
  - median T/T_PT is 0.986 at a = 0 and 0.985 at a = 0.9. This equals the
    mosaic's median factor.
  - T(4.8 r_s) is 33,783 K at a = 0 and 47,175 K at a = 0.9. The ratio is
    1.396; Page–Thorne predicts 1.402 after the median-factor correction.

**Not run.** The V1.1/V1.2 image gates were not run on the physically
normalized route.

## Kerr tile scale and texel filter V1.4 (requested by the user on 2026-12-14, written before the V1.4 formal run)

V1.4 adds two optional builder mappings. Atlases built without them are
unchanged: the point-sampled Newtonian builder still reproduces
`mosaic64_v3.bin` byte for byte.

### Kerr tile scale (`--kerr-spin A`, `mapping.tileScale = kerr-relativistic-local-box-v1`)

The tile extents follow the comoving local box of a prograde circular
orbit. The derivation and the AthenaK verification are in
`mri_relativistic_local_box_v1_design.md`.

- **Thickness.** H = c_s/ν_z per proper time, with ν_z/Ω_f = √(2q − 2).
- **Radial extent.** The tile spans proper radial length 2H, so
  dr_BL = 2H·√Δ/r.
- **Azimuthal extent.** The tile spans 4H in the comoving frame. In the ZAMO
  frame that is 4H/γ, so dφ = 4H·r/(γ·√A).
- **Inside the ISCO**, all factors are held at their ISCO values. This
  continues the texture; it is not a plunging-region model.
- **Layout.** Tiles are uniform in s(r) = ∫ du/du_tile. Each tile row takes its
  azimuthal tile count from its centre radius.
- **Guards.** The periodicity guards use the per-row tile coordinate and the
  per-row predicted box mode. The negative control is evaluated with the same
  per-row mapping.
- **Spin binding.** The sidecar stores `mapping.kerrSpin`. The loader refuses a
  render whose spin (0 for Schwarzschild) differs from it by more than 1e-6.

**Model choices.** These are stated here because they are not derived.

1. **Sound speed.** c_s = (H/r)_N · r^(-1/2), i.e. the Newtonian h/r
   parameter is kept as the sound-speed law. A radiation-pressure-dominated
   inner disk would have nearly constant H instead. That would be a
   different V-number.
2. **Box dynamics.** The tiles are still the q = 1.5 boxes. V1.4 rescales
   their geometry only. It does not use q-dependent box dynamics.
   - Basis for this choice: a 32/H q = 1.9 test box changed α by ×1.6.
   - The normalized texture statistics stayed within single-seed noise of
     q = 1.5: sd ln F 0.524 vs 0.517, and ACF lengths within 0.03 H.
   - That test is one seed per q and is not a formal result.

### Texel filter (`--texel-filter area`, `mapping.texelFilter = area-mean-F-v1`)

A V1 atlas texel is a bilinear point sample of ln F at the texel centre.

- **The problem.** Near the ISCO one texel covers up to ~45 × 4 tile cells,
  so the point sample aliases the field.
- **Size of the effect.** Measured on 12 tiles, the texel-scale sd ln F is
  0.47 for a point sample and 0.22–0.32 for the true texel average.
- **The area mapping.** Each tile contribution is ln of the exact area mean
  of the cell-constant F over the texel footprint in tile cells.
  - Computation: summed-area tables, periodic in azimuth, edge-clamped in
    radius.
  - The footprint has a floor of one cell, which gives linear interpolation
    of F.
- **Unchanged.** The sin-window sum in ln F, the ring-flux normalization and
  the stored channel are unchanged.

### Gates (V1.4)

No V1–V1.2 threshold changes. The atlas under test is
`mosaic64_v5_kerr09_area.bin`, built with `--kerr-spin 0.9
--texel-filter area` from the same 187 tiles and seed 7.

| Gate | Requirement |
|---|---|
| R1 mapping | `~/bh_toolchain/mri_tools/check_tile_scale.py` recomputes the radial factor, the azimuthal factor and ν_z/Ω_f from the Kerr metric components by finite differences, with no shared closed form. Max relative error ≤ 1e-5 at a ∈ {0, 0.5, 0.9, 0.998} and r/r_ISCO ∈ {1.1, 1.5, 2, 4, 8}. |
| R2 texel filter | The builder recomputes 216 texels (9 rows × 24 columns) by explicit cell-overlap integration over the logged tile placements. Max abs error in ln ≤ 1e-9. |
| R3 spin binding | The v5 atlas is refused at spin 0 and at spin 0.95, and accepted at 0.9. |
| R4 point regression | With `--texel-filter point`, the builder reproduces `mosaic64_v3.bin` (Newtonian) and `mosaic64_v4_kerr09.bin` (Kerr a = 0.9) byte for byte. |
| M1–M4 | Builder gates on v5, with the per-row guard mapping. M2 uses the corrected per-row control evaluation. |
| M6 | The default profile-7 route is byte-identical to `cbbe5a0`. |
| K1 | All V1.1 image gates at a = 0.9 on v5, with the V1.2 camera, measurement rules and thresholds: edge fraction, M7a′, M7b′, M7c, M8′ and M9′. |

K2 does not apply, because R3 binds v5 to a = 0.9. Its rNormMin 0.5 r_s is
below r_ISCO(0.9) = 1.16 r_s.

**Independence.**

- R1 was run once while this section was drafted (max error 5.4e-7). It
  is a deterministic code check.
- R2 and R4 were run on reduced or earlier builds during development.
- The K1 image gates have not been measured on any V1.4 atlas before the
  formal run.

**Reported, not gated.** The per-radius sd ln T of the a = 0.9 render, for
v3, v4 and v5.

## Debug outputs

The existing collision buffer, hit mask, g-factor and raw-radiance outputs
apply unchanged. The builder writes the guard metrics of both the mosaic and
the negative control into the sidecar.

## Limits (honest)

- **Tile reuse.** One 64/H box gives 31 tiles reused ~4,300 times. More boxes
  (seeds 2–4) reduce reuse; they do not change the contract.
- **Scale height.** `h = H/r` is a constant parameter, not the renderer's own
  disk thickness profile. Under V1.4 it sets the sound-speed law c_s = h·v_K, and H follows from ν_z.
- **No time evolution.** There is no Keplerian advection or time evolution of
  the mosaic.
- **Footprint estimate.** The footprint ignores lensing magnification. At
  strongly lensed arcs the filter can under-blur, and SSAA remains the
  reference there.
- **Thermalized flux.** Cooling flux is assumed fully thermalized. There is no
  scattering atmosphere or color correction.
