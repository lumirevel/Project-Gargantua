# Kerr–Schild volume clouds v1 (B2) — DRAFT contract

Status: **IMPLEMENTED v1 (experimental), 2026-12-04.** KS-VOL-1..5 landed on
`wip/b2-ks-volume`; see "Implementation notes (v1)" and "Gate results" below.
No paper-grade admission. The contract below is the Science Architect step
(`06_ai_role_protocol.md`); the G1 gate is amended (see Gate results),
confirmed by Lumi 2026-12-04. It is a physics-layer change: keep it in commits
separate from any interpreter/compose work.

## Goal

Give the mri-eddy clumps real vertical extent, translucency and occlusion
("thickness, translucency, shadow") by integrating unpolarized radiative
transfer through a finite-thickness gas layer along the existing
Kerr–Schild (KS) primary ray. The model replaces the razor-thin `z = 0`
crossing (`kerr_ks_production_thin_surface_v1.md`) only when explicitly
selected.

Non-goals for v1:

- irradiation or self-shadowing of light from the inner disk onto outer
  clumps (scattering);
- polarization;
- slow-light beyond the existing retarded-time source clock;
- GRMHD data, and any claim that the clump field is simulated turbulence.

## Model

Coordinates: KS chart of the production tracer, `G = c = M = 1`. Here `r` is
the Kerr radius and `z` is the KS Cartesian z. Near the equator `z ≈ r cosθ`.

### Density

`ρ(r, φ, z, t) = ρ0(r) · C(r, φ, z, t)`, with:

- **Vertical envelope.** `ρ0(r) = Σ(r) / (√(2π) H(r)) · exp(−z²/2H²)`.
  - `H(r)` is the existing mri-eddy scale height: radiation-pressure
    Shakura–Sunyaev, `H/r` clamped to [0.02, 0.3].
  - The layer is truncated at `|z| ≤ z_max = 4H`. The truncated mass,
    ≈ 6e-5, is declared.
- **Clump field.** `C` uses the shared `disk_mri_eddy_field_v1` variable
  `g ~ N(0,1)` at (r, φ_BL, retarded t). With porosity `p` and
  `z_p = Φ⁻¹(p)`, gas is present where

  ```
  g − z_p > (z / (κ_c H))²
  ```

  - Clumps are therefore lens-shaped. Their half-thickness is
    `κ_c H √(g − z_p)`, so stronger clumps are thicker.
  - The boundary is softened over the same 0.35 band in g as the thin
    model.
  - `κ_c` (clump aspect) is a declared choice; default 1.5.
  - `p = 0` gives a smooth layer, with no clumps.
- **Normalization.** Vertical optical depth to the midplane at radius r is
  `τ_⊥(r) = τ0 · w(r)`.
  - `τ0` is `--disk-cloud-optical-depth`, reinterpreted on this route as
    the vertical τ of the smooth layer.
  - `w(r)` is the flux-weighted annulus normalization that keeps the mean
    column of the clumpy layer equal to that of the smooth one. It is the
    same conservation idea as the thin porosity model, applied to mass
    instead of flux.

### Opacity, source function and temperature

- Grey absorption, LTE: `α = κ ρ` in the fluid frame, and
  `j_ν = α B_ν(T)` (Kirchhoff).
- **Temperature.** Eddington grey atmosphere on each column:

  ```
  T⁴(τ_z) = (3/4) T_eff⁴ (τ_z + 2/3)
  ```

  - `τ_z` is the vertical optical depth from the column surface down to z.
  - `T_eff = T_NT(r) · F^{1/4}`, with `F` the mri-eddy flux factor. This is
    unchanged.
  - Consequence: an optically thick, smooth layer emits
    `I(μ) ∝ (1 + 3μ/2)`. That is the thin route's `0.5 + 0.75 μ` limb law,
    so the volume model **reduces to the thin surface** in that limit. This
    is gate G1.
- **Declared simplification.** `τ_z` is evaluated along the local vertical
  of the column (plane-parallel), not along the ray. The ray does its own
  exact absorption.

### Kinematics

The fluid 4-velocity at (r, z) is the prograde equatorial Kerr circular orbit
at the same Kerr r, mapped to KS components. There is no vertical velocity.
This is declared: valid for `H/r ≲ 0.3`, the clamped range.

### Transfer

Backward (near-to-far) foreground-transmittance form, as required by
`07_physics_contract.md`:

```
qFluid = q_μ u^μ > 0,  g = qObs / qFluid,  ν_emit = ν_obs / g
dτ     = α(ν_emit) · qFluid · dλ                         (comoving path)
ΔI_inv = T_fg · S_inv · (1 − e^{−dτ}),  S_inv = B_{ν_emit}(T) / ν_emit³
T_fg  ← T_fg · e^{−dτ}
```

- `I_ν,obs = ν_obs³ Σ ΔI_inv`.
- The march stops when `T_fg < 1e-4`, or the ray leaves the slab for good.
  The residual is recorded.
- Grey α makes `dτ` frequency-independent. The colour comes from `B_ν` at
  `g`-shifted temperature, accumulated as CIE XYZ (or the existing spectral
  basis) at trace time.
- The ray record carries final linear radiance (direct-linear sentinel). It
  does not carry `T_eff/g/μ` for compose, because a volume pixel has no
  single emission point.
- **Occlusion.** A clump in front of a hotter one absorbs it and emits at its
  own, cooler `T`, so it reads as a darker silhouette. This is the v1
  "shadow".

### Event geometry

- The slab boundaries `z = ±z_max(r)` are found with the same certified
  cubic-Hermite root enumeration as the thin plane. Inside the slab the
  march uses fresh fractional DP5 states, never interpolated states. That is
  the existing rule.
- Sub-step length is `min(DP5 step, Δτ_target / α_max, H/4)`, with
  `Δτ_target = 0.25`.
- Every terminal must still be disk-exit/escape, horizon or a fail-closed
  error. A ray that is optically thick ends as an *absorbed* terminal, a
  new accepted class.

## CLI and selection

- Selected by `--source-model mri-eddy-volume-v1`, which implies
  `--kerr-chart ks`.
- Flags:
  - `--disk-cloud-porosity` (existing);
  - `--disk-cloud-optical-depth` (existing; meaning above);
  - `--disk-cloud-aspect κ_c` (new).
- Refused with BL chart, `a = 0` planar route, paper-grade, worldline
  observer and the disk-time sweep. The sweep cannot reuse a trace when the
  medium is time-dependent.

## Validation gates

| Gate | Check | Pass |
|---|---|---|
| G1 thin limit (amended) | p = 0, τ0 = 1e4, H/r = 0.02 vs thin KS route, same camera | flux ratio within 2% after correcting the thin route's bolometric visible limb law to the grey atmosphere's monochromatic one (see Gate results); raw ratio and PSNR reported |
| G2 slab analytic | static fluid, flat-space limit (large r, a = 0), uniform isothermal slab | I = B(1 − e^{−τ/μ}) within 1e-3 |
| G3 gauge | affine rescaling q → c q, dλ → dλ/c | radiance bit-stable to 1 ulp-class tolerance |
| G4 invariance | `I_ν/ν³` along a vacuum gap | unchanged |
| G5 energy | clumpy (p = 0.25) vs smooth, optically thick, face-on | total flux within 5% (mass-conserving normalization) |
| G6 terminals | full frame | zero unset/invalid/step-limit terminals |
| G7 regression | thin route frames | byte-identical (route untouched) |
| G8 cost | 640×360 frame time | reported; target ≤ 4× thin |

Diagnostics written alongside (`physics_*`):

- optical-depth map (total τ along the ray);
- transmittance residual;
- slab-crossing count;
- emission-weighted mean `g`.

## Implementation notes (v1)

Code: `Blackhole/Metal/volume_rt.metal` (`kerr_ks_slab_*`, `kerr_ks_volume_*`,
`trace_kerr_ks_volume_march_v1`), host `ParamsBuilder.swift`
(`ksVolumeColumnNormV1`), `run_pipeline.sh` (`--source-model
mri-eddy-volume-v1`).

- **Selection and ABI.** No Params layout change. `pcdSourceC.z = κ_c`
  (`> 0` selects the volume march; `0` keeps the thin route byte-identical,
  G7) and `pcdSourceC.w = τ0 · w`. The disk policy keeps
  `diskCloudOpticalDepth = 0` on this route (no procedural or precision
  cloud is active), so the host reads `--disk-cloud-optical-depth` raw and
  folds it into `.w`; the sample uses only the product `τ0 w`.
- **w.** Host port of the validator's `column_norm()` (8-point GL, same
  breakpoints); matches it to 7 digits: (p, κ_c) = (0.25, 1.5) → 1.6713754,
  (0.6, 3.0) → 2.7654669, (0.1, 0.7) → 1.9667816. `w = 1` when `p` or `σ`
  ≤ 1e-4 (the kernel then uses the smooth layer).
- **Refusals.** Needs realism profile `mri-eddy-thin-disk-v1`, the KS chart,
  `a ≠ 0`, `τ0 ∈ (0, 1e5]`, `κ_c ∈ (0, 10]`; refuses paper-grade/science
  certification and `--disk-time-sweep`. `--disk-cloud-aspect` without the
  volume route is refused.
- **Sub-steps.** Inside each certified slab interval: trial length capped by
  `H/4` of coordinate path; the optical-depth limit is *adaptive* on the
  sampled `dτ` (retry when `dτ > 0.5`, next trial `ds · clamp(0.25/dτ, 0.25,
  2)`). The proposed a-priori `Δτ_target/α_max` bound was replaced: with the
  midplane `α_max` it crawls through clump gaps and through the Gaussian
  tail of an optically thick layer (τ0 = 1e3, p = 0.25 exceeded the per-ray
  sample cap). Declared: a midpoint-sampled step can miss a feature thinner
  than the step that avoids its midpoint; steps are ≤ H/4, so only lenses
  with `g − z_p ≲ (1/(8κ_c))²` (negligible column) can be skipped.
- **Slab events, evaluation-resolution stop.** When an interval's Lipschitz
  span is below the binary32 evaluation bound `eps = 1e-5 max(1, r_hi)`, it
  is declared grazing (margin `3 eps`) instead of subdivided. A ray running
  along the rim `r = r_hi` otherwise exhausted the evaluation budget at
  every step size and failed closed (face-on frame, 10 rays). Validator
  family `rimhug` (90 rows) fails on the old enumerator and passes now.
- **Terminals.** Absorbed (`T_fg < 1e-4`) → `DiskHit` (the ray's medium
  terminal; no new enum). A partly transparent ray ends at horizon/escape
  with `hit = 1` and its accumulated radiance. Fail-closed codes:
  `noise 31` invalid sample / BL map / per-ray cap (16384 samples; 65536 since docs/realism/35);
  `noise 32/33/34` = adaptive-reject limit caused by uncertified slab
  events / per-step cap (512) / DP5 sub-state failure.
- **Record (direct-linear).** `emit_{r,phi,z}` = observed CIE XYZ radiance
  (SI, 37 bands of 10 nm, same CMF table as the visible path),
  `noise = −100` sentinel, `T` = emission-weighted temperature (K),
  `v_disk = (emission-weighted g, residual T_fg, total τ, slab intervals
  marched)`, `ct` = emission-weighted BL radius (M, source-location
  diagnostic). Compose converts XYZ → linear RGB and skips all thin-surface
  shading for these records.
- **Declared v1 limitations.** The background (sky/stars) behind a partly
  transparent ray is not composited (`--background off` is the route
  default). The Hermite surrogate decides intervals; samples always use
  fresh DP5 states, and samples outside the true slab are vacuum.

## Gate results (2026-12-04)

Note (THIN-LIMB-1, 2026-12-04): mri-eddy source models now default to the
grey-Eddington monochromatic limb law; with it G1 is raw 1.007 / 34.4 dB
without a limb correction (docs/realism/thin_limb_grey_eddington_mono_v1.md).

| Gate | Result |
|---|---|
| G1 | See amendment below. τ0 = 1e4, p = 0, σ = 0, H/r = 0.02 (`--disk-mdot-edd 0.001`), a = 0.92, i ≈ 56°, 160×90 RAW: flux ratio vol/thin 0.979, PSNR 31.6 dB (raw criteria not met). Limb-corrected (below): measured/predicted 1.004. |
| G2 | `scripts/validate_kerr_ks_volume_slab_transfer_metal.py`: 216 rows (τ⊥ 1e-3..1e4, μ 1..0.05, T 3e3..1e5 K, H 0.05..30), worst error 0.0055 of the 1e-3 tolerance, ≤ 641 samples/ray; `--mutation tfg-after` fails. Gaussian (not uniform) isothermal slab, straight ray, production sub-step control and accumulation; the geometry of the march is covered by KS-VOL-1 and G6. |
| G3, G4 | KS-VOL-2 validator (unchanged): pass. |
| G5 | Face-on (camera (1, 0, 20) r_s), σ = 0.8, 160×90 RAW, clumpy p = 0.25 (w = 1.671) vs smooth: τ0 = 1e3 → flux ratio **0.985** (pass). τ0 = 10 → 0.928: thin lens edges (columns with `g` just above `z_p`) are not optically thick, yet the mri-eddy flux factor assigns them the full covered-area flux; declared, the gate is stated for the optically thick layer. |
| G6 | 160×90 frames (edge-on, inclined, face-on, τ0 10..1e4, p 0 and 0.25) and the 640×360 G8 frame: zero unset / invalid / step-limit / reject terminals. |
| G7 | Thin-route frames (mri-eddy KS, mri-eddy porous KS, thin reference auto, thin reference BL; 160×90): PNG and collisions byte-identical to the pre-change build (234b957). |
| G8 | 640×360, a = 0.92, camera (12, 0, 4) r_s, mri-eddy-volume-v1 defaults (τ0 10, p 0.25, σ 0.8, ṁ 0.1) vs mri-eddy-thin-disk-v1 KS porous: trace 20.1 s vs 9.5 s = **2.1×** (target ≤ 4×, pass; Apple GPU, warm shader cache, two runs agree). |

**G1 amendment.** The premise "the volume reduces to the thin surface" holds
for the bolometric intensity only. The thin route applies the bolometric
Eddington law `0.5 + 0.75 μ` to every visible wavelength; the grey
atmosphere's *monochromatic* intensity is `∫ B_λ(T(τ)) e^{−τ/μ} dτ/μ` with
`T⁴ = ¾ T_eff⁴ (τ + ⅔)`, which is much less limb-darkened on the
Rayleigh–Jeans side (T ~ 1e5 K is RJ-side in the visible). Predicting the
volume/thin ratio per pixel at 550 nm from the thin record (`T_eff`, g, μ)
explains the distribution (10–90 %: measured 0.88–1.16, predicted
0.91–1.12; correlation 0.75), and the flux-weighted measured/predicted ratio
is **1.004**. The residual spread is the photosphere height (≈ 3.9 H above
the plane at τ0 = 1e4) and the slab's wider silhouette. Amended G1
(confirmed by Lumi, 2026-12-04): the limb-corrected flux ratio within 2 %
(pass: 1.004). The visible-band limb law of
the thin route is itself a thin-route approximation; flagged for a separate
physics ticket, not changed here.

## Tickets

1. **KS-VOL-1 slab events.** Certified `|z| = z_max(r)` entry/exit
   enumeration over a step. Validation-only kernel and a Python reference.
2. **KS-VOL-2 local sample.**
   - (r, φ, z, t) → ρ, T (Eddington), u^μ (KS), α, `qFluid`, g.
   - Probe kernel compared against a binary64 reference.
   - Pass G3 and G4.
3. **KS-VOL-3 transfer march** in `trace_kerr_ks_*` behind
   `mri-eddy-volume-v1`. Direct-linear output and new terminal class. Pass
   G2 and G6.
4. **KS-VOL-4 route plumbing.** CLI, refusals, metadata, diagnostics
   outputs. Pass G7.
5. **KS-VOL-5 acceptance.** G1, G5, G8; docs; a short video at
   `--ssaa 2`.

## Open decisions (Lumi)

- **Irradiation shadows.** Clumps casting shadows from the inner-disk light
  onto clumps behind them need scattering or irradiation. Proposed: v2,
  after v1 lands.
- **Video cost.** Each frame needs a full trace (no sweep reuse). Expected
  ≥ 15 s/frame at 640×360 ssaa 1, before any optimization.
