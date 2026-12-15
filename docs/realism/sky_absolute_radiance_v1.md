# Sky Absolute Radiance V1 (formal run PASSED 2026-12-16)

Status: draft contract.
- Implemented and characterized: the model (sections 2-4), the observer
  shift (section 7) and ownership (section 8).
- Gates: section 5 is frozen, approved by the user on 2026-12-16 before
  the formal run, with S3 as strengthened and S2 as drafted.
- Documented systematics: V vs Y (section 9) and diffuse light
  (section 10).
- Validated: the formal run (section 11) passes every frozen gate. Its scope is the W13 Kerr hero routes (ZAMO, static, circular-prograde) and the systematics of sections 9 and 10.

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

## 5. Gates (FROZEN 2026-12-16, user approval)

Formal-run setup, fixed with the freeze:
- `BH_BIN` is built from the commit that records the freeze.
- `BH_REF_BIN` for S4 is a build of 5ec880c, the last commit before the
  observer shift. It comes after the nebula default change (a6adb9b). Its
  `stars`/`off` modes were shown byte-identical to the pre-sky binary in
  the prototype (section 4).
- Catalog: `hipparcos_galactic_n64.bin` (sky-star-catalog-v1).

Runner: `validation/sky/run_sky_gates.py`, registry id `sky-absolute-v1`
(tier gpu).
- Scene: W13 hero (`scenes/w13_hero_1080p.json`).
- Render flags: `--background sky-absolute --look none
  --presentation-mode scientific --exposure-mode fixed`, linear32 route,
  downsample 1.
- A star counts as matched when blend < 5%, separation < 1.5 px,
  0.2 < mu < 5, the 7x7 box is all sky and unclipped, and the peak is
  >= 0.15.
- Prediction: K * F * mu * Y_bb(gT)/Y_bb(T).

Gates:
- **S1 flux anchor.** For each of the ZAMO (default), static and
  circular-prograde (`--camZ 0`) frames at 1920x1080, E = 120:
  - at least 20 matched stars;
  - median ratio in [0.97, 1.03];
  - p10 >= 0.95 and p90 <= 1.05.
- **S2 exposure proportionality.** The ZAMO frame is rendered at E = 120
  and E = 480. Stars matched at the same pixel in both must number at
  least 10, and every per-star ratio must agree within 2%.
- **S3 resolution invariance** (strengthened 2026-12-16, user decision).
  - Render the ZAMO frame at 960x540 with E = 120 * (1920/960)^2 = 480.
    A pixel collects a star's whole flux, so the 4x larger pixel solid
    angle shows each star 4x dimmer; this exposure keeps the peaks at the
    1920 frame's display codes.
  - It must match at least 20 stars, as S1 requires.
  - Its median ratio must agree with the 1920x1080 E = 120 median within
    3%.
- **S4 display modes unchanged.** `--background stars` (with catalog)
  and `off` at 1920x1080: the PNG and linear frame are byte-identical to
  a pre-change binary (`BH_REF_BIN`).
- **S5 ownership.** The `compose-param-ownership` gate passes, including
  its physical-sky rule (section 8).
- **S6 observer shift.**
  - Every sky pixel records a g in all five absolute frames.
  - In the static frame, min and max g equal 1/sqrt(-g_tt) at the
    camera event within 1e-5 relative.

Characterization (unscored, 2026-12-16; binary at 078152c, S4 reference
5ec880c): every gate passes with these thresholds.

| Gate | Result |
|---|---|
| S1 ZAMO | 34 stars, median 0.991, p10 0.977, p90 1.000 |
| S1 static | 33 stars, median 0.987, p10 0.981, p90 0.999 |
| S1 prograde | 29 stars, median 0.989, p10 0.979, p90 1.000 |
| S2 | 34 pairs, max deviation 1.70% |
| S3 (as first drafted: 960 at E = 120) | median 0.991 (1920) vs 0.993 (960), but only 5 stars at 960 |
| S3 (strengthened: 960 at E = 480, >= 20 stars) | 32 stars at 960, median 0.990 vs 0.991 (0.05% apart) |
| S4 | byte-identical |
| S5 | PASS |
| S6 | recorded 100% in all 5 frames; static g 1.0197845..1.0197849, analytic 1.0197845 |

S3 history:
- **Draft (960 at E = 120).** It rested on 5 stars, because the 960 stars
  are 4x dimmer and most fell below the peak cut. It had no minimum
  count.
- **First strengthening attempt (E = 120/4 = 30).** It had the
  pixel-radiance scaling inverted. 0 stars matched (FAIL), and the
  diagnosis showed 960 peaks 4.8x darker at equal E.
- **Fix: the exposure sign.** The intent (same display codes) and the
  thresholds (>= 20 stars, 3%) are unchanged.

Remaining weak point: S2 has 0.3 percentage points of margin (1.70% vs
2%). The deviation comes from 8-bit quantisation of the faint E = 120
wings, not from the renderer: the f32 linear frame keeps no sky
radiance, so the gate reads the PNG. S2 stays as drafted (the user chose to strengthen S3 only).

Changing either threshold after this characterization is a gate change
and needs approval. The renderer is deterministic, so a formal run on the
same binary reproduces these numbers.

## 6. Open items before a formal run

1. **Observer-frame shift: done** (section 7). The camera sits at
   r = 52.05 M (26.02 rs), not 26 M, so the static blueshift is
   g = 1.0198, not 1.04.
2. **Ownership table: done** (section 8).
3. **V vs photopic Y: quantified, not corrected** (section 9). It is a
   documented systematic of +2.4% flux-weighted, and at most +8% / -4%
   per star.
4. **Missing diffuse light: quantified** (section 10). It is a named gap
   about 27 stops below the hero exposure.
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

## 8. Ownership (done 2026-12-16)

`Blackhole/scripts/validate_compose_param_ownership.py` now classifies
the sky fields by what they are.

Physics (sky source):
- `backgroundMode`
- the catalog itself: `skyCatalogLayout`, `skyCatalogAddress`,
  `skyCatalogStarColorOffset`

Interpreter (display-domain presentation gains, mode 1 only; mode 2
rejects them):
- `backgroundStarDensity`, `backgroundStarStrength`,
  `backgroundNebulaStrength`, `skyCatalogGain`

The gate now also enforces S5 directly. The physical-sky functions may
read no interpreter field, except `cameraGlareParams.x` (pixel angular
size) in `comp_sky_absolute_radiance_v1`. The functions are:
- `comp_sky_absolute_active_v1`
- `comp_sky_absolute_radiance_v1`
- `comp_skycat_flux_v1`
- `comp_deferred_sky_w_v1`
- `comp_background_linear_g_v1`

The self-test plants a presentation gain in such a function and must
detect it. Details: `physics_interpreter_boundary_v1.md` section 6.

## 9. Johnson V vs CIE photopic Y (quantified 2026-12-16)

The model maps the V magnitude to Y with one constant, the V = 0 anchor
2.54e-6 lx. That is exact only for a spectrum like the anchor's (an A0
star, B-V = 0, about 10100 K for a blackbody). For other temperatures the
true Y per unit V flux differs by

    c(T) = [Y_bb(T) / V_bb(T)] / [Y_bb(T0) / V_bb(T0)].

The repository has no V passband, so c(T) was estimated with Gaussian V
curves:
- centre 545, 551 and 555 nm;
- FWHM 80, 88 and 95 nm;
- photon-counting weighting ignored.

The CIE table is the repository's.

| T (K) | 3000 | 3500 | 4000 | 5000 | 5800 | 7000 | 10000 | 15000 | 25000 |
|---|---|---|---|---|---|---|---|---|---|
| c(T), range over the 9 curves | 1.05..1.17 | 1.04..1.13 | 1.03..1.11 | 1.01..1.07 | 1.01..1.05 | 1.00..1.03 | 1.00 | 0.98..1.00 | 0.97..1.00 |

On the catalog (central curve 551/88 nm, catalog T p1..p99 3480..11850 K):
- per-star c ranges p1 0.996 .. p99 1.074, median 1.023;
- flux-weighted mean 1.024;
- 84% of stars lie within 5% and 99.8% within 10%.

Decision: the correction is **not applied** in V1. It is carried as a
documented systematic: the rendered Y is low by about 2.4% on average,
and by up to about 8% for M stars. Hot stars are high by up to about 4%.

S1 does not see this, because its prediction uses the same V-to-Y
mapping. S1 checks the renderer against the model; this section bounds
the model against nature.

Applying a correction properly needs the tabulated Bessell V passband,
which is a download needing approval, and a per-star c(T) folded into
the catalog builder. This is a catalog-builder change only; the renderer
is untouched.

## 10. Diffuse light not drawn (quantified 2026-12-16)

Mode 2 draws the 117,955 Hipparcos catalog stars (V <= 14.1; complete
to about V 7.5) and nothing else. Their integrated light, spread over
the whole sky, is 3.2e-5 cd/m^2, which is 23.8 V mag/arcsec^2.

Not drawn:
- fainter stars;
- the unresolved Milky Way;
- diffuse galactic light;
- zodiacal light.

Their surface brightness is roughly 20 to 23 V mag/arcsec^2, depending
on direction, which is 1.1e-3 to 6.8e-5 cd/m^2. This is a named gap
(approximate literature range, not measured here).

Size of the gap against the image: at the shipped hero auto exposure
(5.47e-9), the faintest display code value needs Y >= 202 W m^-2 sr^-1,
i.e. 1.4e5 cd/m^2. Diffuse light at 20 to 22 mag/arcsec^2 sits 27 to 30
stops below that.

It cannot change a disk-exposed frame. It matters only for
star-exposed frames (E of order 1e2 or more), where it would add a faint
band and background.

Closing the gap needs a physical diffuse-sky map in absolute units, a
new source dataset, as a later version.

## 11. Formal run (2026-12-16)

Run:
- `BH_BIN`: Release build of 8dcc759, the freeze commit.
- `BH_REF_BIN`: build of 5ec880c.
- Catalog: `hipparcos_galactic_n64.bin`.
- Command: `validation/sky/run_sky_gates.py`.
- Output: a local run directory with `sky_gates.json` (not in the repo).

| Gate | Result | Value |
|---|---|---|
| S1 ZAMO | PASS | 34 stars, median 0.991, p10 0.977, p90 1.000 |
| S1 static | PASS | 33 stars, median 0.987, p10 0.981, p90 0.999 |
| S1 circular-prograde | PASS | 29 stars, median 0.989, p10 0.979, p90 1.000 |
| S2 | PASS | 34 pairs, all within 2% (max 1.70%) |
| S3 | PASS | 32 stars at 960, median 0.990 vs 0.991 |
| S4 | PASS | `stars` and `off`: PNG and linear frame byte-identical to the reference |
| S5 | PASS | compose-param-ownership and its self-test; hero-golden-quick also passes on this binary |
| S6 | PASS | g recorded on 100% of sky pixels in all 5 frames; static g 1.0197845..1.0197849 vs analytic 1.0197845 |

The numbers equal the characterization, as expected for a deterministic
renderer with no code change in between.

Not covered by this validation:
- the Schwarzschild sky route (measured once, section 7, not a gate);
- ray-bundle and Kerr-Schild volume routes;
- the V-to-Y systematic (section 9) and diffuse light (section 10);
- the look decision (section 6 item 5).
