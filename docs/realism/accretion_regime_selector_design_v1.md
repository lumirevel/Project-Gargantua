# Accretion regime selector, design v1

Status: DESIGN + P0 prototype (`scripts/accretion_regime_selector_proto_v1.py`)
+ P1 literature check (below).  Nothing here is a contract yet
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
| viscosity | alpha (default 0.1) | sets the hot-flow limits (0.2 alpha^2 ADAF, 0.07 alpha LHAF); weak effect on looks |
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

## Regime map (P1 values, alpha = 0.1 in brackets)

mdot = Mdot / Mdot_Edd with Mdot_Edd = 10 L_Edd / c^2 (Yuan & Narayan 2014);
l = mdot eta / 0.1 = Mdot / Mdot_Edd(eta), the L/L_Edd a thin disk would have.

| regime | condition | flow | renderer route today |
| --- | --- | --- | --- |
| hot, ADAF | mdot < 0.2 alpha^2 (0.002) | hot, thick, optically thin, radiatively inefficient | GRMHD route (`grmhd-hot-flow-diagnostic`); needs an HDF5 snapshot, no analytic model |
| hot, LHAF | 0.2 alpha^2 <= mdot < 0.07 alpha (0.002-0.007) | luminous hot flow, efficiency approaching the thin disk's | same as ADAF |
| thin | mdot >= 0.07 alpha and l <= 0.3 | Shakura-Sunyaev / Novikov-Thorne | thin surface (`thin-disk-visible-reference`), MRI-eddy thin and KS volume (`mri-eddy-thin-disk-v1`) with spin-derived eta and `thinDiskValid` |
| slim | 0.3 < l <= 1 | advective, H/r -> ~1 near the hole | `--teff-model slim` (`parametric_slim_inspired_v1`): inspired, not admitted |
| super-Eddington | l > 1 | thick torus, polar funnel, wind and clumps at 10^2-10^3 r_s | super-Eddington scattering route A (`super_eddington_scattering_design_v1.md`) |

Boundary zone: within a factor 3 of a threshold the selector reports both
neighbours (`boundary`).  Real sources switch state there, with hysteresis
(X-ray binary hard/soft transitions near 0.02 L_Edd), and the thresholds
themselves carry the spread listed below.  A boundary result is rendered with
the primary regime and labelled, never hidden.

## Derived parameters

| quantity | rule | status |
| --- | --- | --- |
| r_in | r_isco(a*) (Bardeen, Press & Teukolsky 1972) | exact; already used |
| eta | 1 - E_isco | exact; already derived from spin on the MRI-eddy route |
| thin T_eff(r) | Novikov-Thorne / Page-Thorne (`thin_teff`) | admitted |
| H/r (radiation pressure) | H = 3 kappa Mdot / (8 pi c) (1 - sqrt(r_in/r)) = (3/4)(mdot/0.1)(1 - sqrt(r_in/r)) r_s | standard; max 0.063 for the quasar case vs 0.077 in the MRI-eddy ledger (relativistic factor) |
| H/r (gas pressure, Kramers) | 2.4e-2 alpha^-1/10 m^-3/8 R10^1/8 Mdot17^3/20 f^3/20, f = 1 - (R_in/R)^1/2 | verified: Lasota 2016 eq. 82 |
| r_out, Roche-lobe overflow binary | 0.9 R_L, Eggleton (1983) R_L | 0.9 from arXiv:astro-ph/0208527; Paczynski 1977 / Warner 1995 give 0.60 a/(1+q) for 0.03 < q < 1 |
| r_out, wind-fed binary (e.g. Cyg X-1) | none derived: the disk is set by circularisation of the captured wind | n/a, refuse or ask for `rout:` |
| r_out, nucleus | r_sg = 2150 M_9^-2/9 (L_bol/L_Edd)^4/9 alpha^2/9 R_g, R_g = GM/c^2 (Laor & Netzer 1989) | verified as quoted by Collinson et al. 2017 eq. 1; they measure r_out ~ 10^-0.66 r_sg (~0.22 r_sg) |
| r_out, hot flow | none: extends to ~Bondi radius; the GRMHD route renders its data domain | n/a |

The outer radius becomes physical, so the outer taper (`disk_thin_outer_flux_taper`, outer 20 % of (r_in, rcp)) moves to 10^2-10^5 r_s and out of every
strong-lensing frame.  The camera then sits inside the disk radius in almost
every framing; the review showed that a camera just off a thin disk sees a
featureless near face.  That is the physical view, and the scene work has to
start from it.

## P1 literature check (2026-12-09)

Sources read for this check (full text where stated):

| item | value | source | read |
| --- | --- | --- | --- |
| Mdot_Edd convention | Mdot_Edd = 10 L_Edd / c^2 = 1.39e18 (M/Msun) g/s; L_Edd with kappa_es = 0.4 | Yuan & Narayan 2014, ARA&A 52, 529 (arXiv:1401.0586), intro footnote, eq. 14 | full text (ar5iv) |
| ADAF limit | Mdot_crit,ADAF ~ (0.1-0.3) alpha^2 Mdot_Edd; ~0.4 alpha^2 for delta ~ 0-0.01 | same, Sec. 2.5 eq. 26 | full text; values from Xie & Yuan 2012 (s = 0.4, beta = 9), "likely to change for other choices" |
| LHAF limit | Mdot_crit,LHAF ~ (0.06-0.08) alpha Mdot_Edd | same, eq. 27 | full text |
| eADAF | Mdot ~ 0.001 alpha^2 Mdot_Edd (below it electrons are inefficient too) | same, eq. 25 | full text; not a regime switch here |
| older ADAF limit | ~alpha^2 (Narayan & Yi 1995), ~0.3 alpha^2 (Mahadevan 1997) | citing papers | abstracts / citations only |
| thin-disk bound | errors "non-negligible once H/R>0.1"; Newtonian H/R ~ 3 mdot[(R_in/R) - (R_in/R)^3/2] gives l <~ 0.25; relativistic (H/R)_max <~ 0.1 needs l <~ 0.3 for any a*, with l = L/L_Edd = Mdot/Mdot_Edd(eps(a*)) | McClintock et al. 2006 (arXiv:astro-ph/0606076) Sec. 6.1 eq. 5, appendix eqs. A13-A14 | full text (ar5iv) |
| thin bound, other uses | Eddington ratio >= 0.3 breaks the thin approximation | quasar SED papers citing Laor & Netzer 1989; Reynolds 2021 | citations only |
| slim onset | advection dominant "at super-Eddington rates"; transition and trapping radii proportional to mdot | Lasota 2016 (arXiv:1505.02172) Sec. 4 eqs. 129-132 | full text; no sharp threshold, so l = 1 is a convention |
| gas-pressure H/R | eq. 82 above | Lasota 2016 | full text |
| self-gravity radius | eq. above, R_g units, mdot = L_bol/L_Edd, alpha = 0.1 | Collinson et al. 2017 (arXiv:1610.04221) eq. 1 quoting Laor & Netzer 1989 | full text; original paper not read |
| self-gravity, independent | r_sg ~ 2.1e3 (alpha_0.3 beta^b l_E^2 kappa^3 / (eps_0.1^2 M_8))^2/9 R_S (radiation-pressure dominated, beta << 1); "thin disks may not exist beyond a thousand Schwarzschild radii or so (0.01 parsec)" | Goodman 2003, MNRAS 339, 937 (arXiv:astro-ph/0201001) eq. 9 | full text (ar5iv) |
| self-gravity spread | another citing paper gives ~500 alpha^2/9 M_7^-2/9 mdot^4/9 R_Sch, ~6x below the Collinson form at M = 1e7 | arXiv:1711.00025 (via search) | not confirmed in that paper's text |
| Roche lobe | R_L/a = 0.49 q^2/3 / (0.6 q^2/3 + ln(1 + q^1/3)), q = M_accretor / M_donor | Eggleton 1983, ApJ 268, 368 | via citing papers; standard |
| tidal truncation | ~0.9 R_L; or 0.60 a / (1 + q) | arXiv:astro-ph/0208527; arXiv:2005.12595 citing Paczynski 1977, Warner 1995 | citations only |

Changes from P0:

- The hot-flow limit falls from alpha^2 (0.01) to 0.2 alpha^2 (0.002) for the
  ADAF, and a luminous hot flow (LHAF) continues to 0.07 alpha (0.007).
- The slim / super-Eddington boundary moves from an invented mdot = 10 to the
  convention l = 1.
- The self-gravity radius is in R_g, not r_s: P0 was 2x too large.
- Tidal truncation 0.8 -> 0.9 R_L, and wind-fed binaries get no Roche-lobe
  radius.

Spread to carry into P2 (no gate yet): ADAF limit factor 3 (0.1-0.3 alpha^2,
up to ~1 alpha^2 in older work) and alpha itself (0.05-0.2 from simulations,
per a summary of Yuan & Narayan Sec. 3.2, not read verbatim); thin bound 0.3
is a convention tied to H/R <~ 0.1; self-gravity radius at least a factor 5
(Collinson measured edges, the 500 vs 2150 normalisations).

Cross-check of the two self-gravity forms for the quasar case (M 1e8, l 0.1,
alpha 0.1, eps 0.122, beta^b = 1): Laor & Netzer via Collinson gives 386 r_s,
Goodman eq. 9 gives ~540 r_s (my arithmetic), a factor 1.4; beta^b < 1
(b = 1) lowers Goodman's value.  Together with Collinson's measured edges
(~0.22 r_sg) the physical outer radius of a quasar disk is ~10^2-10^3 r_s.

The thin-disk bound uses the same l as the selector: McClintock et al. define
Mdot_Edd with the spin-dependent efficiency, so l = mdot eta / 0.1 here.

Still to read before P2: Laor & Netzer 1989 itself (eq. 18) and the
Eggleton 1983 paper; both are used here only through citing papers.

## Prototype results (P1 values)

`python3 -I scripts/accretion_regime_selector_proto_v1.py` (alpha 0.1):

| case | mdot | regime | boundary | r_out [r_s] | max H/r | T_peak [K] |
| --- | --- | --- | --- | --- | --- | --- |
| Sgr A* (M 4.3e6, 1e-8 Msun/yr) | 1.1e-7 | hot-adaf | - | n/a | n/a | n/a |
| M87* (M 6.5e9, 1e-3 Msun/yr) | 7.0e-6 | hot-adaf | - | n/a | n/a | n/a |
| Cyg X-1 soft (21 Msun, 0.02 L_Edd, wind-fed) | 0.011 | thin | hot/thin | n/a (wind-fed) | 0.012 | 4.7e6 |
| LMC X-3 (7 Msun, 0.1 L_Edd) | 0.15 | thin | thin/slim | 1.7e5 | 0.064 | 5.7e6 |
| quasar (1e8, 0.1 L_Edd, a 0.8) | 0.082 | thin | thin/slim | 386 | 0.063 | 1.2e5 |
| NLS1 (1e6, mdot 5) | 5 | super-eddington | - | 5.6e3 | (2.6: thin formula invalid) | - |
| ULX (10 Msun, mdot 100) | 100 | super-eddington | - | 1.7e5 | (37: invalid) | - |
| current W3/T3 (1e8, 0.001 L_Edd) | 8.2e-4 | hot-adaf | adaf/lhaf | 20 (explicit) | n/a | n/a |

The classification still matches the accepted picture for every named object:
Sgr A* and M87* hot flows; Cyg X-1 at its state boundary; LMC X-3 the
thin-disk continuum-fitting standard.  The current W3/T3 setting stays
outside the thin-disk domain (an ADAF, near the LHAF boundary).  For slim and
super-Eddington flows the thin H/r formula exceeds 1, the expected signal that
the thin model must not be used there.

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
| P1 | characterise references: thresholds, conventions, outer-radius rules, with source and spread | done 2026-12-09 (table above); two originals still read only through citations |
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
- The self-gravity radius is verified only as quoted by Collinson et al.;
  measured disk edges sit ~5x inside it, so it is an upper bound.
- The hot-flow limits come from one model family (Xie & Yuan 2012 parameters).
