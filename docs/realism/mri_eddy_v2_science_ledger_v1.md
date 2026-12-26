# mri-eddy-volume v2: science vs declared-look ledger

Status: EXPERIMENTAL (`exp/mri-eddy-calibrated-v2`).  Companion of
`docs/realism/mri_eddy_literature_comparison_v1.md` (branch
`docs/mri-eddy-literature-comparison`), which holds the measurements and
references.

Every input that shapes the volume clouds is filed in one of three classes.
The render writes the same ledger to `<output>.physics.json` under
`mriEddyVolumeLedger` (`Sources/Render/Core/MriEddyVolumeLedgerV2.swift`),
so each image states which of its features are measured physics and which
are choices.

| class | meaning | rule |
| --- | --- | --- |
| scienceCalibrated | matched to a published measurement | keep; re-measure after any field change |
| physicalDeclared | physical mechanism, chosen coefficient | keep; the coefficient is reported |
| declaredLook | no literature support | off in a science-only render; reported when on |

## scienceCalibrated

| input | value | evidence |
| --- | --- | --- |
| eddy lifetime | 2 orbits | measured co-moving correlation 0.56-0.71 orbits; MRI ~1 orbit (Hirose 2009, Lee & Gammie 2021) |
| azimuthal wavenumber scale | 0.2 | measured anisotropy 4-7:1, tilt 9-12 deg trailing; MRI 5-10:1 at 7-20 deg (Guan 2009, Ryan 2017, Lee & Gammie 2021) |
| turbulence sigma | 0.8 | rms log T_eff 0.03-0.04 dex, between 2-4 % gas-T (Kaul 2025) and 0.1-0.2 dex simulated T_eff (Dexter & Agol 2011) |
| relativistic scale height | on, **unclamped** | H = H_N (F_PT/F_N) Omega_N^2/omega_z^2 (Kerr vertical epicyclic frequency) |
| radiative efficiency | 1 - E_isco(spin) | Novikov-Thorne; derived from `--spin`, a disagreeing `--disk-radiative-efficiency` is refused (exit 2) |
| colour correction | Done et al. 2012 eq. 1 | diluted blackbody f^-4 B(f T); may overestimate (paper's own caveat) |
| low-m attenuation | m^2/(m^2+16) | finite-basis calibration, see below |

## physicalDeclared

| input | value | mechanism / what is chosen |
| --- | --- | --- |
| alpha | 0.1 | column tau = kappa_es Sigma/2 of a radiation-dominated alpha-disk; alpha assumed (simulations 0.01-0.1); invalid where gas pressure dominates |
| column tau multiplier | `--disk-cloud-optical-depth` (1 = alpha 0.1) | scales the column above |
| photospheric filter | structure below ~2H removed | radiative diffusion through the tau ~ 1 layer smooths sub-H structure; the factor 2 and the Gaussian cut are chosen |
| surface relief | `--disk-cloud-relief` sigma of ln rho above 2H (0 = off; 1.0 used) | mean-preserving log-normal rho = rho_0 exp(s gN - s^2/2) in the MRI field, ramp 1-2H, no holes; Blaes, Hirose & Krolik 2007 Sec. 5: ~10x density fluctuations above and below the mean outside ~2H; sigma, ramp and the density-dissipation correlation (same field) are chosen; exclusive with porosity |
| small eddies | `--disk-cloud-detail` L in H (0 = off; 0.25 tested) | density relief keeps structure down to L (diffusion smooths temperature, not density); 16 more waves per layer from k = 128 to 2048 per radian with lifetime 0.5 orbit and k_phi scale 0.5, tuned to the shape of one stratified MRI box (docs/realism/34). Version 3 (docs/realism/35, not scored yet): 40 waves that change with height, small heating waves of sd 0.15 in ln F, and relief strength by scattering depth, tuned to one gas and one radiation-pressure box |
| spectral slope | amplitude k^-1/3 per log k (E ~ k^-5/3) | Kolmogorov; MRI spectra k^-3/2 .. k^-5/3 |

## declaredLook

| input | default | why it is not science | science-only setting |
| --- | --- | --- | --- |
| porosity | 0.25 | MRI simulations report no void fraction; photon-bubble contrasts (Turner 2005) motivate clumps, not this value | `--disk-cloud-porosity 0` |
| clump aspect kappa_c | 1.5 | clump vertical extent in H, not measured | inactive when porosity is 0 |

`scienceOnly` in the metadata is true only when no declaredLook entry is
active.

## Low-m attenuation: first filed as look, measured as calibration

It was filed as a declared look (global MRI simulations do carry m = 1
power).  Measuring the field without it (`measure_mri_eddy_field_stats_v1.py
--mdot 0.1 --m-outer 0`, a = 0.92) reverses that:

| r | m_outer 4: tilt, lambda_phi, ratio | m_outer 0: tilt, lambda_phi, ratio |
| --- | --- | --- |
| 6 M | -12 deg, 1.2 H, 4.6 | -4 deg, 4.7 H, 7.5 |
| 10 M | -10 deg, 1.8 H, 4.2 | -4 deg, 8.1 H, 10.6 |
| 20 M | -8 deg, 3.6 H, 7.2 | -5 deg, 11.3 H, 10.4 |

Without it the sheared m <= 3 modes of the finite basis wind into rings
(lambda_phi ~ r) and the tilt falls below the 7-20 deg MRI range.  The
attenuation is what keeps the emulator inside the measured statistics, so it
is a calibration of the basis, not a look.  The value 4 is not fitted.  A
build with `MTL_PREPROCESSOR_DEFINITIONS='BH_MRI_EDDY_M_OUTER=0.0'` and
`SWIFT_ACTIVE_COMPILATION_CONDITIONS=BH_MRI_EDDY_NO_M_ATTEN` turns it off for
reference and files the departure under declaredLook.

## The thickness clamp is gone

v2 clamped R = H/H_N at 2.  That cut is removed:

- The medium builder sizes the slab support per ray from the spin:
  hEnvelope = max(1, 1.05 max_r clamp(q_N R, 0.005, 0.3)/clamp(q_N, 0.005, 0.3))
  on 128 log-spaced radii from 1.001 r_in to the outer radius, and
  zMaxInH = 4 hEnvelope.
- The sample uses the unclamped R.  A point whose physical H exceeds
  hEnvelope H_N fails closed (Invalid sample: a failed terminal), never a
  silent cut.
- The field (`disk_mri_eddy_field_v1`) and the Python port use the unclamped
  R; the H/r cap 0.3 remains (thin-disk contract).

Envelope by spin (mdot 0.1; `scripts/kerr_scale_height_ratio_v1.py`):
a = 0.5: 1.05, a = 0.92: 1.63, a = 0.998: ~38.

At a = 0.998 the physical H/r reaches the 0.3 cap just outside the ISCO.
That is outside the thin-disk model (slim-disk regime).  The metadata reports
`maxPhysicalHOverR`, `thinDiskValid` (max H/r <= 0.1) and `hOverRCapReached`
instead of hiding it.

## Radiative efficiency must match the spin

The v2/v3 renders ran a = 0.92 with `--disk-radiative-efficiency 0.0572`
(the a = 0 value).  The Novikov-Thorne value at a = 0.92 is
1 - E_isco = 0.1668 (r_isco = 2.180 M).  With 0.0572 the mass inflow at
mdot 0.1 is 2.9x too high and the slab reaches H/r = 0.225, outside the
thin-disk model (`thinDiskValid` false).  With 0.1668, max H/r = 0.077 and
`thinDiskValid` is true.  Renders: `/private/tmp/bh_ks/v4_render/`
(`sciEta_*`, `lookEta_*`; 0 failed terminals).  a = 0.998 with eta 0.321:
envelope 39.2, H/r reaches the 0.3 cap near the ISCO, 0 failed terminals.

Since then the route derives eta from the spin (`ParamsBuilder.swift`):
no flag gives 1 - E_isco, a matching flag (within 5e-4) is accepted, any
other value fails with exit 2.  Checked: 0.0572 at a = 0.92 refused; no flag
gives 0.1668 (a = 0.92, max H/r 0.077) and 0.321 (a = 0.998, envelope 39.2);
0 failed terminals.

## Surface relief replaces holes

`--disk-cloud-relief s` modulates the density above 1-2H by a
mean-preserving log-normal in the MRI field (column integral: analytic below
1H and above 2H, 6-point Gauss-Legendre on the ramp; checked against a dense
quadrature to 6e-5 relative; horizontal mean of the factor 1.000007 for
s = 1).  It is refused together with porosity and outside the volume route,
and packed into `pcdSourceC.x` (profile 5/6 hot crescent elsewhere; profile
8 never reads it), so the Params layout is unchanged.

Result at a = 0.92, eta 0.1668, s = 1.0 (`/private/tmp/bh_ks/v4_render/
relief10_*`): 0 failed terminals, 0 % see-through at camZ 20 (porosity 0.25:
3.6 %), and the image differs from the smooth layer by only 2.7-3.3 % rms in
log brightness.  The tau ~ 1 surface moves by about ln(rho/rho_0) / u_ph,
~0.3H for s = 1 at u_ph ~ 3.5, and a self-luminous photosphere at the same
T(tau = 1) looks nearly the same at any height: relief without external
illumination casts no shading.  The physically grounded ways to make it
visible are irradiation of the corrugated surface (shading), the
density-thermalization coupling (denser columns emit a softer spectrum,
Blaes et al. 2007 Sec. 7), and occlusion at grazing views.

Grazing views (camZ 3 and 2 rs, elevation ~2.9 and ~1.9 deg; `graze_*`):
relief s = 1.0 still differs from the smooth layer by 2.5-2.8 % rms in log
brightness, 0 failed terminals.  The difference concentrates on the near-side
silhouette, where the corrugated top occludes the far disk, and stays at the
pixel level at 640x360.

## Switch and merge gates

v2 is opt-in: `--mri-eddy-physics v1|v2` (default v1), packed into the former
`_padReturnRad` Params slot as `mriEddyPhysicsVersion` (Float -> UInt32, same
size and offset, as `thinLimbLawMode` before it).  v2 is refused outside
`--realism-profile mri-eddy-thin-disk-v1`.  It switches:

- the shared MRI field (thin and volume routes): lifetime 2 orbits, k_phi
  scale 0.2, relativistic H with the 0.005 H/r floor;
- on the KS volume: physV2 (relativistic H with the per-spin envelope,
  alpha-disk column, colour correction), the spin-derived eta, and
  `--disk-cloud-relief` (refused without v2).

v1 builds the field and the volume exactly as before.  The render ledger is
written only for v2.  `validate_mri_eddy_field_v1.py --physics v1|v2` checks
either field (both pass).

Gates (2026-12-05; base = 20c80fc built from a clean worktree, v5 = this
branch; 160x90 through `run_pipeline.sh --no-build`):

| gate | result |
| --- | --- |
| G7 + v1 identity | PNG byte-identical base vs v5 for mri-eddy KS, mri-eddy KS porous, thin reference auto, thin reference BL, mri-eddy-volume-v1 default, and volume porosity 0 |
| v2 path | `--mri-eddy-physics v2 --disk-cloud-relief 1.0` byte-identical to the ungated v4 build (640x360) |
| G1-G4 | v1 unchanged by identity; v2 is not a thin-limit route (colour correction and alpha-disk column by design), so G1 does not apply to it |
| G5 energy | face-on (1, 0, 20) r_s, 160x90 linear: relief 1.0 / smooth = 1.0008-1.0010 per channel |
| G6 terminals | 0 failed at a = 0.92 (640x360, camZ 5 and (12, 0, 4)) and a = 0.998 (320x180) |
| G8 cost | (12, 0, 4) r_s, 640x360: v2 relief 20.6 s vs v1 43.5 s wall (two runs each); the v2 alpha-disk column is optically thick, so rays terminate earlier than the v1 default tau0 = 1 |
