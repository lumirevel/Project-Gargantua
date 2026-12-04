# Super-Eddington wind: data, distance and electron scattering, design v1

Status: DESIGN + P0 + route A v1 (`exp/super-eddington-scattering`).  Physics branch work.
Background: `super_eddington_cloud_regime_literature_v1.md`.

## 1. Simulation data: none is public

Searched (2026-12-05): Jiang, Stone & Davis 2014/2019 (Athena++ RMHD),
Sadowski & Narayan 2016 (KORAL), Takeuchi et al. 2013 and Kobayashi et al.
2018 (clumpy outflow), Zhang, Stone et al. 2025 (arXiv:2509.10638, AthenaK
GR-RMHD), Mills et al. 2024 (arXiv:2304.07977).  None states a data release
or a download link; Zhang et al. has no data-availability statement.  The
only route to real snapshots is asking the authors.  Requesting them is the
user's action, not the agent's.

What a usable snapshot must carry: rho, T_gas, radiation energy density E_r
(and ideally the radiation flux), velocity, on a grid reaching >= 1000 r_s.
E_r matters most: the simulation already solved the radiation field, so the
scattering source can be taken from it (section 3, route A).

Update (2026-12-05): one public radiative-GRMHD data set exists after all.
Lancova et al. 2026 (MNRAS, arXiv:2603.17922; Zenodo 10.5281/zenodo.21167643,
CC BY 4.0) publish time- and azimuth-averaged KORAL dumps; S15 is
Schwarzschild, M = 10 Msun, Mdot = 1.51 Mdot_Edd (eta = 0.057), i.e.
~26 L_Edd/c^2, 320 x 320 (r, theta) on 2-500 r_g, inflow equilibrium only
within 10 r_g.  It carries rho, u_int, u^mu, T^mu_nu, R^mu_nu and the
fluid-frame Ehat, so it is a route-A input for the near-hole funnel and
thick disk; it has no clumpy wind at 250-1000 r_s.  Hu et al. 2026
(arXiv:2510.17696, 2610.24660) and Kobayashi et al. 2018 share their
clump-wind data only on request (the user's action).

Fallback without data: a calibrated emulator (thick torus + funnel + wind,
clump statistics from Takeuchi 2013 / Kobayashi 2018), filed in a ledger like
mri-eddy v2.  Its J must then be solved by the renderer (route B).

## 2. Distance: the present GRMHD route cannot hold a wind

Present converter (`build_grmhd_volumes.py`): cylindrical (R, phi, z)
128 x 256 x 72; `--r-max` auto-crops to clamp(1.08 r98, 48, 160) r_s when
the source exceeds 200 r_s; `--z-max` defaults to 0.35 r_s.  The wind
photosphere sits at a few hundred r_s and clumps at 250-1000 r_s, with
thicknesses ~10-30 r_s.

Needed:
- spherical log-r grid, r_in ~ 2 r_s to r_out 2000 r_s, full theta;
  ~64 cells per decade in r (resolves 10 r_s at 300 r_s: dr/r = 3.6 %),
  128-192 in theta, 128-256 in phi; 2 x rgba32f ~ 0.3-0.6 GB, so a
  half-float or a packed layout is part of the work;
- the regime refuses the 160 r_s auto-crop and the 0.35 r_s slab cap;
- camera: shadow-scale views (r_cam ~ 20-50 r_s, inside the wind:
  the shadow is visible only down the funnel) and wind-scale views
  (r_cam ~ 3000-5000 r_s, fov framing ~2000 r_s, the shadow then a few
  pixels).  The ray escape radius already follows the camera radius; the
  geodesic step control at 10^3 r_s must be checked (G6 failed terminals).

## 3. Electron scattering

The present visible route has no scattering: it closes the transfer with
S = B_nu(T) times a sqrt(eps) or eps-floored thermalization factor and a
calibrated `--visible-kappa` (`VolumeTransport/grmhd.metal:834-972`).

Target: S_nu = (1 - eps_nu) J_nu + eps_nu B_nu(T), extinction
kappa_abs + kappa_es, coherent isotropic Thomson scattering in the fluid
frame (Compton redistribution declared off; it matters in the hot funnel).

J_nu:
- **route A (data with E_r):** grey J = c E_r / 4 pi in the fluid frame;
  spectrum B_nu(T_rad) where the band is thermalized, a declared
  colour-corrected spectrum above the thermalization depth.  The
  simulation's radiation solution then carries the scattering.
- **route B (no E_r):** per-band prepass on the volume grid: flux-limited
  diffusion with the Marshak surface condition, then one Lambda iteration
  (one short-characteristics sweep over a fixed direction set), then the
  renderer's rays use S above.  Flat-space, lab-frame prepass (declared:
  v/c ~ 0.1 terms and light bending are ignored inside the prepass; both are
  small at r >= 100 r_s, where the wind photosphere is).

### P0 result (2026-12-05): PASS

`Blackhole/scripts/scattering_slab_reference_p0.py`: semi-infinite slab,
exact discrete-ordinate Lambda-operator solution (24 mu, converged grid;
S(0)/B = sqrt(eps) reproduced to 2 % at eps = 1e-4), constant / grey RJ /
Wien B profiles, eps 1 ... 1e-4.  Worst emergent-intensity error for
mu >= 0.05:

| closure | worst error |
| --- | --- |
| scattering ignored (S = B, kappa_abs) | up to 35 000 % (too bright) |
| scattering as absorption (S = B, kappa_tot) | up to 8 800 % |
| effective thermalization (S = B, sqrt(kappa_abs kappa_tot)) | up to 8 800 % |
| Eddington diffusion, two-stream surface | 7.1 % |
| Eddington diffusion, Marshak surface | 10.7 % |
| **Marshak diffusion + one Lambda iteration** | **2.9 %** (gate 5 %) |

Plain diffusion is not enough; one formal-solution sweep on top of it is.

## 3b. Route A v1: KORAL S15 on the KS volume route

Converter `Blackhole/scripts/build_koral_radiation_table_v1.py`: drops the
inner rows that hold zeros/NaN inside the horizon (S15: 4 rows, r < 1.97);
mu = 1, gamma = 5/3 (checked: T_gas = T_rad in the thick midplane,
T_c = 2.2e7 K vs 2.27e7 K in the paper); n_r = 316 uniform in ln r,
n_theta = 1024 uniform in theta; rows A = (ln rho, ln T_gas, ln Ehat, 1),
rows B = BL u^i.  `<table>.json` records grid, units, source md5, sha256.

Renderer (`--disk-radiation-table <bin>`, `--disk-radiation-scattering
full|none|lte`, selector `mriEddyPhysicsVersion = 3`; no Params ABI change):
the host appends one header row and uploads the table through the disk-atlas
texture slot (atlas source stays off, `diskAtlasMode = 0`); the KS volume
march samples it per step in BL (r, theta), renormalises u^t, takes
g = (k.u_obs)/(k.u_fluid) and integrates 37 bands of 10 nm with their own
transmittances:

- alpha_ff: H plasma, small-angle Gaunt factor
  max(1, sqrt(3)/pi ln(2.246 kT/h nu)), stimulated emission included;
- alpha_es = kappa_es rho, kappa_es = 0.34 cm^2/g, coherent isotropic
  Thomson in the fluid frame;
- `full`: S = (alpha_ff B(T_gas) + alpha_es J)/(alpha_ff + alpha_es),
  J_nu = B_nu(T_rad), T_rad = (Ehat/a)^(1/4) (grey field, thermal shape:
  declared);
- `none` (diagnostic): alpha = alpha_ff, S = B(T_gas);
- `lte` (diagnostic): alpha = alpha_ff + alpha_es, S = B(T_gas).

Declared: a = 0 routes through the planar tracer, so S15 is traced at
a = 1e-3; medium starts at max(r_min, 1.25 r_h) because BL u^t is singular at
the horizon; `--rcp` must satisfy 2 rcp >= r_max (~492 M) so rays leave the
table before escaping.  The render metadata carries
`radiationTableLedger` (table, scattering mode, declared choices,
limitations).  Gaunt factor: g_ff ~ 3-5 in the visible at the photosphere,
which raises the V-band eps above the 0.27-0.62 quoted without it.

### Route A v1 check (2026-12-05)

- G7: six default routes (mri-eddy thin, volume v1 default / porosity 0 /
  v2, thin-disk reference auto and BL) byte-identical to d20e1b9.
- G8: volume route 640x360 wall 14.6 s vs 14.7 s, images identical (the
  37-band transmittance array costs nothing when the table is off).
- S15, camera inside the table (r = 80 M at 25 deg and 200 M at 30 deg from
  the axis), 640x360, one fixed exposure: 0 invalid / step-limit / escape
  failures, ledger complete.  Brightness (auto-exposure high quantile at
  80 M): none 2.3x, lte 4.6x the full value.  `none` shows a sharp shadow
  and the hot inner flow through the funnel; `full` softens and dims it by
  the electron-scattering foreground; `lte` fills the shadow because it
  makes the scattering opacity emit at T_gas, which exceeds T_rad by ~1.4x
  on the funnel wall (tau_es = 1 at r ~ 260 r_g, theta = 30 deg).
- Limitation found: off the funnel (theta >= 45 deg) the radial
  tau_es = 1 surface lies at the table edge (~490 r_g), so a view from
  outside r_max sees the domain cut, not a photosphere.  Wind-scale views
  need a larger-domain data set.
- Funnel view (r = 400 M, 5 and 10 deg from the axis, 640x360): 0 failed
  terminals.  `full` gives a small shadow in a smooth radial glow; the
  funnel wall does not show as a wall because the averaged data has no sharp
  edge there.  `none` shows faint concentric rings, possibly interpolation
  bands of the source theta grid (0.063 rad spacing near the poles), not
  checked.  `lte` saturates the frame (hot funnel gas emitting with the
  scattering opacity).

Decision (2026-12-05): route A v1 stays an experimental science module,
default off.  The time- and azimuth-averaged S15 has no clumps, walls or
filaments, so no camera gives a cinematic image; cinematic work stays on the
thin-disk and mri-eddy routes.  Not done: a quantitative comparison with the
paper (luminance, angle dependence).  It needs a camera outside the
photosphere, and the S15 photosphere off the funnel lies at the table edge.
Revisit with instantaneous clump-wind snapshots (Hu et al. 2026, Kobayashi
et al. 2018; data on request, the user's action).

## 4. Phases and gates

| phase | work | gate |
| --- | --- | --- |
| P0 | slab reference (done) | route B closure <= 5 % (2.9 %) |
| P1 | spherical large-r volume format + converter path for a wind regime (no crop, full theta) | round-trip sampling error < 1e-3 on an analytic wind; memory <= 1 GB |
| P2 | J prepass (route B) on GPU: per-band FLD + one Lambda sweep | 3D: uniform scattering sphere vs a Monte Carlo reference < 5 %; slab limit reproduces P0 |
| P3 | source term S = (1-eps) J + eps B in the volume sample, behind a new flag (default off) | off: G7 byte-identical; energy check; 0 failed terminals at r_cam 50 and 4000 r_s |
| P4 | input: author snapshot (route A) or calibrated emulator | ledger entries; renders at shadow and wind scale |

## Risks

- Without author data the clumps come from an emulator, whose statistics
  disagree between 2D and 3D (10 vs 30 r_s).
- One Lambda sweep in 3D costs (cells x directions x path); a coarse
  prepass grid and few bands keep it bounded, to be measured in P2.
- Coherent Thomson scattering misses Compton heating and cooling in the
  funnel (T ~ 10^7 K); declared.
- E_r from a grey M1 or FLD simulation has its own closure error; route A
  inherits it.
