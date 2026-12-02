# Paper-Grade End-to-End Acceptance

Status date: 2026-07-28 (Asia/Seoul)

## Purpose

The project target is a black-hole simulation whose *declared, bounded
scientific claims* can be defended with equations, units, conserved
quantities, numerical convergence, and independent-code comparisons.

`paper-grade` is not a global appearance preset. It is an admission state for
one exact product, resolved configuration, source model, observer model,
observable, and evidence bundle. No successful subsystem test promotes another
subsystem, and no beauty image is evidence.

The current branch is **not** admitted as an end-to-end scientific simulator.
Its only implemented admission candidate is
`analytic-thin-schwarzschild-static-v1`, and even that candidate remains
closed until every required evidence report and post-render invariant/result
attestation exist. Frozen Release products and selected actual-Metal
observer/camera runs exist, but they do not by themselves satisfy the
candidate's complete evidence bundle.

The 2026-07-28 default-off Cartesian-KS event-certificate integration is newer
than those frozen runtime products.  Its current source compiles, but it has
not executed on the current host because Metal pipeline initialization still
fails with `MTLCompilerService` error 141.  Earlier V2 Blacklight and
Apple-GPU trajectory passes predate the certificate integration and are
predecessor evidence only.

## Non-Negotiable Boundary

```text
spacetime + source + transfer + observer worldline
    -> invariant physical radiance and diagnostics
    -> camera/sensor interpretation
    -> optional cinematic presentation
```

Camera exposure, bloom, tone mapping, grading, procedural texture, and
screen-space effects may not repair a physical result. A source emissivity,
temperature, opacity, or branch fraction may not consume observer direction,
redshift, path length, camera profile, or presentation state.

## Claim Bundles

| Bundle | Scientific claim allowed after admission | Required independent family |
| --- | --- | --- |
| `GEO-S-1` | Schwarzschild null trajectories and terminal events in the declared observer/image domain | analytic solutions plus Gyoto or another independent geodesic code |
| `GEO-KS-1` | Signed-spin Kerr null trajectories, horizon crossing, escape, and earliest disk event in horizon-regular coordinates | at least two of Gyoto, SIM5, grtrans/geokerr, Blacklight |
| `OBS-1` | Event-local camera tetrad, aberration, transported attitude, apparent roll, and shutter worldline | Gyoto plus Motion4D or an equivalent independent transport implementation |
| `NT-1` | Finite-annulus Page--Thorne/Novikov--Thorne source flux and observer spectrum under the exact declared taper and limb law | SIM5 local flux plus KERRBB or an independent Gyoto/SIM5 end-to-end spectrum |
| `RT-I-1` | Covariant unpolarized transfer of Stokes I with declared coefficient frame and units | analytic slabs plus IPOLE, Blacklight, or grtrans on a common snapshot |
| `RT-POL-1` | Parallel-transported Stokes I,Q,U,V including declared Faraday terms | IPOLE and one additional polarized GRRT implementation |
| `RR-1` | Returning-radiation landing, capture/escape, proper energy deposition, and multi-bounce ledger | Cunningham/KERRBB-class transfer results plus an independent geodesic implementation |
| `GRMHD-1` | Physical-unit postprocessing of one checksum-frozen evolved GRMHD snapshot | Blacklight/IPole/grtrans common-snapshot image, flux, spectrum, optical-depth, and terminal comparison |
| `MRI-LOCAL-1` | Local shearing-box statistics for the exact HDF5 solve and grid | source-code/run provenance plus resolution and temporal convergence |
| `MRI-GLOBAL-1` | Global non-axisymmetric MRI morphology | evolved global GRMHD data; a local box may never satisfy this bundle |
| `CAM-1` | Finite-aperture irradiance and a fully specified ideal sensor | pbrt or an analytic optical reference |
| `CAM-MEASURED-1` | Named real-camera output | measured lens, sensor response, noise, and calibration data |

## Required Evidence Per Bundle

Every admitted bundle must contain all of the following, content-addressed and
bound to one exact Release executable, metallib, source aggregate, packed ABI,
and resolved configuration:

1. Equations, metric signature, coordinate chart, affine/sign convention, and
   dimensional-unit map.
2. An exhaustive terminal ledger for every primary and subray.
3. Per-ray or per-step invariant summaries appropriate to the model:
   `k_mu k^mu`, conserved-energy/angular-momentum/Carter drift, timelike
   observer normalization, and transfer non-negativity.
4. Three-level convergence with the refinement axes named separately.
5. At least one independent executable or primary tabulation, pinned by source
   revision and artifact hashes.
6. Absolute, un-fitted observables. Peak normalization, fitted gain, post-hoc
   color correction, or image registration must be declared and cannot support
   an absolute claim.
7. Mutation controls proving that a sign error, stale product, wrong unit,
   omitted event, observer-dependent source, and altered comparator are
   rejected.
8. A fresh post-render result manifest that re-hashes all raw outputs, records
   actual device/function-constant identity, and is independently verifiable.

## End-to-End Energy Ledger

For every admitted source cell or annulus:

```text
F_accretion
  = F_body + F_skin + F_corona + F_advected

emitted
  = escaped + captured + returned + unresolved
```

`unresolved` must be exactly zero for an admitted result. Each spectral branch
must satisfy

```text
integral_0^infinity F_nu,i dnu = F_i .
```

Visible RGB luminance is not a bolometric energy ledger. Returning-radiation
transfer must include the declared proper-time, redshift, solid-angle/Jacobian,
and comoving proper-area factors rather than a single visual multiplier.

## Observer And Camera Contract

The physical observer is a normalized timelike worldline plus transported
orthonormal tetrad. Local photon directions are launched in that tetrad.
Apparent black-hole/disk rotation caused by camera motion must arise from
aberration and tetrad transport, never a screen-space rotation.

The sensor receives physical spectral irradiance. Exposure, aperture,
diffraction, shot/read noise, CFA response, ADC, display mapping, and cinematic
effects are downstream interpretations. A result may claim a real camera only
after measured calibration; otherwise it must name the exact idealized sensor.

## Current Admission State

| Area | Current state | Blocking fact |
| --- | --- | --- |
| Schwarzschild geodesic/reference skeleton | the v10 frozen Release product passes a 192x128 finite-observer Gyoto comparison with zero hit/terminal mismatches over 15,966 common hits and a separate 384x256 production terminal-validity guard | the renderer spectral shader, post-render null telemetry, and signed result attestation are not yet bound into the same external bundle |
| Kerr production | the current source wires the default-off, source-free Cartesian-KS primary candidate to a horizon/escape-only event path: outward-binary32 Bernstein root-free proof, constant-storage global strict-monotonicity fallback at target depth 42 through maximum depth 48, and fresh K-aware fractional DP5 commitment. The exact-rational 18-fixture oracle and refreshed 62-fixture binary64 KS reference pass their scoped gates. Earlier V2 Blacklight primary-candidate and 106-row Apple-GPU trajectory reports remain useful predecessor passes | the certificate encloses only the represented binary32 cubic-Hermite position surrogate, not the continuum geodesic; disk/source events are absent; the V2 reports predate this integration; source-current actual-GPU execution and live renderer branch reachability are pending because of `MTLCompilerService` error 141; default production worldlines/primary rays remain on the legacy path and no broad KS cutover is admitted |
| Analytic NT source | local flux/luminosity agree with pinned SIM5, and the v10 192x128 Schwarzschild/static finite-observer Gyoto+SIM5 comparison has zero topology mismatch, `1.25e-5` maximum relative `g` error, and `6.21e-5` integrated-energy-spectrum difference without fitted normalization | the compared spectra are reconstructed from exported collision primitives using one common independently checked binary64 radiometry path; the production spectral shader, signed Kerr, moving observer, returning-radiation, and volume-transfer spectra remain unpromoted |
| Returning radiation | orbit normalization and event/landing regressions repaired | proper transfer kernel and publication-grade multi-bounce energy ledger remain experimental |
| Intrinsic source independence | static/mutation gates pass; direct CLI presentation, camera, and inclination no longer synthesize an intrinsic realism profile, while GUI source manifests continue to pass one explicitly | profiles 2--6 and precision-cloud paths still require full event-local source cleanup or explicit surrogate isolation; profiles 5/6 remain phenomenological and excluded |
| MRI HDF5 | v10 Release HDF5 auto-preparation/cache/warm-serve passes; GUI-equivalent Play completes 12 frames at 90.88 FPS median, the face-on no-generated-swirl guard has global `m=1..4` power `0.008979`, certified one-point `T_eff` changes produce three distinct raw-radiance frames, and cached versus forced retrace radiance/CollisionInfo64 are byte-identical with a 42.01x speedup | the active bootstrap mapping is deliberately axisymmetric and provides no global morphology; its Play animation is a source/radiative-bridge demonstration, not an evolved MRI solve, and a historical `MTLCompilerService` startup failure still prevents claiming universal host-startup reliability |
| GRMHD | data/visualization and several unit/closure diagnostics exist; calibrated local transfer no longer consumes integrator substep length and the unsupported local Compton boost is exactly one; the pinned IPOLE/Symphony Dexter coefficient agrees with the actual Metal helper to `2.55e-6` over 31 common evaluated rows; a byte-attested pristine IPOLE/Blacklight public-snapshot package is deterministic; the v11f project probe repeats exactly with 256/256 physical terminals | cross-code identity still fails before numeric project scoring because electron-density/constants, complete coefficient/domain policy, native FMKS query versus cylindrical resampling, boundary orientation, terminal/source maps, optical depth, pixel solid angle, and Jy outputs differ; pristine IPOLE/Blacklight themselves differ by 27.64% in flux; no column-aware Compton solver or promotable common-snapshot absolute GRRT agreement exists |
| Observer motion | a source-current Release product has passed production tetrad/worldline/shutter readbacks and a pinned Motion4D comparison for the declared exterior circular/accelerated corpus; `OBS-NT-MOVING-1-PREP` additionally gates event-local Doppler, aberration, solid-angle, and spectral invariants without altering the source | a common moving-observer Gyoto ray/SIM5 spectrum and horizon-regular KS observer plus photon path remain open; the current Motion4D comparison is exterior BL only |
| Camera | ideal pinhole, absolute spectral electron ledger, ideal-sensor, and diffraction-energy tests pass in their declared scopes; pristine Blacklight's Cartesian-KS event, observer, screen axes, normalization, and all 256 pixel launches now agree with the opt-in Metal camera kernel, with five convention mutations detected | the validated Blacklight comparison is an opt-in zero-aperture launch, not the default production camera; production finite aperture and measured lens/sensor calibration remain open |
| Release/product execution | v11f remains the latest complete frozen arm64 safe-precise Release/metallib/pair-manifest runtime bundle for its named scopes. The newer KS certificate source passes safe-precise Metal compilation with the probe enabled and disabled | v11f predates the new certificate integration; the current host again fails Metal runtime pipeline initialization with `MTLCompilerService` error 141, so no source-current Apple-GPU or live renderer pass exists for the new path; the signed evidence/publication workflow remains closed |
| Admission/signing | fail-closed candidate gate exists | evidence execution bundle and signing path are deliberately closed |
| Post-render attestation | admitted runs now write CollisionInfo64 and HDR32 from the first byte into a private same-device attempt, retain descriptor identity, scan persisted terminal/radiance semantics, and emit only an incomplete journal | no current-host full GPU transaction has run; the preview encoder remains path based; null telemetry, device identity, content-addressed seal, and result signature are absent |

## Required Execution Order

1. Keep the default scientific ledger `BLOCKED`.
2. Complete and externally validate the narrow Schwarzschild/NT/static-observer
   bundle.
3. Add immutable post-render invariant and result attestation.
4. Add a bounded, serialized recovery path for the identified
   `MTLCompilerService` startup failure and rerun every required test against a
   source-current frozen Release product. Preserve both the successful and
   failed launch records; one successful retry does not establish repeatable
   host stability.
5. Admit horizon-regular signed Kerr as a separate bundle.
6. Admit moving observers separately from static-observer radiance.
7. Admit unpolarized transfer before polarized transfer.
8. Admit one physically scaled GRMHD snapshot before making any general GRMHD
   claim.
9. Keep local MRI diagnostics distinct from global MRI morphology.
10. Add finite-aperture and measured-camera bundles only after raw physical
    radiance remains unchanged.

Passing this sequence permits only the union of the explicitly signed bundles.
It never creates an unrestricted “scientifically correct in all situations”
claim.
