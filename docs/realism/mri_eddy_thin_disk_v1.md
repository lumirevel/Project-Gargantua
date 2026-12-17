# mri-eddy-thin-disk-v1 — non-axisymmetric thin disk for rotation videos

Status: production source model for animation (realism profile 8).
Not admitted to the science/paper-grade product pair (that still requires
`--realism-profile physical`).

## Why

The analytic thin reference is axisymmetric, so a rotating disk renders as a
still image. The older structured sources do not fix this for video:

- profiles 5/6 advect 96 global modes with Newtonian Ω and no finite lifetime,
  so the pattern winds into rings; a ring rotating about its own axis shows no
  motion;
- profile 7 (MRI shearing-box data) is axisymmetric by contract.

This model adds a time-dependent, non-axisymmetric dissipation field. It is
stationary in its statistics, continuous in time, and advected with the Kerr
flow, so rotation and shear stay visible for any length of video.

## Model

Backbone: the Novikov–Thorne / Page–Thorne `T_eff(r)` carried by the trace
record (`--teff-model nt`, `--fcol 1.0`), unchanged.

Local flux factor (compose, `comp_mri_eddy_flux_factor_v1`):

```
F = exp(σ δ − σ² v / 2),     T_eff ← T_eff · F^{1/4}
```

- σ = `--disk-turbulence` (default 0.8), the standard deviation of ln F.
- δ is a stochastic field in (ln r, φ), normalised so that its undamped
  variance is 1. v ≤ 1 is the variance that survives damping.
- The log-normal form keeps ⟨F⟩ = 1 at every radius, so the bolometric
  luminance and the radial flux profile stay Novikov–Thorne on average.

δ is a sum of shearing waves:

| Ingredient | Choice |
| --- | --- |
| Birth | isotropic in (ln r, φ); \|k\| log-uniform in [2, 128]; integer m, \|m\| ≥ 1 |
| Advection | prograde Kerr circular orbit, Ω = 1/(r^{3/2} + a) (BL t, φ; units of M) |
| Shear | phase k_r ln r + m(φ − Ω·age), so k_r,eff = k_r + m·age·(−dΩ/d ln r): trailing spirals, with leading waves swinging through first |
| Spectrum | per-mode amplitude k^{-1/3} (Kolmogorov E(k) ∝ k^{-5/3} with log sampling) |
| Photospheric filter | exp(−k_eff²/2k_cut²) with k_cut = π r/H, i.e. structure below ~2H is erased by radiative diffusion through the τ ~ 1 layer. It acts on the sheared wavenumber, which also bounds aliasing |
| Scale height | radiation-pressure Shakura–Sunyaev H = (3/2)(ṁ/η)(1 − √(r_in/r)) M, with H/r clamped to [0.02, 0.3] |
| Lifetime | half a local orbit, amplitude envelope sin(π·age/τ). Two generations offset by τ/2 give sin² + cos² = 1, so the variance is constant and nothing pops in or out |
| Lifetime clocks | one per overlapping ln r band (width 0.6, cos/sin partition of unity), so generation boundaries are not functions of r |
| Outer scale | m ≤ 3 attenuated by m²/(m² + 16) |
| Time | t_emit = 2√2·`--disk-time` + rec.ct/M, i.e. retarded (slow-light) emission time |

Cost: 2 bands × 2 generations × 24 modes = 96 wave evaluations per disk pixel,
the same budget as the profile 5/6 heating field.

## Declared choices (not derived from a simulation)

- The spectral shape, the m ≤ 3 attenuation, the half-orbit lifetime and σ are
  modelling choices. MRI stress correlation times are ~Ω⁻¹ and dissipation is
  strongly intermittent, which motivates the lifetime and σ ~ 0.5–1. Global
  radiation-MHD disks do carry some low-m power; it is suppressed here because
  in a finite basis it winds into near-axisymmetric rings and dominates the
  image.
- No vertical structure, opacity changes, or radiative-transfer feedback: the
  field modulates T_eff only.
- Visible-band contrast is weaker than flux contrast. At the default quasar
  (T_max ≈ 1.7×10⁵ K) the optical band is Rayleigh–Jeans, so I ∝ T ∝ F^{1/4};
  rms(ln I) ≈ σ/4. The visible mean is lower by exp(−3σ²v/32), about 3%.

## Two bugs found while building this

1. **Radial seams.** The first version sampled k in [2, 1.6 k_cut(r)]. Then
   m = round(k sin θ) jumped wherever k(r) crossed a half-integer, which
   printed thin concentric seams. Mode wavenumbers are now r-independent, and
   H/r enters only through the damping.
   `validate_mri_eddy_field_v1.py` has a radial-continuity check: with the old
   sampling it reports max |Δ ln F| = 0.15 for Δ ln r = 10⁻⁶, and 5×10⁻⁵ now.
2. **A per-radius lifetime clock would stripe.** With τ = τ(r), generation
   boundaries move through r at a rate that grows with t. After many orbits
   the field becomes thin radial bands. The band-owned clocks avoid this.

## Validation

`scripts/validate_mri_eddy_field_v1.py` is a float64 NumPy port of the shader
(keep the constants in sync). Results at σ = 0.8, a = 0.92, ṁ = 0.1,
η = 0.0572:

| Check | Result |
| --- | --- |
| ⟨F⟩ at r = 4, 8, 15, 30 M (6000 samples each) | 1.006, 1.005, 0.994, 0.999 (all within 1σ of 1) |
| Temporal continuity, dt = 0.05 M | max \|Δ ln F\| ≤ 0.08 |
| Radial continuity, Δ ln r = 10⁻⁶ | 5×10⁻⁵ |
| Azimuthal seam φ = ±π | 2×10⁻¹⁴ |
| Stationarity, rms(ln F) at t = 0 vs 10⁴ M | 0.45 vs 0.52 |
| Winding, max \|d ln F/d ln r\| at t = 0 vs 10⁴ M | 38 vs 41 (no growth) |

Renderer (Kerr a = 0.92, outgoing KS chart, 400², camera-rendered):

- frames at `--disk-time` 0/15/30/45 and inclined views all exit 0;
- median scene luminance relative to `thin-disk-visible-reference` is
  0.90–1.00 across epochs (expected visible median exp(−σ²v/8) ≈ 0.96);
- profile 1 code paths are unchanged: every edit is `== 8` or `!= 8`.

## Usage

```
./run_pipeline.sh --source-model mri-eddy-thin-disk-v1 --metric kerr --spin 0.92 \
  --disk-time <t> [--disk-turbulence 0.8] ...
```

One `--disk-time` unit is 2√2 M. The inner disk (r ≈ 6 M, a = 0.92) orbits in
about 35 units, so a step of 1 per frame gives smooth motion.

Use full-precision collision records: the 32-byte lite record drops `emit_phi`
and `ct`, so the resource policy disables it for profile 8.

Known issue (pre-existing, not specific to this model): `--exposure-mode fixed`
stalls in the Swift stage. For video, use auto exposure and normalise exposure
across frames afterwards, using `resolvedExposure` in `*.exposure_debug.json`.

## Peak-temperature knob (2026-12-04)

`--disk-peak-temperature K` replaces `--disk-mdot-edd`. The two flags are
mutually exclusive.

- **How it works:** the renderer solves the accretion rate so that the
  hottest annulus of the Page–Thorne backbone has T_eff = K. The solver is in
  `Sources/Core/Physics/DiskPeakTemperature.swift` and uses the same formula
  as `thin_teff`.
- **Why one knob is enough:** T_eff⁴ ∝ ṁ/M, and the image geometry is fixed
  in units of M. So this single number sets the disk's colour, its contrast
  and where it fades out.
- **Verification:** at a = 0.92 and 30 000 K, the solver gives ṁ = 1.073e-4.
  This matches an independent Python recomputation. The shader's maximum
  per-pixel T_eff (from `--debug` collisions, thin-disk-visible-reference
  source) is 30 000 K at r = 3.21 M, which is the predicted peak radius.
- **Floor change:** the ṁ floor was lowered from 1e-5 to 1e-10 in Swift and
  in five shader sites, so that cool disks can be reached. This changes no
  existing configuration with ṁ ≥ 1e-5.
- **Physical caveat:** below about 1e-3 Eddington, a real flow is expected to
  become radiatively inefficient (an ADAF) rather than stay a thin disk. A
  cool setting is a "what if this thin disk were this cold" render, the same
  assumption Interstellar made. The renderer prints a note in that regime.
- **Reference values** (10⁸ M☉, a = 0.92, η = 0.0572):

  | Peak T_eff | ṁ |
  |---|---|
  | 5000 K | 8.3e-8 |
  | 8000 K | 5.4e-7 |
  | 15000 K | 6.7e-6 |
  | 30000 K | 1.1e-4 |

## Fragmented disk: `--disk-cloud-porosity p` (2026-12-04)

This adds gaps to the mri-eddy disk. It needs the KS thin surface and
mri-eddy-thin-disk-v1. Any other thin source fails with an error.

- **Field.** The dissipation field moved to `disk_mri_eddy_field_v1` in
  `disk_models.metal`. The compose stage and the KS tracer now share it, so
  they see the same field at the same (r, φ_BL, retarded t). With p = 0,
  compose output is byte-identical to before.
- **Gaps.** g = dn/√vn is a standard-normal variable. The lowest-p quantile
  of g (g < z_p, where z_p = Φ⁻¹(p)) is optically thin gas. A gap emits no
  thermal radiation, and the ray continues to the next plane crossing: the
  far side, or a lower lensed image.
- **Soft edges.** Opacity ramps smoothly over |g − z_p| < 0.35. Inside that
  band, a per-ray, per-crossing hash decides whether the ray passes. With
  `--ssaa` the edges therefore render as translucent.
- **Energy conservation.** Clumps carry their annulus' dissipation. Under the
  flux-weighted measure, g ~ N(σ√vn, 1), so clump flux is divided by
  1 − Φ(z_p − σ√vn). The soft ramp is approximated by its hard threshold.
- **Status.** This is a declared statistical source model, like the eddy
  field itself. Clumps are still razor-thin surfaces: there is no vertical
  extent and no self-shadowing. That needs KS volume transfer (option B2).

## Fast rotation video: `--disk-time-sweep` (2026-12-04)

Trace once, compose per frame. With a fixed camera, every frame of a rotation
video has the same geodesics and the same hit records (r, φ_BL, retarded ct,
g, μ, Page–Thorne T_eff backbone). Only the compose-side flux factor
`comp_mri_eddy_flux_factor_v1(r, φ, ct, P.diskFlowTime)` depends on time.

```
./run_pipeline.sh ... --source-model mri-eddy-thin-disk-v1 \
  --disk-time 0 --disk-time-sweep 0:95[:1] --disk-time-sweep-dir DIR --output first.png
```

- **What runs.** The first frame is the ordinary render at `--disk-time`,
  written to `--output`. Then, for each sweep time, only the compose phase
  runs again (exposure solve, camera model and PNG included) on the same
  in-memory collision buffer, with a new `diskFlowTime`. Frames go to
  `DIR/f000.png, f001.png, …`, each with its own `.exposure_debug.json`, so
  the resolvedExposure deflicker works unchanged.
- **Resume (2026-12-17).** `--disk-time-sweep-start K` renders frames
  K..n-1 of the same `T0:T1:DT` list, at the same times and with the same
  global names (`DIR/fK.png`, …), so a stopped sweep continues with the
  original spec. A T1 within 1e-3 DT below the next frame prints a warning:
  writing T1 from a rounded n·DT once dropped the last frame of a video.
  The sweep drains an autorelease pool per frame, so its footprint stays
  flat over thousands of frames.
- **Code.** `RenderExecution.executeDiskTimeSweep`; `runFrame` takes
  `composeOnlyFromCachedTrace`, which skips the trace and the collision
  re-flush.
- **Fails closed** unless the source is mri-eddy (profile 8), porosity is 0,
  and the render uses the in-memory gpu-full-compose route. `--serve`,
  `--taa-samples` > 1, `--observer-worldline` and the paper-grade transaction
  are rejected.
- **Why no porosity.** The gap test runs in the KS tracer and depends on time,
  so a gap changes which crossing a ray stops at. Supporting it needs the
  first N crossings per ray stored and the gap decision moved to compose.
  Until then, render porosity frames one at a time.

Verification (a = 0.92, KS, 8000 K, `--rcp 150 --camX 60 --camZ 5 --fov 30
--roll -8`):

| Check | Result |
|---|---|
| 640×360, t = 0…95, against `out/eddy_video2` (slow path, earlier binary) | 96 of 96 PNGs byte-identical |
| t = 7, 40, 95 against fresh slow renders | byte-identical, same resolvedExposure |
| `--ssaa 2`, t = 40 against a slow render | byte-identical |

Cost (Lumi's MacBook Pro, `--ssaa 2`, 640×360 output): slow path 53 s per frame;
sweep 88 s for all 96 frames (trace 51 s, then about 0.37 s per frame).
