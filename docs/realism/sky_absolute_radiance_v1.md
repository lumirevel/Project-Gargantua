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
- **S5 ownership.** The compose ownership gate passes. The mode-2 path
  reads no interpreter field except the pixel angular size (geometry
  carried in `cameraGlareParams.x`).

## 6. Open items before a formal run

1. **Observer-frame shift (physics, required).** The deferred sky ignores
   the observer's frame.
   - A static observer at r = 26 M sees starlight blueshifted by
     g = (1 - 2M/r)^-1/2, about 1.04.
   - Radiance scales as g^4 (about +17% luminance), and colours shift.
   - A moving observer adds direction-dependent aberration and Doppler
     shift.
   - The disk already carries the observer g. The sky must too, either as
     g stored per escaping ray or as an analytic observer factor.
   - S1 does not catch this, because its prediction uses the same
     assumption.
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
