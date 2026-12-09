# Accretion regime selector, design v1

Status: DESIGN + P0 prototype (`scripts/accretion_regime_selector_proto_v1.py`).
Nothing here is a contract.  Thresholds and formulas are literature values that
P1 must characterise before any gate is written
(`characterize-reference-before-contract`).  Physics branch work only: the
selector chooses and derives source parameters; it never touches the
interpreter.

## Why

Today a render is specified by low-level flags (`--disk-mdot-edd`, `--rcp`,
`--disk-mode`, `--teff-model`, `--source-model` ...).  Nothing checks that the
combination describes a flow that can exist.  Two recent examples from the S1
review (`s1_video_scene_review_v1.md`):

- W3/T3 ran a thin Novikov-Thorne disk at L = 0.001 L_Edd.  At that rate a
  real flow is most likely a radiatively inefficient hot flow (RIAF/ADAF), not
  a thin disk.  The render is a valid thin-disk solution outside the domain
  where a thin disk is expected.
- T3 truncated the disk at `--rcp 20` r_s.  Real disks end where their supply
  sets them (Roche lobe, self-gravity): 10^3-10^5 r_s.  The truncation's outer
  taper produced the dark band diagnosed in the review.

The goal is a mode where the user gives the physical conditions only, and the
renderer decides the accretion regime and derives every source parameter from
them, refusing (not silently approximating) when the regime has no admitted
model.

## The minimal physical inputs

Accretion flows are close to scale-free in units of r_s = 2GM/c^2.  The regime
is set almost entirely by dimensionless numbers:

| input | symbol | role |
| --- | --- | --- |
| accretion rate | mdot = Mdot / Mdot_Edd, Mdot_Edd = L_Edd / (0.1 c^2) | selects the regime (dominant factor) |
| spin | a* | inner edge r_isco(a*), efficiency eta = 1 - E_isco |
| viscosity | alpha (default 0.1) | sets the RIAF threshold mdot_crit ~ alpha^2; weak effect on looks |
| mass | M | does not change the regime; sets temperature (T ~ M^-1/4 at fixed mdot) and time scales (~M) |
| feeding | binary (P_orb, M_donor) / galactic nucleus / explicit | sets the outer radius |

Accretion rate convention: the selector takes the mass-flow rate, not the
luminosity, because in a RIAF L << eta Mdot c^2.  The renderer's
`--disk-mdot-edd` is a luminosity ratio for the thin disk (`thin_teff`:
Mdot = mdot L_Edd / (eta c^2)); the selector converts:
L/L_Edd = mdot eta / 0.1 for a thin disk.  Mdot may also be given in
Msun/yr.

Observer inputs (camera position, field of view, exposure) stay separate and
are not part of the regime.

## Regime map (literature thresholds, to characterise in P1)

| regime | condition | flow | renderer route today |
| --- | --- | --- | --- |
| RIAF / ADAF | mdot < mdot_crit ~ alpha^2 (Narayan & Yi 1995; Esin et al. 1997 ~1.3 alpha^2) | hot, geometrically thick, optically thin | GRMHD route (`grmhd-hot-flow-diagnostic`); needs an HDF5 snapshot, no analytic RIAF model |
| thin | mdot >= mdot_crit and L/L_Edd <= 0.3 (McClintock et al. 2006) | Shakura-Sunyaev / Novikov-Thorne | thin surface (`thin-disk-visible-reference`), MRI-eddy thin and KS volume (`mri-eddy-thin-disk-v1`) with spin-derived eta and `thinDiskValid` |
| slim | L/L_Edd > 0.3 and mdot <= ~10 | advective, H/r ~ 1 near the hole | `--teff-model slim` (`parametric_slim_inspired_v1`): inspired, not admitted |
| super-Eddington | mdot > ~10 | thick torus, polar funnel, wind and clumps at 10^2-10^3 r_s | super-Eddington scattering route A (`super_eddington_scattering_design_v1.md`) |

Boundary zone: within a factor 3 of a threshold the selector reports both
neighbours (`boundary`).  Real sources switch state there, with hysteresis
(X-ray binary hard/soft transitions near 0.02 L_Edd).  A boundary result is
rendered with the primary regime and labelled, never hidden.

## Derived parameters

| quantity | rule (P0) | status |
| --- | --- | --- |
| r_in | r_isco(a*) (Bardeen, Press & Teukolsky 1972) | exact; already used |
| eta | 1 - E_isco | exact; already derived from spin on the MRI-eddy route |
| thin T_eff(r) | Novikov-Thorne / Page-Thorne (`thin_teff`) | admitted |
| H/r (radiation pressure) | (3/4)(mdot/0.1)(1 - sqrt(r_in/r)) r_s / r | matches the MRI-eddy ledger (max 0.063 vs 0.077 there, without the relativistic factor) |
| H/r (gas pressure, outer) | Frank, King & Raine (2002) eq. 5.49 | to cross-check |
| r_out, binary | 0.8 R_L, Eggleton (1983) R_L; tidal truncation (Paczynski 1977) | to cross-check |
| r_out, nucleus | self-gravity radius, Laor & Netzer (1989) 2150 M_9^-2/9 (L/L_Edd)^4/9 alpha^2/9 r_s | to verify (formula quoted from memory) |
| r_out, RIAF | none: the hot flow extends to ~Bondi radius; the GRMHD route renders its data domain | n/a |

The outer radius becomes physical, so the outer taper (`disk_thin_outer_flux_taper`, outer 20 % of (r_in, rcp)) moves to 10^3-10^5 r_s and out of every
strong-lensing frame.  The camera then sits inside the disk radius in almost
every framing; the review showed that a camera just off a thin disk sees a
featureless near face.  That is the physical view, and the scene work has to
start from it.

## P0 prototype results

`python3 -I scripts/accretion_regime_selector_proto_v1.py` (alpha 0.1):

| case | mdot | regime | boundary | r_out [r_s] | max H/r | T_peak [K] |
| --- | --- | --- | --- | --- | --- | --- |
| Sgr A* (M 4.3e6, 1e-8 Msun/yr) | 1.1e-7 | riaf | - | n/a | n/a | n/a |
| M87* (M 6.5e9, 1e-3 Msun/yr) | 7.0e-6 | riaf | - | n/a | n/a | n/a |
| Cyg X-1 soft (21 Msun, 0.02 L_Edd) | 0.011 | thin | riaf/thin | 1.5e5 | 0.012 | 4.7e6 |
| LMC X-3 (7 Msun, 0.1 L_Edd) | 0.15 | thin | thin/slim | 1.6e5 | 0.064 | 5.7e6 |
| quasar (1e8, 0.1 L_Edd, a 0.8) | 0.082 | thin | thin/slim | 773 | 0.063 | 1.2e5 |
| NLS1 (1e6, mdot 5) | 5 | slim | slim/super | 1.1e4 | (2.6: thin formula invalid) | - |
| ULX (10 Msun, mdot 100) | 100 | super-eddington | - | 1.5e5 | (37: invalid) | - |
| current W3/T3 (1e8, 0.001 L_Edd) | 8.2e-4 | riaf | - | 20 (explicit) | n/a | n/a |

The classification matches the accepted picture for every named object (Sgr
A* and M87* RIAF; Cyg X-1 near its state boundary; LMC X-3 the thin-disk
continuum-fitting standard).  It also flags the current W3/T3 setting as
outside the thin-disk domain.  For slim and super-Eddington the thin H/r
formula exceeds 1, which is the expected signal that the thin model must not
be used there.

## Proposed interface

```text
./run_pipeline.sh --accretion auto \
    --bh-mass <kg> --mdot 0.08 | --mdot-msun-yr 1.7 \
    --spin 0.8 [--alpha 0.1] \
    --feeding nucleus | binary:P_orb_days,M_donor_msun | rout:<r_s>
    [camera / presentation flags as today]
```

- The resolver (Swift, `ParamsBuilderPolicy`, beside `resolveDiskPhysicsSelection`) computes regime, boundary and the derived parameters, then sets the existing low-level flags.  No Metal or Params ABI change: it only chooses values that already exist.
- `run_pipeline.sh` maps the regime to the source-model route it already knows (the `--source-model` regime defaults).
- An explicit low-level flag that contradicts the derived value is refused (exit 2), as the spin-derived eta already is.  An explicit `--accretion-override name=value` is accepted and recorded as a departure, like `declaredLook` in the MRI-eddy ledger.
- A regime without an admitted model fails closed with the reason.  RIAF needs a snapshot; there is no analytic fallback.  Slim is labelled "inspired".
- The sidecar records `accretionRegime`, `accretionBoundary`, every input, every derived value with its rule id, and the departures.

## Phases

| phase | work | exit |
| --- | --- | --- |
| P0 | standalone prototype (this doc) | done: named objects classify as expected |
| P1 | characterise references: verify mdot_crit (Narayan & Yi 1995, Esin et al. 1997, Mahadevan 1997), the 0.3 L_Edd thin bound, the slim/super boundary, Laor & Netzer self-gravity radius (or Goodman 2003), FKR gas H/r.  Record each value with its source and spread | a table of thresholds with literature spread; no gate yet |
| P2 | contract: inputs, conventions, thresholds with tolerance, refusal rules, sidecar fields | contract doc, Verification Agent audit |
| P3 | Swift resolver + run_pipeline mapping; no ABI change | the eight P0 cases give the same regime and derived values in the sidecar as the prototype (relative 1e-6), and contradicting flags are refused |
| P4 | thin regime end to end with a physical r_out: render a quasar and an X-ray binary case | 0 failed terminals, `thinDiskValid` true, no taper in frame |
| later | analytic RIAF model (so RIAF does not need a snapshot); admitted slim model | separate designs |

## Risks

- Thresholds are order-of-magnitude and depend on alpha and conventions; the
  boundary band (factor 3) must stay visible, not be tuned away.
- RIAF, the regime of both EHT targets, has no analytic model in the renderer:
  `--accretion auto` will refuse most low-rate inputs until one exists.
- A physical r_out puts the camera inside the disk radius for close framings;
  that changes the look the user has been choosing (see the S1 review).
- The slim route is parametric, not a solution of the slim-disk equations.
- The self-gravity radius formula is quoted from memory and must be checked
  against the paper before P2.
