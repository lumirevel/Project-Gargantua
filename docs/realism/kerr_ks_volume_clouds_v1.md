# Kerr–Schild volume clouds v1 (B2) — DRAFT contract

Status: **DRAFT, 2026-12-04.** Nothing is implemented yet. This is the Science
Architect step (see `06_ai_role_protocol.md`): equations, declared
approximations, validation gates and tickets. It is a physics-layer change:
keep it in commits separate from any interpreter/compose work.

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

## CLI and selection (proposed)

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
| G1 thin limit | p = 0, τ0 = 1e4, H/r = 0.02 vs thin KS route, same camera | flux ratio within 2%; PSNR ≥ 35 dB after equal exposure |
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
