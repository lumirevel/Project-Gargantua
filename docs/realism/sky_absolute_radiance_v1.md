# Sky Absolute Radiance V1 (DRAFT, prototype measured, not validated)

Status: draft contract. The prototype on `physics/sky-absolute-radiance`
is measured (section 4); the gates in section 5 are proposed and must be
approved and frozen before any formal run. Nothing here is validated yet.

Decision (user, 2026-12-16): background-sky option (a). The sky gets an
absolute radiance scale in the same SI units as the disk, and the
display-domain division by exposure goes away.

## 1. Problem

Before this change, escaping rays store only their direction (deferred sky,
`w <= -2.5`). The compose sky is authored in a display-like domain:
`comp_background_linear` returns `starfield_display / exposure`, and shading
multiplies by exposure again. So the sky's on-screen brightness ignores
exposure, and it has no physical relation to the disk
(`physics_interpreter_boundary_v1.md`, ALLOWED_MIXED). That is a physics
defect hidden by an interpreter choice.

## 2. Model

- The traced linear frame is SI: Y is luminance-weighted radiance in
  W m^-2 sr^-1, and 683 Y is luminance in cd/m^2 (`helpers.metalh`,
  spectral integration comment).
- Source: Hipparcos (VizieR I/239), sky-star-catalog-v1. Each star has
  F = 10^(-0.4 V) relative to V = 0, and a colour normalised to Y = 1.
- Anchor: a V = 0 star gives an illuminance of 2.54e-6 lx, so its
  Y-weighted irradiance is K = 2.54e-6 / 683.002 = 3.719e-9 W m^-2.
- Pixel radiance: the existing flux-conserving catalog splat (Gaussian
  PSF, sigma 0.6 output px, lensing magnification from the footprint
  Jacobian) returns the irradiance one output pixel collects. Dividing by
  the output pixel solid angle gives the pixel-mean radiance:
  `Y_pix = K * sum(F * mu * psf) / Omega_pix`.
- No exposure term and no presentation gain: the camera exposes the sky
  exactly as it exposes the disk.
- Only catalog stars. The procedural starfield and nebula band have no
  physical scale and are not drawn in this mode.

## 3. Implementation (prototype)

- `--background sky-absolute` (alias `stars-absolute`) sets `backgroundMode`
  to 2. This is a new value of an existing field, so there is no ABI
  change.
- `--sky-catalog` is required. `--sky-catalog-gain`, `--bg-star-strength`
  and `--bg-nebula-strength` are rejected, because they are display-domain
  controls.
- Metal:
  - `comp_skycat_flux_v1` is the old catalog splat with the gain passed
    in.
  - `comp_skycat_display_v1` keeps the display mode, byte-identical.
  - `comp_sky_absolute_radiance_v1` is the new mode-2 path. It uses the
    constant K and divides by `Omega_pix`.
  - Both deferred-sky entry points (`comp_background_linear` and its
    footprint variant) dispatch mode 2 before any exposure term.
- Measurement tool: `validation/sky/measure_star_flux.py`.
  - Input: one `--look none --presentation-mode scientific` frame at a
    fixed exposure.
  - It linearises the PNG and reads the escape directions from
    `--hdr-out`. Those rows are bottom-up.
  - It finds isolated, unclipped star blobs and matches each to its
    catalog star by direction.
  - It measures the magnification from the direction field.
  - It reports measured `sum(Y) * Omega_pix` divided by `K * F * mu`.

## 4. Prototype measurements (characterization, 2026-12-16)

Scene: W13 hero at 1920x1080, downsample 1, fov 50.2 deg (94 arcsec/px),
linear32 route. Built with Metal toolchain 32023.925; hero-golden-quick
passes with that compiler.

| Check | Result |
|---|---|
| Flux anchor, E = 120 | 33 matched stars, V 1.06..5.98, mu 0.20..4.98. Ratio median 0.991, p10 0.979, p90 1.002, range 0.945..1.013 |
| Flux anchor, E = 30 | 5 stars, median 0.993, the same stars as at E = 120 to within 1% |
| Exposure behaviour | The sky now scales with exposure like the disk (same ratio at E = 30 and 120) |
| Shipped hero look (auto exposure 5.47e-9, hdr-rich-bloom) | PNG and f32 byte-identical to `--background off` |
| Display mode `--background stars` | PNG byte-identical to the pre-change binary |
| Compose ownership gate | PASS |

The ratio sits about 1% low. That is consistent with the 3-sigma PSF
truncation (1.1% of the flux lies outside 3 sigma) and with 8-bit
quantisation of the wings.

Visual consequence: at the disk's exposure the brightest star in frame
renders about 15 stops below one display code value. A physically exposed
hero frame has a black sky. Showing the stars needs about 15 more stops of
exposure, and the disk then clips completely. That is the real-camera
result.

## 5. Proposed gates (to freeze before the formal run)

- **S1 flux anchor.** On the W13 frame at E = 120:
  - at least 20 matched stars (blend < 5%, separation < 1.5 px,
    0.2 < mu < 5, unclipped);
  - median ratio in [0.97, 1.03];
  - p10 and p90 within [0.95, 1.05].
- **S2 exposure proportionality.** For stars matched at both E and 4E, the
  per-star ratios agree within 2%.
- **S3 resolution invariance.** At 960 and 1920 widths, the median ratio
  agrees within 3%.
- **S4 display mode unchanged.** `--background stars` and `off` are
  byte-identical to the pre-change binary (hero frame).
- **S6 observer shift.**
  - With `--observer-frame static`, every recorded sky g equals
    1/sqrt(-g_tt) at the camera event to within 1e-5 relative.
  - Every sky pixel records a g on the routes in scope.
  - S1 holds for the static, ZAMO and circular-prograde frames, with the
    prediction K * F * mu * Y_bb(gT)/Y_bb(T).
- **S5 ownership.** The compose ownership gate passes. The mode-2 path
  reads no interpreter field except the pixel angular size (geometry
  carried in `cameraGlareParams.x`).

## 6. Open items before a formal run

1. **Observer-frame shift: done** (section 7). The camera sits at
   r = 52.05 M (26.02 rs), not 26 M, so the static blueshift is
   g = 1.0198, not 1.04.
2. **Ownership table.** In mode 2 the catalog fields (`skyCatalogLayout`,
   `skyCatalogAddress`, `skyCatalogStarColorOffset`) are physical source
   data. Reclassify them; `skyCatalogGain` stays an interpreter field for
   mode 1 only.
3. **V vs photopic Y.** Johnson V is not the CIE photopic band. The
   conversion is colour-dependent, roughly ±10% for very red or blue
   stars. Either document a tolerance or apply a B-V correction.
4. **Missing diffuse light.** Stars fainter than the Hipparcos limit, the
   unresolved Milky Way and zodiacal light are not drawn. Their luminance
   is around 1e-4 to 1e-3 cd/m^2, far below any disk-driven exposure. Name
   this as a known gap.
5. **Look decision (user, Aesthetic Director).** The physically exposed
   hero has a black sky. Any visible-star look, such as a labelled
   dual-exposure composite, is an interpreter choice. It must never feed
   back into physics.

## 7. Observer frequency shift (implemented, measured 2026-12-16)

Model: photons from a star reach the observer with g = E_obs/E_inf.
- Kerr: escaped rays already carry q_t/(q.u_obs) = E_inf/E_obs in
  `direct_world.w` (terminal schema v2), so g = 1/q_t.
- Schwarzschild: escaped rays now store the same quantity,
  sqrt(1 - rs/r0)/observerEnergyScale, because they are launched at unit
  static-observer frequency.

A blackbody keeps I_nu/nu^3 invariant, so each star is observed as a
blackbody at g*T. Its apparent solid angle, aberration included, is
already in the lensing magnification mu. The star's Y therefore scales by
Y_bb(gT)/Y_bb(T), and its colour becomes that of gT, computed with the
repository CIE table in 5 nm steps.

The cell-mean (unresolved) part of the splat has no per-star
temperatures. It is used only where one pixel covers more than a catalog
cell, and it scales by the same factor at T = 5800 K.

Carrier: in mode 2 the deferred-sky texel is `w = -(3 + g)`. Modes 0 and
1 still write `w = -3`, so their linear frames are byte-identical.
`w = -3` in mode 2 means no shift was recorded, and the sky then uses
g = 1.

Measurements (W13 hero frame, E = 120, 1920x1080):

| Observer | Recorded g on sky | Stars | Y shift per star | Flux ratio with shift | Ratio if shift ignored |
|---|---|---|---|---|---|
| static (`--observer-frame static`) | 1.019784 everywhere; analytic 1/sqrt(-g_tt) = 1.0197845 | 33 | 1.043..1.161 | median 0.987 (p10 0.981, p90 0.999) | median 1.086 |
| ZAMO (default for Kerr) | median 1.019758, p1..p99 1.01949..1.02008; 1/alpha = 1.019784 | 34 | similar | median 0.991 (0.977..1.000) | |
| circular-prograde (`--camZ 0`) | 0.952..1.075 (p1..p99) | 29 | 0.735..1.368 | median 0.989 (0.979..1.000) | median 1.008, p10..p90 0.875..1.305 |

- 100% of sky pixels record a g on these routes.
- `--background stars` (PNG and linear frame) and `--background off` stay
  byte-identical to the pre-change binary.

| static Schwarzschild (`thin-disk-visible-reference --metric schwarzschild`, r = 22.02 rs) | 1.023512 everywhere; analytic 1/sqrt(1 - rs/r) = 1.0235123 | 38 | | median 0.991 (p10 0.981, p90 1.009) | |

- 100% of sky pixels record a g on all four routes. The Schwarzschild
  escape store covers the Hamiltonian surface path, the volume path and
  the Binet fast path. The first measurement found only 0.05% recorded,
  because the Binet path was missing it.
- hero-golden-quick passes.

Remaining gaps and side effects:
- Ray-bundle and Kerr-Schild volume routes are untested with mode 2. Their
  escaped `direct_world.w` must carry q_t, or mode 2 falls back to g = 1.
  S6's "every sky pixel records g" check catches that.
- Collision dumps of Schwarzschild misses now carry E_inf/E_obs in
  `direct_world.w`, where they used to carry 0, matching the Kerr schema.
  Debug analysis 56 (impact parameter) therefore shows a value on
  Schwarzschild sky pixels. No beauty or linear output changes.
