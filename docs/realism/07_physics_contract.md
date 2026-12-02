# Physics Contract

This document is the high-level physical law for realism work. It defines what
the renderer may claim at each model level and what must be validated before a
change can be accepted.

## Model Levels

| Level | Name | Goal | Allowed claim |
| --- | --- | --- | --- |
| L0 | Vacuum Geodesic Baseline | Schwarzschild/Kerr null geodesics work and are numerically stable. | The ray path is consistent with the chosen metric within tested tolerances. |
| L1 | Thin Disk Reference | A clean analytic thin disk or Novikov-Thorne-like reference exists. | This is a reference disk source under stated approximations. |
| L2 | Relativistic Transfer | Redshift, Doppler beaming, absorption, emission, and optical depth are accumulated consistently. | Radiance follows the stated transfer approximation and invariant checks. |
| L3 | GRMHD Snapshot Postprocess | External/sample GRMHD snapshots are postprocessed; the project does not solve GRMHD. | This is a postprocess of the named snapshot and variable mapping. |
| L4 | Polarized GRRT | Stokes I,Q,U,V, parallel transport, and Faraday effects are modeled. | Polarized transfer is implemented for the stated approximations. |
| L5 | Observer Interpreter | Human eye, camera RAW, and rendered camera outputs interpret physical radiance. | This is an observer or device interpretation of the same radiance. |
| L6 | Cinematic Layer | Bloom, lens flare, film look, and grading are optional presentation effects. | This is cinematic presentation, not physical truth. |

L6 must never overwrite L0-L5. Cinematic output is an interpretation lens, not a
truth generator.

## Coordinate And Unit Rules

- Every physics contract item must name coordinate conventions.
- Every metric/geodesic item must name the metric signature used by the code
  path under review.
- All dimensional quantities must state project units or conversion assumptions.
- Scene parameters such as spin, disk inner radius, camera distance, and
  observer tetrad must be explicit in validation reports.

## Required Invariants And Sanity Checks

L0 geodesics:

- Null condition: `k_mu k^mu = 0` remains bounded by a stated tolerance.
- Schwarzschild limit: Kerr with `a = 0` agrees with the Schwarzschild path.
- Conserved quantities drift remains bounded for fixed-step or adaptive-step
  validation scenes.
- Horizon crossing and escape classification are stable.
- Photon-sphere or critical-curve scenes do not rely on hidden image masks.

### Kerr Near-Horizon Coordinate-Conditioning Policy

The production nonzero-spin tracer currently uses Boyer-Lindquist (BL)
coordinates outside a declared conditioning surface.  Its terminal-only
capture policy is:

```text
r_excision = r_+ * (1 + 32 * epsilon_h),  epsilon_h = 1e-5
```

Here `epsilon_h` is the horizon-padding parameter packed as `Params.eps`; it is
not machine epsilon.  A ray may be classified as captured at this surface only
when it is inward directed and a conservative conserved-radial-potential bound
proves `R(r) > 0` over the entire interval from its current radius to `r_+`.
Failure to prove the bound remains an unresolved numerical terminal.  The
proof's separate roundoff allowance is `64 * FLT_EPSILON` times a radial-
potential term scale and must not be conflated with `epsilon_h`.

The factors 8 and 16 are validation-only lower compile-time brackets below the
production default 32.  A stable 16-to-32 terminal map may support only a
scoped terminal-classification claim; the lower-factor near-horizon invariant
residual remains unpromoted.  The production factor is a binary32 conditioning
boundary, not a physical surface.  This bracket is not three-level trajectory
convergence and does not waive null/Carter-drift
requirements.  The certificate also does not prove radiative-transfer
completeness in the unintegrated interval between `r_excision` and `r_+`.
Thin surfaces whose emitting support ends outside that interval can use the
terminal claim directly.  Thick, plunging, and volume sources remain blocked
from a complete near-horizon radiative claim until a horizon-regular chart or
equivalent source-aware integration covers the interval.

### Kerr Observer-Energy Normalization Policy

A local camera ray must be normalized by its positive energy in the observer
rest frame, not by its Killing energy at infinity.  For the past-directed trace
vector `q=-k`, the required normalization and conserved covariant components
are

```text
q . u_obs > 0
q_hat_mu = q_mu / (q . u_obs)
retain signed q_t and q_phi
```

In the Kerr ergoregion, valid null rays can have `q_t = E_infinity <= 0`, and
the `E_infinity = 0` sky direction is regular as a geodesic.  Dividing the
Hamiltonian state by `E_infinity`, forcing its sign positive, or treating such
rays as background is forbidden.  A production path that still stores only
`L_z/E_infinity` may operate solely in a declared, host-validated domain whose
entire admitted local sky has a positive, numerically resolved
`E_infinity`.  It must reject the whole run outside that domain and must state
that this is an integrator limitation, not an unphysical observer.

Broad Kerr-camera promotion requires signed `q_t`, signed `q_phi`, the general
Carter/radial-potential equations, direct `q.u` redshift contractions, and
positive/zero/negative-`E_infinity` regression rays.  Every production render
must also account for every actual primary/subray terminal.  Only disk hit,
horizon capture, and outer escape are accepted; unset, invalid, step-limit,
adaptive-reject, or unknown terminals fail the run instead of becoming black
or background pixels.  A terminal-debug mode may expose those failures but may
not be used as a scientific beauty result.

L2 transfer:

- Redshift factor is computed from photon momentum and observer/emitter
  four-velocities:

```text
g = nu_obs / nu_emit = (k_mu u_obs^mu) / (k_mu u_emit^mu)
```

- Specific intensity transport preserves the invariant:

```text
I_nu / nu^3
```

- Unpolarized affine transfer uses the invariant coefficients
  `Jbar=j_nu/nu^2` and `Abar=nu alpha_nu`:

```text
d(I_nu/nu^3)/d lambda
  = j_nu/nu^2 - (nu alpha_nu)(I_nu/nu^3).
```

  `lambda` increases along the physical future-directed photon from source to
  observer. A backward `q=-k` trace must either reverse its stored segments or
  use the algebraically equivalent near-to-far foreground-transmittance form;
  applying the ordinary recurrence directly in near-to-far order is forbidden.
  In both forms the physical transfer increment is positive. Exact units,
  frames, constant-slab limits, and refinement gates are frozen in
  `covariant_unpolarized_transfer_reference_v1.md`.

- Static emitter/static observer reference cases should give `g ~= 1` under the
  stated geometry.
- Approaching and receding disk sides must differ because of the velocity and
  redshift model, not because of a screen-space brightness multiplier.

L3 GRMHD postprocess:

- The snapshot path, simulation family, variables, units, and coordinate mapping
  must be named.
- Synthetic or surrogate flow fields must be labeled as surrogate.
- Missing temperature, electron thermodynamics, magnetization, or opacity
  mappings must be listed as limitations.
- A production-active transfer candidate is not automatically an L3 scientific
  promotion. Its runtime metadata must name the exact admitted metric, source
  provenance, coefficient frame/units, electron domain, observer-time model,
  frequency/polarization scope, and incident-boundary condition. Explicit
  activation must fail before output outside that domain; automatic selection
  may fall back only with the candidate function constant visibly disabled.
- Image-level L3 promotion additionally requires an evolved, checksum-frozen
  snapshot rendered with the same physical scaling, electron closure,
  frequency, observer, and raw diagnostics in at least one independent GRRT
  implementation. A synthetic fixture, an isolated external coefficient
  function, or internal refinement alone cannot establish absolute flux or
  external image equality.

### Local MRI HDF5 Admission Policy

- A readable file or plausible dataset name is not MRI provenance. External
  shearing-box HDF5 requires exactly one canonical scientific identity,
  embedded in `mri_scientific_identity_v1` or supplied by an adjacent
  SHA-256-bound `.mri-identity.json` sidecar.
- The identity must declare the run/code/equations/geometry/grid/boundaries/
  initial conditions and exact local co-rotating `B_x`/`B_y` component
  semantics. Frame time/orbit/snapshot identity is separate; temporal stacks
  may contain only one canonical run identity and series.
- External activity is derived only as `max(-B_x B_y,0)` and is a structural
  diagnostic, not dissipation, emissivity, or T_eff. Radiative T_eff requires
  an additional explicit photosphere, opacity, unit, and thermodynamic-closure
  declaration that agrees with the HDF5 payload.
- Preparation must read an immutable verified copy and recheck the original
  source stamp and SHA-256 before atomic publication. A scientific renderer
  command receives only the validated content-addressed atlas/stack, never raw
  MRI HDF5.
- A local shearing box supplies no global radius/azimuth phase. Tiling,
  Fourier phase synthesis, analytic shear winding, copied velocity phase, or
  any renderer-generated swirl must remain absent and must not be described as
  global MRI morphology.

## Forbidden Physics Shortcuts

- Arbitrary scientific-mode brightness multipliers.
- Fake color remapping in the physics core.
- Image-space shadows used to hide geodesic, source, or optical-depth errors.
- Procedural texture reported as turbulence from real GRMHD data.
- Presentation bloom/glare used to create missing plasma structure.
- Changing disk density, emissivity, opacity, hit logic, redshift, or optical
  depth from an interpreter branch.

## Source Model Documentation Contract

Every recommended source model must document:

- assumptions
- inputs
- outputs
- units and coordinate conventions
- known limitations
- allowed render modes
- required diagnostics
- validation scenes
- forbidden hacks

Legacy source models may remain available for reproduction, but must be labeled
legacy and must not be promoted as current science without a new contract.
