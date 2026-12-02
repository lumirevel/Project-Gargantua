# Source Model Registry

The public renderer surface is intentionally small. Source formation is selected
with:

```bash
./Blackhole/run_pipeline.sh \
  --source-model canonical-visible-disk-v1 \
  --presentation scientific \
  --quality preview
```

Use `--presentation scientific|eye|cinema` to choose the observer/display layer.
Presentation modes must not change the accretion source morphology. In
particular, `scientific` means a linear audit presentation; it does not promote
a surrogate or diagnostic source into a reference model.

## Recommended Public Source Models

| Source model | Role | Scientific status |
| --- | --- | --- |
| `canonical-visible-disk-v1` | Physics-informed visible surrogate | Analytic visible body plus phenomenological hot skin/corona; non-bolometric and not a scientific disk solution |
| `slim-disk-visible-v1` | Parametric slim-inspired visible surrogate | Prescribed flattened temperature/thickness profile; not a solved slim-disk energy, inflow, or vertical-structure solution |
| `volumetric-visible-disk-v1` | Analytic LTE-gray participating-medium surrogate | Finite-step transfer through a prescribed atmosphere; not evolved MRI, hydrostatic structure, or slow-light source evolution |
| `cinematic-physical-disk-v1` | Cinematic visible surrogate | Profile-6 procedural source for camera/cinema exploration; non-bolometric and not a scientific disk solution |
| `physics-constrained-cinematic-disk-v1` | Physics-informed cinematic surrogate | Profile-6 constrained search target; non-bolometric and not a scientific disk solution |
| `thin-disk-visible-reference` | Clean reference | Analytic thin-disk visible photosphere, no procedural/GRMHD texture |
| `static-transfer-reference-v1` | Transfer diagnostic | Motionless Schwarzschild thin-disk transfer fixture; source orbital/radial/turbulent motion disabled |
| `grmhd-surrogate-disk-v1` | Synthetic surrogate | Deterministic GRMHD-like preview; not real evolved GRMHD data |
| `mri-shearing-box-disk-v1` | Data-backed local-statistics diagnostic | Axisymmetric one-point moments from a local stratified shearing box over the analytic thin-disk backbone; no disk-wide phase or morphology is inferred, and the bundled bootstrap is not a converged MRI calculation |
| `grmhd-hot-flow-diagnostic` | GRMHD structure diagnostic | Optically thin hot-flow/synchrotron-like diagnostic, not the default human-visible disk |
| `grmhd-temperature-flow-diagnostic` | GRMHD thermal volume diagnostic | 3D GRMHD visible thermal RT experiment, calibration/data-quality dependent |

The strict RT-COV-1b route is not a new public source-model selector. It is an
opt-in production-transfer candidate attached to a compatible GRMHD diagnostic
source:

| Invocation | Runtime contract | Scientific status |
| --- | --- | --- |
| `--source-model grmhd-hot-flow-diagnostic --grmhd-covariant-transfer on` | `runtime-gated-rt-cov-1b-candidate-v1` | Production-active hot-electron coefficient benchmark only for the host-validated nonzero-Kerr, calibrated exact-vector, finite-positive unclamped electron field, single-instantaneous-observer, fast-light, single-frequency unpolarized Stokes-I, zero-incident-boundary domain. Samples with `sigma>1` are source-excluded first; the pinned Dexter fit is evaluated only at `Theta_e>3` and physical `nu_emit/nu_c>1`, with exact zero coefficients outside that domain. The analytic `n_e=0`, `B=0`, or `sin(theta_B)=0` boundary returns a successful exact zero without evaluating the fit and is not counted as an exclusion. Scientific, full-snapshot, and absolute-flux promotion remain false. |

## Source Model Status Classes

| Status | Meaning | GUI treatment |
| --- | --- | --- |
| recommended | Stable enough for normal source selection. | Show in the main source list. |
| production-candidate | Useful but still requires source diagnostics and validation notes. | Show with candidate labeling. |
| surrogate | Synthetic approximation, not an evolved simulation. | Show with surrogate warning. |
| diagnostic | Intended for debug/validation, not final beauty output. | Show under diagnostics or advanced source list. |
| legacy | Reproduction path. | Show only in legacy/reproduction section. |

The GUI must preserve these labels instead of flattening all source models into
one aesthetic preset list.

## Source Model Contract Matrix

Every public or candidate source model must carry the same documentation
contract. This keeps GUI options from becoming unlabeled image presets.

| Source model | Assumptions | Inputs | Outputs | Known limitations | Allowed render modes | Validation scenes | Forbidden hacks |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `canonical-visible-disk-v1` | Analytic visible thin-disk backbone with bounded phenomenological hot-skin and corona branches. | Metric/spin, visible temperature controls, disk-coordinate heating controls, presentation-independent source parameters. | Physics-informed visible radiance proxy, branch diagnostics, g/beaming-compatible source records. | Not evolved GRMHD; heating is a deterministic surrogate; branch normalization uses visible luminance rather than a bolometric energy ledger. | scientific, eye, camera-raw, camera-rendered, cinema, with scientific output labeled as surrogate. | branch diagnostics, presentation isolation, g/beaming maps, camera-raw sidecar. | No claim of bolometric energy conservation, no observer-dependent heating, no presentation bloom/color grade as source repair. |
| `slim-disk-visible-v1` | A prescribed slim-inspired flattened temperature profile and finite disk thickness are placed on the existing relativistic renderer. | Metric/spin, user temperature normalization, color factor, thickness, and procedural flow controls. | Parametric visible radiance surrogate for sensitivity and presentation studies. | No coupled mdot-dependent trapping radius, surface density, optical depth, radial velocity, vertical equilibrium, or advective energy solve. | scientific only when labeled parametric slim-inspired surrogate, plus eye, camera-raw, camera-rendered, cinema. | source-registry, presentation-isolation, and parameter-sensitivity checks; no slim-solution benchmark claim. | No label of solved slim disk or super-Eddington prediction, no absolute-luminosity claim, and no presentation effect used as physics evidence. |
| `volumetric-visible-disk-v1` | Prescribed analytic density/temperature fields feed an LTE-gray finite-step participating-medium integrator. | Metric/spin, volume optical-depth scale, thickness, cloud coverage, temperature/color, and transfer-step controls. | Analytic LTE-gray surrogate radiance and optical-depth-dependent morphology. | The atmosphere, clumps, and MRI-like variability are phenomenological; path-time phase is not slow-light source evolution; no hydrostatic or MHD solve is performed. | scientific only when labeled analytic LTE-gray surrogate, plus eye, camera-raw, camera-rendered, cinema. | terminal-class, metric-limit, transfer-step, source-registry, and presentation-isolation diagnostics. | No `true volumetric`, evolved-MRI, exact-transfer, hydrostatic, or slow-light claim; no camera effect used to manufacture volume structure. |
| `cinematic-physical-disk-v1` | Non-bolometric profile-6 visible surrogate with stronger but still source-layer disk structure. | Source-model defaults, disk flow controls, visible/temperature controls, camera-independent structure parameters. | Visible disk radiance with bounded physical-looking source morphology. | Branch weights are a visible-luminance proxy, not an accretion-power ledger; it is not a scientific disk solution. | scientific only when explicitly labeled surrogate, plus eye, camera-raw, camera-rendered, cinema. | presentation source matrix, source-model registry, scientific linear comparison. | No absolute energy claim, no post-processing morphology changes, no hiding transfer/geodesic defects. |
| `physics-constrained-cinematic-disk-v1` | Non-bolometric profile-6 search surrogate over constrained source-layer parameters. | PCD density/emissivity/opacity/spiral/clump/hot-crescent controls, disk orbital controls. | Diagnostic source fields plus final radiance for candidate selection. | Surrogate parameter search, not a plasma solve or scientific disk solution; branch weights are not a bolometric ledger. | scientific only when explicitly labeled surrogate, plus eye, camera-raw, camera-rendered, cinema. | low/baseline/high Doppler g-factor maps, presentation source matrix, PCD diagnostics. | No absolute energy claim, no parameter set promoted from beauty image alone, no cinematic effect as validation evidence. |
| `thin-disk-visible-reference` | Clean analytic thin-disk visible photosphere without procedural or GRMHD texture. | Metric/spin, thin-disk temperature and photosphere controls. | Reference radiance for thin-disk transfer and presentation checks. | Simplified source physics; no turbulent structure or evolved plasma variability. | scientific, eye, camera-raw, camera-rendered, cinema. | source matrix, render-mode contract, geodesic/transfer sanity comparisons. | No procedural texture, no GRMHD atlas perturbation, no presentation-side source shaping. |
| `static-transfer-reference-v1` | Motionless Schwarzschild thin-disk transfer diagnostic with source orbital/radial/turbulent motion disabled. | Schwarzschild metric, spin 0, zero orbital/radial/turbulent source controls, thin-disk temperature controls. | Renderer-produced g-factor and beaming maps for a no-flow transfer fixture. | Gravitational redshift and lens geometry remain; this is not a flat-space same-tetrad `g ~= 1` fixture. | scientific, eye, camera-raw, camera-rendered, cinema. | static-transfer renderer fixture, low-vs-orbiting Doppler comparison, g/beaming diagnostics. | No residual asymmetry hidden by tone mapping; no relabeling as a full static-emitter/static-observer proof. |
| `grmhd-surrogate-disk-v1` | Synthetic GRMHD-like preview used for visual/diagnostic iteration. | Surrogate atlas/flow controls and source-model defaults. | Deterministic GRMHD-like visible source preview. | Not real evolved GRMHD data; cannot validate plasma dynamics. | scientific, eye, camera-raw, camera-rendered, cinema. | source registry, GUI labeling, presentation isolation where supported. | Must not be labeled as real GRMHD; no use as paper-grade evidence. |
| `mri-shearing-box-disk-v1` | Axisymmetric one-point statistics from a stratified local MRI shearing box over an unchanged analytic thin disk; an external snapshot may alter `T_eff` only when it explicitly supplies a radiative photosphere, positive temperature, and declared units. | Auto-discovered or explicitly selected real HDF5 shearing-box snapshots, or a schema-v3 float4 atlas stack whose sidecars bind this model, source hash, builder hash, field meanings, units, and simulation provenance. | Cached axisymmetric temperature/activity moments with warm temporal interpolation; the bootstrap keeps the analytic NT temperature exactly unchanged and exposes positive Maxwell-stress only as a diagnostic time series. | A local box measures no disk-wide phase or global morphology. No local spatial phase, velocity texture, cyclic tile, global Fourier mode, or shear winding is mapped. The bootstrap is under-resolved and non-radiative, and interpolation is not an MHD integrator. | scientific only as a labeled local-statistics diagnostic until its separate promotion gates pass; eye, camera-raw, camera-rendered, and cinema remain interpretations of the same source. | HDF5 bridge/auto-prepare/temporal validators, schema/hash/stale-cache gates, low/high-order periodicity negative controls, source registry, GUI matrix, and scientific raw/activity diagnostics. | No procedural missing-data fallback, no canonical/PCD heating overlay, no unrelated GRMHD substitution, no local-box tiling, no renderer-imposed global spiral, no relabeling as global MHD/GRMHD or photospheric brightness, and no presentation effect used to manufacture structure. |
| `grmhd-hot-flow-diagnostic` | GRMHD-native hot-flow/synchrotron-like diagnostic source. | Recognized HARM/KHARMA HDF5 snapshot or diagnostic volume; density/B/emission/absorption/velocity scales. | Known FMKS/MKS inputs are preprocessed into a normal-observer orthonormal velocity and fluid-comoving magnetic field with invariant metadata; renderer output remains diagnostic hot-flow radiance and maps. | Coordinate/primitive preprocessing is covariantly defined for the pinned format, but the default/explicit-off Metal Doppler, pitch-angle, path-transfer, electron-closure, and unit prescriptions are not end-to-end covariant/calibrated. The separately listed RT-COV-1b row is the only strict exception. | scientific only as a labeled diagnostic, plus eye/camera-raw/camera-rendered/cinema for visualization when data is available. | pinned pyharm/iharm/KHARMA primitive-vector invariants, GRMHD coordinate and source-fidelity gates, debug maps, data-backed presentation isolation. | No silent fallback to procedural texture; exact mode rejects unknown producer/chart/AMR/ghost conventions; the public diagnostic rejects source-altering contrast/smoothing; no camera grade used to validate plasma structure. |
| `grmhd-hot-flow-diagnostic` + `runtime-gated-rt-cov-1b-candidate-v1` | Strictly gated scalar GRRT candidate using the accepted Kerr geodesic state, exact source vectors, calibrated scale bridge, and the pinned IPOLE/Symphony Dexter thermal Stokes-I coefficient. | Hash-bound HARM/KHARMA `vol0`/`vol1` and sidecar; nonzero Kerr spin; authoritative `M_BH`, `Mdot`, `mdot_code`, H/He composition and r-beta electron closure; finite positive, unclamped `Theta_e` in every voxel; one observer frequency; a single instantaneous fast-light observer; zero incident far-boundary radiance. | Raw single-frequency unpolarized Stokes-I specific intensity, optical-depth/brightness-temperature diagnostics, complete physical terminal accounting, and separate coefficient-domain/magnetization exclusion ledgers. | This is a hot-electron-domain benchmark, not full-snapshot paper-grade transfer: `sigma>1` is source-excluded first; the Dexter fit is evaluated only for strict `Theta_e>3` and `nu_emit/nu_c>1`, where `nu_c=(3/2)nu_B sin(theta_B)Theta_e^2`. Other finite samples contribute exact `j_nu=alpha_nu=0` without becoming invalid. The analytic `n_e=0`, `B=0`, or `sin(theta_B)=0` limit is a successful exact-zero boundary: it does not invoke the fit and does not enter either exclusion ledger. Validation still uses a synthetic unevolved `a=0.7` fixture; no common evolved nonzero-spin IPOLE/Blacklight/project image or absolute observer-flux equality exists. | Scientific-linear evidence only for the exact gated hot-electron coefficient domain; other presentation layers may interpret the same raw output but cannot enlarge the claim. | `validate_rt_covariant_metal_probe.py`, `validate_rt_covariant_thermal_synchrotron.py`, `validate_rt_covariant_hot_domain_policy.py`, `validate_rt_covariant_dense_output.py`, and `validate_rt_covariant_grmhd_production.py`, including compiled mutations, strict-domain boundaries, three-level segment refinement, terminal accounting, exclusion ledgers, and partial-commit fault injection. | No global `Theta_e` clamp/rejection used to manufacture applicability, no scale knobs, branch/source modifiers, visible/polarized/bundle paths, background, moving-observer acquisition, silent coefficient underflow, partial radiative commit after an invalid sample, or claim of full-snapshot scientific/absolute-flux/external-image promotion. |
| `grmhd-temperature-flow-diagnostic` | 3D GRMHD visible thermal volume RT experiment. | Recognized HARM/KHARMA HDF5 snapshot or explicitly diagnostic converted volume, temperature/emission/absorption controls. | Covariantly preprocessed coordinates/primitive vectors when supported, followed by data-backed thermal visible volume radiance and GRMHD diagnostics. | Snapshot/electron-temperature/opacity/unit calibration and this separate visible diagnostic kernel remain incomplete; preprocessing success does not promote the rendered image to physical GRRT, and visible multi-band mode is outside RT-COV-1b. | scientific only as a labeled diagnostic, plus eye/camera-raw/camera-rendered/cinema when HDF5 data is supplied. | primitive-vector and coordinate invariants, source-fidelity bridge gate, optional GRMHD presentation fixture, raw-radiance/g/beaming/tau diagnostics. | No missing-data fallback disguised as GRMHD; the public diagnostic rejects source-altering contrast/smoothing instead of silently changing the imported fields; no presentation smoothing as physics repair. |

### Low-level disk-mode claim boundary

The compatibility selector `--disk-mode thick` is a **puffed-thin
phenomenological** geometry with prescribed plunge emission and kinematics. It
does not solve vertical equilibrium, radial momentum, optical-depth closure, or
advective energy transport. `--disk-mode precision` is an analysis-oriented
composite surrogate; the name does not establish numerical convergence or
scientific promotion. These low-level IDs remain unchanged for CLI and saved
configuration compatibility.

### GRMHD HDF5 source-fidelity boundary

The public data-backed GRMHD diagnostic sources use a neutral HDF5 bridge in
every presentation mode:

```text
phiContrast.factor = 1
phiContrast.residualSmooth = 0
phiContrast.rzResidualSmooth = 0
sourceFidelity.resolvedPolicy = source-faithful
sourceFidelity.sourceFieldsFaithful = true
```

These conditions mean only that the bridge did not amplify azimuthal residuals
or smooth the imported scalar/vector fields after coordinate conversion and
interpolation. They do not establish physical unit calibration, an electron
closure, or covariant GR radiative transfer. Presentation selection (`eye`,
`camera-raw`, `camera-rendered`, or `cinema`) never relaxes this source rule.
Prebuilt `vol0`/`vol1` inputs on a public diagnostic must carry a matching
`--disk-meta` sidecar; filtered or legacy metadata is rejected before render.

Non-neutral contrast/smoothing remains available only through an explicitly
phenomenological candidate such as `grmhd-visible-disk-skin-candidate` or a
legacy reproduction path. Its metadata must resolve to
`diagnostic-filtered-surrogate` (or `legacy-filtered`), set
`sourceFieldsFaithful=false`, and, for exact HARM primitive vectors, set
`storedVectorSourceFaithful=false`.

### GRMHD `physicalUnitsV1` sidecar

Dimensionless HARM/KHARMA snapshots now receive a host-side unit-provenance
record. The normal diagnostic route is intentionally effortless and safe:
`--disk-grmhd-units auto` records `calibrated=false`, any available `r_g` and
`t_g`, the missing calibration inputs, and `absoluteFluxClaimAllowed=false`.
It never guesses `mdot_code` from a density statistic.

An explicit calibrated sidecar requires all of the following:

- authoritative `--bh-mass` in kg;
- exactly one normalization basis:
  1. one target rate, `--mdot` in kg/s or `--mdot-edd`, together with `--eta`,
     a positive independently measured `--disk-grmhd-mdot-code`, and a
     provenance string naming its measurement surface, time average, and sign
     convention; or
  2. a finite positive direct `--disk-grmhd-rho0-g-cm3`; or
  3. a finite positive direct `--disk-grmhd-m-unit-g` with
     `rho0=M_unit/r_g^3`;
- `--disk-grmhd-composition fully-ionized-h-he` with the v1 composition fixed
  to pure fully ionized hydrogen, `X=1`, so `n_e=n_i`;
- the exact `eht-r-beta-v1` electron closure with explicit positive `R_low`
  and `R_high`, source `gammaFluid`, source-faithful exact HARM primitives,
  and no floors or ceilings; `uToThetae` is forbidden and must be null;
- SHA-256 provenance for the exact vol0/vol1 float4 byte streams. The Swift
  loader verifies both hashes, byte counts, dimensions, canonical paths, and
  the authoritative renderer mass before enabling the calibrated bridge.

The three normalization bases are mutually exclusive. A direct `rho0` or
`M_unit` basis must not carry target-Mdot, `eta`, `mdot_code`, or mdot
provenance inputs. Its Mdot-derived sidecar fields remain null, and it makes no
physical accretion-rate or absolute-flux claim.

The cgs scale equations are:

```text
r_g  = G M_BH / c^2
t_g  = G M_BH / c^3
rho0 = Mdot_phys / (mdot_code r_g^2 c)           [Mdot-derived basis]
rho0 = directDensityScaleGPerCm3                 [direct-rho0 basis]
rho0 = M_unit / r_g^3                            [direct-M_unit basis]
B0   = c sqrt(4 pi rho0)                         [Gaussian gauss]
mu_e = 1                                         [v1: fully ionized H, X=1]
n_e0 = rho0 / (mu_e m_p)
```

For an Eddington-ratio input the convention is composition-aware electron
scattering:

```text
kappa_es = sigma_T / (mu_e m_p)
L_Edd    = 4 pi G M_BH c / kappa_es
Mdot_Edd = L_Edd / (eta c^2)
```

At fixed physical `Mdot`, `rho0` scales as `Mdot/M_BH^2` and `B0` as
`sqrt(Mdot)/M_BH`. At fixed Eddington ratio, `Mdot_phys` itself scales with
`M_BH`, so the mass scalings become `rho0 ~ M_BH^-1` and
`B0 ~ M_BH^-1/2`; the metadata records which target convention was used.

Production now carries a separate aligned
`GRMHDPhysicalUnitsV1/96-byte/buffer5` payload. For a strictly calibrated and
provenance-verified sidecar, Metal uses `rho=rho_code*rho0`, the supplied H/He
composition, and the actual coordinate segment converted as
`ds_m=(ds/r_g)*r_g`. An opt-in 112-byte Metal readback proves that `r_g`,
`rho0`, `B0`, and `n_e0` reach the consumed buffer. Auto/un-calibrated
diagnostic rendering deliberately retains the historical `rhoCode*1e8` and
`0.5 m` fallbacks for reproduction.

Calibration of this sidecar alone is still not a physical-render promotion.
The default and explicit-off diagnostic synchrotron branches retain fixed
`rhoRef/bRef/thetaRef`, empirical `jNorm`, and incomplete electron-distribution,
absorption, and Faraday physics. Their legacy photon/fluid transfer also remains
noncovariant. The sidecar therefore retains its diagnostic classification and
`rendererConsumesPhysicalUnits=false`; `absoluteFluxClaimAllowed=false` is
mandatory.

RT-COV-1b is a separate runtime contract, selected by
`--grmhd-covariant-transfer auto|on` only after the exact-vector, calibrated-
unit, finite-positive unclamped electron-field, source-neutrality, zero-boundary,
and instantaneous-observer gates pass. It applies the local `sigma<=1` source
cut, then evaluates the pinned thermal fit at `nu_emit=nu_obs/g` only where
strict `Theta_e>3` and physical `nu_emit/nu_c>1`; all other finite samples
contribute exact zero coefficients and remain distinct from invalid states.
The analytic `n_e=0`, `B=0`, or `sin(theta_B)=0` limit returns a successful
exact zero without invoking the fit and is not charged to an exclusion ledger. It
uses the accepted Kerr photon state in a foreground-transmittance scalar
recurrence. Its readback
names that candidate contract separately from the diagnostic sidecar. Even
there, `absoluteFluxClaimAllowed=false` and `scientificPromotion=false` remain
required until a common evolved nonzero-spin snapshot is image-matched to an
independent GRRT code. Validation commands:

```bash
python3 scripts/validate_grmhd_physical_units.py --require-real
python3 scripts/validate_grmhd_production_units.py
python3 scripts/validate_rt_covariant_metal_probe.py
python3 scripts/validate_rt_covariant_thermal_synchrotron.py
python3 scripts/validate_rt_covariant_dense_output.py
python3 scripts/validate_rt_covariant_grmhd_production.py
```

## canonical-visible-disk-v1

This is the current physics-informed visible production candidate. The clean
scientific source reference is `thin-disk-visible-reference`; this model must be
labeled surrogate until its body/skin/corona spectra share a bolometric energy
ledger.

The required SI ledger, current fail-closed profile-5/6 policy, and executable
Stage-0 oracle are defined in
`realism/bolometric_branch_ledger_reference_v1.md`.

Source branches:

```text
source radiance =
  body/photosphere
+ hot skin / heating packets
+ weak corona
```

Body/photosphere:

- uses the thin-disk ray/disk-intersection path
- uses ISCO/horizon/spin-aware inner radius
- uses the existing NT/Page-Thorne-like visible temperature profile
- defaults to a visible-disk calibration near `T0 = 18000 K`; this keeps the
  disk in a hot blue-white thermal regime while preserving more visible-band
  contrast than the earlier 22000 K default. Use `--teff-T0` for explicit
  temperature-scale sweeps.
- uses visible blackbody/graybody spectral integration before RGB display
- uses relativistic frequency shift from the trace record
- disables Perlin/fBm/albedo/normal/roughness texture in the canonical path

Heating field:

```text
x = log(r / r_in)
phi_s = phi - Omega_K(r) * t

delta_raw = sum_i A_i cos(kx_i x + m_i phi_s + phase_i(t))
A_i ~ |k_i|^(-alpha/2), alpha ~ 5/3

delta_low  = low-frequency component for very weak body heating
delta_high = positive high-frequency activity for skin emission
cloud      = positive sheared Gaussian packet heating field in (log r, phi)
filament   = positive high-mode phase-ridge heating from the same spectral basis
activity   = bounded mix(delta_high, cloud, filament)
```

The canonical default uses `diskTurbulence = 2.0`. Internally, the stochastic
support is calibrated around the previous `1.6` setting and allows controlled
validation sweeps without adding new public source models.

The current canonical heating packets are deliberately narrower than the
photospheric body and are remapped through a bounded intermittent activity
curve. This keeps the body clean while letting the hot skin behave as positive
local dissipation instead of a color/albedo texture.

Energy split:

```text
F_total  = F_disk(r) * M_low
f_skin   = bounded(activity, radius, source footprint)
f_corona = small bounded inner-flow term

F_body   = (1 - f_skin - f_corona) * F_total
F_skin   = f_skin * F_total
F_corona = f_corona * F_total

T_skin   = T_body * h_skin, h_skin > 1
```

The hot skin also receives a small positive local dissipation lift from the
same disk-coordinate heating field. This is a source-layer radiance change, not
a presentation/post-processing effect, and it does not subtract from or carve
the photospheric body.

Initial target in bright regions:

- body: 72-86%
- skin: 12-25%
- corona: 0.5-4%

The skin is positive emissive structure only. It must not darken or carve the
body.

Current calibrated default:

```bash
./Blackhole/run_pipeline.sh \
  --source-model canonical-visible-disk-v1 \
  --presentation scientific \
  --quality hq \
  --disk-turbulence 2.0
```

The default metric remains explicit/reproducible rather than assuming an
astrophysical spin. For a more realistic spinning-black-hole scenario, use a
Kerr sweep and state the spin in the render metadata:

```bash
./Blackhole/run_pipeline.sh \
  --source-model canonical-visible-disk-v1 \
  --metric kerr \
  --spin 0.6 \
  --presentation scientific \
  --quality hq
```

Validation note: in the current camera setup, moderate Kerr spin (`a ~ 0.6`)
adds stronger inner-disk/lensing hierarchy without making the disk body as
smooth and enlarged as very high spin. Treat spin as a physical scene parameter,
not a hidden presentation preset.

The selected tuning keeps the visible-luminance-proxy branch balance
approximately (this is not a bolometric energy ledger):

- body/photosphere: 75%
- hot skin: 24%
- corona: 1%

This balance is intentionally body-dominant. The skin should enrich the source
as positive emissive heating structure, not replace the photosphere or create
surface scratches. The corona is a weak inner-flow accent, not a fog layer.

Recommended branch diagnostics:

```bash
# Unnormalized branch radiance previews. These use one fixed HDR preview scale and
# are intentionally dim; they are not normalized maps.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 --realism-debug photosphere
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 --realism-debug skin
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 --realism-debug corona

# Normalized diagnostics.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 --realism-debug perturbation
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 --realism-debug activity
```

`perturbation` is an RGB unit branch-ratio map:

```text
R = body / total
G = skin / total
B = corona / total
```

`activity` is the unit heating/activity field used by the positive skin branch.
Do not compare the visual brightness of unnormalized branch previews against the
normalized maps; use the ratio map or numeric metrics for branch balance.

Recommended source-survival check:

```bash
python3 scripts/validate_presentation_modes.py \
  --source-model canonical-visible-disk-v1 \
  --width 384 \
  --height 216 \
  --quality preview \
  --disk-turbulence 2.0 \
  --stable-debug-trace
```

For physically richer review renders, use an explicit Kerr scene parameter
rather than a hidden source-model preset:

```bash
python3 scripts/validate_presentation_modes.py \
  --source-model canonical-visible-disk-v1 \
  --width 384 \
  --height 216 \
  --quality preview \
  --disk-turbulence 2.0 \
  --stable-debug-trace \
  --extra --metric kerr --spin 0.6
```

Important numeric checks:

- `skin_ratio_mean_active` and `skin_abs_share_mean_active` should agree within a few percent.
- `activity_vs_skin_abs_corr_active` should be positive; otherwise the heating field is not actually feeding the skin branch.
- `activity_vs_total_residual_corr_active` should be positive for review scenes; otherwise skin energy exists but is visually buried by transfer/geometry.
- `abs_total_vs_scientific_corr_active` should stay high, so scientific display is not changing source morphology.

## Legacy / Experimental Source Families

The following remain available only for reproduction or diagnosis:

```bash
./Blackhole/run_pipeline.sh --science-regime <old-name> --experimental
```

Legacy/experimental families include:

- `plausible-disk-v1` old name, now superseded by `canonical-visible-disk-v1`
- `dngr-flow`, `dngr-volume`
- `grmhd-photosphere`, `grmhd-photosphere-atlas`
- `positive-plasma`, `hot-skin*`, `plasma-body`
- `hybrid-visible-disk*`, `visible-reference-skin*`
- `perlin*` and other procedural/material texture paths
- detailed `--grmhd-smooth-weight` branch-balancing experiments

These paths are not recommended final scientific source models. They are kept to
reproduce older renders and to inspect failure modes.

## Layer Separation

The renderer is organized conceptually as:

```text
source model -> relativistic transfer -> presentation
```

Presentation modes:

- `scientific`: idealized master/debug view
- `eye`: human-vision presentation of the same source radiance
- `cinema`: restrained camera/sensor presentation of the same source radiance

If the source looks wrong, fix the source model first. Do not use presentation
effects to invent missing plasma structure.

## Current Caveats

- `canonical-visible-disk-v1` is an analytic visible-disk source with
  disk-coordinate stochastic heating, not an evolved 3D GRMHD simulation.
- The stochastic heating field is deterministic, Kepler-sheared, and
  disk-coordinate, but it is still a surrogate for unresolved MRI/reconnection
  activity.
- The weak corona is phenomenological and optically thin. It should remain
  subordinate to the body and skin branches.
- GRMHD modes are kept as diagnostics until a suitable evolved dataset and
  visible-band electron/opacity calibration are available.
