# Returning Radiation V1 (Experimental Disk Self-Irradiation)

Date: 2026-07-26

Branch: `disk-physics-improvement`

## Goal

Replace the compose-stage phenomenological RGB multiplier with an inspectable
CPU Kerr-geodesic experiment. The current implementation is **not yet promoted
as a first-principles scientific transfer**. Invariant gates, an independent
SIM5 ray comparison, and the circular-orbit portion of Cunningham's
radius-resolved transfer tables now pass. Plunging-flow and common-observer
energy-ledger validation remain incomplete. The code now has a radius-resolved
*internal* multi-generation recurrence, but it has not been benchmarked against
an independent multi-bounce reference. Every default path keeps it off.

## 2026-07-11 audit correction

- Circular-orbit `u^t` is now normalized directly from the Kerr metric; the
  previous closed form omitted its numerator for nonzero spin.
- Signed spin is preserved, including retrograde configurations.
- Received bundle power uses `g^2` for photon-energy and arrival-rate shifts
  under the current emitted-proper-power definition.
- A non-positive/non-finite emitter-to-receiver contraction or `g^2`
  coefficient is classified as `invalidTransferFraction`; it is never replaced
  by a positive redshift floor.
- Emitter and landing annuli use comoving proper area from the spatial
  projector rather than `2*pi*r*dr`.
- Equatorial crossings inside the ISCO or outside the finite disk no longer
  count as capture/escape; integration continues to a real horizon/disk/escape
  outcome.
- The geodesic integrator now uses Carter-separated radial/polar potentials in
  Mino time, adaptive RK4 step doubling at `1e-11` local relative error, and a
  constraint-preserving projection whose correction is explicitly gated.
- The former global-return-fraction geometric multi-bounce closure has been
  replaced by a radius-resolved transfer-matrix recurrence. The landed radial
  distribution and `g^2` power kernel are retained at every generation.
- The former `10^-3` NT-flux floor and `E<=2` temperature cap have been removed.
  The additive reprocessed flux is retained directly; only the multiplicative
  LUT value at bins with exactly `F_NT=0` is explicitly extrapolated in log
  radius. Consequently the feature still stays experimental and default-off,
  but those two numerical guards no longer alter its scientific power result.
- The equatorial departure gate is now numerical (`1e-8` rad), rather than the
  former physical-looking `0.05` rad cut. The prior-step crossing gate already
  suppresses the launch point; a finite angular excursion incorrectly discards
  shallow rays from a razor-thin Cunningham transfer kernel.
- Accepted RK states are now audited for null-Hamiltonian and Carter drift
  **before** the small separated-potential projection. Projection therefore
  cannot make a drifting raw step look conserved.
- Horizon capture is the bracketed dense-output event `r=r_+`, not the former
  numerical excision `r=1.001 r_+`. Disk landing and escape likewise use
  bracketed cubic-Hermite dense output, and the earliest terminal candidate in
  an accepted step wins. A disk-free equatorial crossing remains non-terminal.

## What was wrong before

`comp_precision_returning_radiation_factor` (removed) multiplied final RGB in
the compose stage by a hand-shaped factor (spin heuristic x inner-weight x
bending proxy), gated to `FC_PHYSICS_MODE == 2` only. That is physics faked in
the interpreter — exactly what `07_physics_contract.md` forbids ("changing …
emissivity … from an interpreter branch") — and it was invisible to the
scientific thin/thick modes.

## Physics model

- Disk: equatorial plane, r in [r_in, r_out], emitting the Page-Thorne NT flux
  F_NT(r) (Swift port `ReturningRadiation.ntFluxShape` mirrors the Metal
  `disk_nt_flux_shape`).
- For emitters on a log-r grid, photons launch over the comoving upper
  hemisphere (Lambertian flux weighting), with conserved (E, L) and momenta
  built from the exact circular-geodesic emitter tetrad.
- Each photon integrates the non-equatorial Kerr geodesic using the separated
  Carter equations in Mino time with adaptive RK4 step doubling until it
  re-crosses the equatorial plane inside the disk (**returned**; received power
  currently carries g^2), crosses the horizon (**captured**), or reaches the
  outward escape boundary (**escaped**).
- Classification ledger: returned + captured + escaped + invalid = 1. The
  production benchmark has invalid = 0 and closes the ledger to `4e-14`.
- `returningFraction` is the emitted-power share whose rays re-hit the disk;
  `returnedIncidentPowerFraction` is the landed proper-power share after the
  transfer's `g^2` factor. These are deliberately separate diagnostics.
- The first generation builds two projections of the same radius-resolved
  operator `K`: an emitter-bin matrix used for re-emission and an output-bin
  matrix used for the LUT. Both matrices include the landing `g^2` factor and
  conserve each column's deposited power to floating-point tolerance.
- With primary proper-power vector `S_0`, each generation is
  `I_n = K S_(n-1)` and `S_n = epsilon I_n`. Here
  `epsilon = --disk-returning-rad` in `[0,1]` is specifically the fraction of
  landed incident power that is locally thermalized and re-emitted into the
  same Lambertian thermal branch. The remainder `1-epsilon` is not silently
  recycled; reflection, advection, and nonthermal reprocessing are outside this
  model.
- The local result is
  `F_tot(r) = F_NT(r) + sum_n S_n(r)/A(r)`, followed by
  `T_tot/T_NT = (F_tot/F_NT)^(1/4)` wherever `F_NT>0`. Output-node control
  volumes use half log-radius widths at both endpoints, so they partition
  `[r_in,r_out]` rather than counting two full endpoint annuli.
- `Result.generations` records emitted, returned-path, landed incident,
  reprocessed, captured-path, escaped-path, and invalid-path power for each
  requested bounce, all normalized by primary emitted proper power. These local
  proper-power path ledgers are useful internal diagnostics; they are not a
  common-observer energy-at-infinity ledger.

Units: geometric M = 1 in the transfer (massLen = rs/2); the packed LUT header
stores meters to match the shader's radii.

### Current production-sampling diagnostics

These values use the packed-LUT quadrature (48 emitters x 10 polar x 14
azimuth samples per hemisphere sign), `r_out=40M`, and one bounce.

| spin | returned paths | incident power / emitted | captured | escaped |
|------|----------------|--------------------------|----------|---------|
| -0.9 | 1.006% | 1.020% | 0.430% | 98.564% |
| 0.0 | 1.776% | 1.818% | 0.901% | 97.322% |
| 0.9 | 7.513% | 8.374% | 5.279% | 87.208% |
| 0.99 | 17.022% | 23.821% | 12.002% | 70.976% |
| 0.9981 | 25.467% | 46.152% | 16.365% | 58.167% |

All sampled rays had zero invalid weight. In the current production-versus-dense
spin matrix, the worst production-grid **pre-projection** normalized
null-Hamiltonian residual was `2.07e-8` and Carter drift was `7.57e-11`; both
remain below the explicit `1e-6` and `1e-5` gates. Projection correction is
separately recorded and must remain below `1e-4`.

### External geodesic and radius-resolved benchmarks

The independent SIM5 library was used for a ray-by-ray check at spins 0.5,
0.9, and 0.99. Of 189 rays, SIM5 supported 181 (its position inverter
explicitly rejects eight `GEOD_TYPE_RR_BH` bound rays). All 181 supported rays
matched the returned/captured/escaped classification. For 32 returned pairs,
the maximum relative landing-radius error is `1.75e-7` after the dense-output
event correction. SIM5's `geodesic_follow` helper itself stops inward
trajectories at `1.01 r_+`; capture agreement is therefore an independent
terminal-trajectory classification check, not an exact-horizon event-location
benchmark. Exact `r=r_+` event handling is covered by the internal
mutation-controlled event gate.

Cunningham (1976) Tables 1--3 were also compared directly using the paper's
isotropic receiver-sky transfer integral (equation 7a), with 50,000
deterministic low-discrepancy directions per receiver radius. Only cells whose
emitter and receiver are both outside `r_ms` are scored: the current renderer
does not implement Cunningham's plunging-gas four-velocity. Weak table cells
with `Tf < 0.05` are excluded from percentage-error scoring.

| spin | scored cells | median relative error | p90 | maximum |
|------|-------------:|----------------------:|----:|--------:|
| 0.9 | 16 | 2.74% | 8.19% | 9.67% |
| 0.99 | 36 | 2.28% | 8.38% | 12.59% |
| 0.9981 | 49 | 2.33% | 9.01% | 12.29% |

These gates are reproducible with:

```bash
python3 scripts/benchmark_returning_radiation_sim5.py
python3 scripts/benchmark_returning_radiation_cunningham.py
python3 scripts/validate_returning_radiation_events.py
```

SIM5 is cloned under `/private/tmp` when absent; benchmark reports are also
written there. The Cunningham table values in the script were transcribed and
visually checked against the rendered ADS PDF.

The official HEASARC XSPEC 12.15.1 KERRBB model supplies a supplementary
spectral-trend check (`rflag=0` versus `rflag=1`, 45 degree inclination,
10 solar masses, `Mdd=1`, `f_col=1.7`, isotropic emission):

| spin | KERRBB energy-flux ratio | KERRBB 0.2--0.5 keV | KERRBB 3--10 keV | Swift local flux ratio |
|------|--------------------------:|--------------------:|-----------------:|-----------------------:|
| 0.9 | 1.0606 | 1.0498 | 1.0814 | 1.0826 |
| 0.99 | 1.1349 | 1.1068 | 1.1626 | 1.2357 |
| 0.9981 | 1.2036 | 1.1481 | 1.2498 | 1.4200 |

Both models strengthen monotonically with spin, and KERRBB hardens the high
energy band more than the low energy band. The last column is intentionally
not fitted to KERRBB: it is local emitted power before this renderer's observer
transfer, whereas KERRBB is a fully observer-transferred X-ray spectrum. This
is a direction/hardening gate, not an equality benchmark. Reproduce it after
installing the official XSPEC package and `kerrbb.fits` under a HEASoft prefix:

```bash
python3 scripts/benchmark_returning_radiation_kerrbb.py \
  --xspec-prefix /path/to/xspec-environment
```

### Integrated trend and internal quadrature benchmark

Cunningham (1976) Table 6 gives isotropic returning-included *effective
luminosity efficiencies* of 0.0049, 0.0365, and 0.2421 at spins 0, 0.9, and
0.9981. Those efficiencies are not the same observable as the incident-power
fractions above, so they are used only as an independent spin-trend check. Both
increase monotonically with spin. A direct numeric equality claim would be
invalid.

Against a denser 72 x 14 x 20 quadrature, the production result differed by:

| spin | returned-path relative error | incident-power relative error |
|------|------------------------------|-------------------------------|
| 0.0 | 0.84% | 0.25% |
| 0.9 | 1.63% | 2.61% |
| 0.9981 | 0.27% | 5.36% |

Reproduce both gates with:

```bash
python3 scripts/audit_returning_radiation_transfer.py --full
python3 scripts/benchmark_returning_radiation_convergence.py
BH_DERIVED_DATA_PATH=/private/tmp/BlackholeP0DD \
  python3 scripts/validate_returning_radiation_render.py
```

Reports are written outside the repository under `/private/tmp`.

Primary references:

- Cunningham, *Returning Radiation in Accretion Disks Around Black Holes*
  (1976): <https://adsabs.harvard.edu/pdf/1976ApJ...208..534C>
- Li et al., *Multi-Temperature Blackbody Spectrum of a Thin Accretion Disk
  around a Kerr Black Hole* / KERRBB (2005):
  <https://arxiv.org/abs/astro-ph/0411583>
- Official HEASARC KERRBB model page:
  <https://heasarc.gsfc.nasa.gov/docs/software/xspec/models/kerrbb.html>

### Superseded pre-audit numbers

| spin | returned | captured | escaped | sum |
|------|----------|----------|---------|-----|
| 0.0  | 2.23%    | 1.24%    | 96.53%  | 1.000 |
| 0.6  | 3.78%    | 2.25%    | 93.98%  | 1.000 |
| 0.9  | 6.83%    | 3.84%    | 89.34%  | 1.000 |
| 0.998| 14.09%   | 6.44%    | 79.47%  | 1.000 |

The table above was produced with the incorrect nonzero-spin orbit frame and
ISCO-crossing capture rule. It is retained only as historical output and must
not be cited as validation. Current validated evidence is limited to the
compiled Swift circular-orbit normalization grid:

```bash
python3 scripts/validate_returning_radiation_orbit.py
```

This gates `|u_mu u^mu + 1| < 1e-10` across signed spin and radius samples.

## Implementation

- [Blackhole/Sources/Core/Physics/ReturningRadiation.swift]: geodesic
  transfer + `packedProfile` (16-sample log-r LUT over [r_in, r_out]; the first
  bin — exactly on the zero-torque edge where F_NT→0 makes the ratio ill-posed
  — is represented by log-r extrapolation of its finite neighbours, without a
  flux floor or hard temperature cap). The same file builds and iterates a
  radius-resolved landed-power matrix for every requested bounce.
- ABI: `PackedParams` / Metal `Params` grew a 5-field tail
  (`returnRadEnabled`, `returnRadRInM`, `returnRadInvLogSpan`, pad, 4x float4
  LUT), size 688 → 768; `--validate-packed-abi` updated and green.
- Profile computed once in `ParamsBuilder.build` after the accretion-model pack
  step; diagnostics on stderr:
  `returning-radiation: phi=… captured=… peakE=…` and the full `E(r) LUT` line
  (the pre-interpreter inspectability hook).
- Metal: `disk_returning_rad_enhancement` (disk_models.metal) evaluates the
  LUT (linear in log r; r < r_in → exactly 1, the plunge region's returned flux
  is outside this razor-thin receiving surface and is not deposited there).
  Applied **inside each temperature producer exactly once**: `thin_teff`, the
  precision branch of `disk_teff_thin_nt`,
  `disk_teff_legacy`, `disk_teff_thick` (outside-ISCO branch), and the
  `disk_visible_teff` wrapper — so every consumer (trace surface hits, compose
  photosphere, visible reference backbones) inherits one consistent T_tot.
- Compose fake deleted (definition + 5 call sites).
- Policy (`AccretionModel.swift`): explicit `--disk-returning-rad` requests an
  experimental audit run, but the LUT is packed only when null-Hamiltonian and
  Carter-drift gates pass. Current invariant gates pass, so an explicit request
  may pack the correction; any future failure still fails closed. Defaults are
  **0 in every mode**. GRMHD mode remains out of scope.
  `AccretionModel.swift` still contains a legacy `>1 uses geometric closure`
  warning string; it is stale integration text, not the transfer implemented
  here, and should be removed in the policy integration ticket.

## Verification

- PASS: compiled Swift `OrbitFrame` normalization for 25 signed-spin/radius
  samples; maximum observed residual is recorded by
  `validate_returning_radiation_orbit.py`.
- PASS: default-off policy and explicit experimental warnings.
- PASS: production sampling over signed/high spin: zero invalid weight, ledger
  closure, pre-projection null-Hamiltonian, pre-projection Carter-drift, and
  projection-correction gates.
- PASS: `validate_returning_radiation_events.py`: mutation-controlled source
  ordering audit, cubic-Hermite root accuracy, rejection of unbracketed roots,
  exact `r=r_+` capture radius, and captured-ray invariant gates.
- PASS: production-vs-dense quadrature benchmark and Cunningham monotonic
  spin-trend comparison.
- PASS: `validate_returning_radiation_multibounce.py`: frozen post-event-fix
  one-bounce path/incident/capture/escape scalars, exact synthetic
  1/2/3/4-generation recurrence, actual
  generation-chain identity, nonnegative finite arrays, directional ledger,
  transfer-column closure, proper-area reconstruction, and coarse-to-production
  quadrature gates. At spin 0.9 the radius-resolved four-bounce flux differs by
  1.60% in relative L1 from the superseded global geometric construction,
  confirming that radial information is actually propagated.
- PASS: independent SIM5 ray classification and returned-ray landing radius.
- PASS: Cunningham Tables 1--3 radius-resolved transfer function in the
  circular-emitter/circular-receiver domain outside `r_ms`.
- PASS: official HEASARC XSPEC 12.15.1 KERRBB returning-radiation spin trend
  and high-energy spectral hardening (trend scope only, not exact equality).
- PASS: scientific-linear float4 off/on render at spin 0.9: identical depth,
  finite radiance, integrated luminance ratio 1.01737, median pixel ratio
  1.01603, and p95 ratio 1.01984.
- PASS: ABI and renderer build/smoke gates when run for the current branch.
- NOT YET VALIDATED: Cunningham's plunging-gas domain, an *independent external*
  reprocessed multi-bounce transfer benchmark, and a full
  emitted/escaped/captured/returned common-observer energy ledger. These remain
  promotion blockers; the internal recurrence test is not a promotion claim.

## Observations / limitations

- In auto-exposed presentations the smooth few-percent enhancement is largely
  absorbed by the exposure solve (a global-scale change is exactly what auto
  exposure normalizes); the physical signal lives in the raw radiance and in
  fixed-exposure/legacy renders. This is correct behavior, not a missing
  effect.
- The transfer redistributes the *locally emitted* NT flux; it does not yet
  re-lens the returning bundle's arrival direction into the observer image
  (no secondary-image contribution), and lands energy in the equatorial plane
  only (razor-thin approximation, numerical excursion threshold `1e-8` rad).
- E(r) is derived from the NT flux shape; applying it to the parametric /
  slim visible backbones is a bounded approximation (documented at the
  `disk_visible_teff` wrapper), off by default.
- At an exact zero-torque bin `F_NT=0`, additive returned flux remains defined
  but the multiplicative ratio `T_tot/T_NT` does not. The stored additive
  `reprocessedFlux` is the scientific quantity there; the finite 16-value GPU
  representation uses explicit log-radius extrapolation only for that ratio.

## Reproduce

```bash
python3 scripts/validate_returning_radiation_events.py
python3 scripts/benchmark_returning_radiation_sim5.py
python3 scripts/validate_returning_radiation_multibounce.py
xcodebuild -scheme Blackhole -configuration Release -derivedDataPath /tmp/DD build
BIN=/tmp/DD/Build/Products/Release/Blackhole
"$BIN" --validate-packed-abi
# physics + LUT diagnostics on stderr:
"$BIN" --disk-mode thin --disk-physics precision --metric kerr --spin 0.9 \
  --camX 0 --camY -14 --camZ 2.5 --fov 55 --width 32 --height 20 \
  --presentation scientific --look linear --background off \
  --disk-returning-rad 1 --dump-packed-params /tmp/pp.bin --output /tmp/pp.png
# inert-off byte gate:
BH_DERIVED_DATA_PATH=/tmp/DD ./Blackhole/run_pipeline.sh --preset interstellar \
  --width 220 --height 140 --no-build --output /tmp/guard.png
md5 -q /tmp/guard.png   # expect e0066d3fbd2784f98d8806cad3b3cf0c
```
