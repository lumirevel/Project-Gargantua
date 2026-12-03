# Kerr--Schild Production Thin Surface v1

Status: production render default for Kerr razor-thin surface renders
(`--kerr-chart auto`, 2026-12-03).  This is a renderer default, not a
scientific promotion: `GEO-KS-1` and the paper-grade admission lane remain
Boyer--Lindquist-bound until the evidence listed under "Open items" exists.

## What it is

`trace_kerr_ks_thin_surface_ray_v1` (`Blackhole/Metal/volume_rt.metal`)
integrates Kerr primary rays in the outgoing Cartesian Kerr--Schild chart of
the source-free candidate (`kerr_ks_thin_event_certificate_v1.md`):

- same observer launch (`ks_primary_candidate_observer_from_bl_v1`), with
  `q.u_obs = 1`;
- same unprojected DP5(4) controller, run at the candidate's validated
  relative tolerance `1e-6` regardless of `--kerr-tol`;
- fail-closed caps on normalized `|2H|`, `p_T`, `p_phi` and Killing tensor
  drift, never projected back.  The caps are the candidate's `2e-4` for the
  first 100 accepted steps, then `2 * tol * N_accepted`, at most `2e-3`
  (DP5 is not symplectic; the drift of an error-controlled ray grows about
  linearly with path length, so a fixed cap rejects long photon-ring paths
  by construction).  Projection onto `H = 0` was tried and rejected: it moved
  the drift into `p_phi` / `K`;
- same horizon/escape event certificate and direct fractional-DP5 commit.

The chart is regular on the polar axis and through the horizon, so the
Boyer--Lindquist pole clamp, near-axis null projection and flyby rescue are
not used on this route.

## Disk event

The razor-thin disk is the KS plane `z = 0`, where the Kerr radius is
`r^2 = x^2 + y^2 - a^2`.

1. Every simple root of the represented cubic-Hermite `z(s)` in `(0,1]` is
   enumerated over its monotone pieces (critical points of the cubic).  A root
   at `s = 0` belongs to the previous segment; a zero critical value is a
   tangency and is not a crossing.
2. Each root is confirmed with fresh fractional DP5 states from the untouched
   parent at the ends of its monotone piece, then refined by Illinois regula
   falsi on fresh DP5 states until `|z| <= 2e-6 max(1, |X|)` or the bracket is
   below `1e-6` of the step.  No state is interpolated.
3. Surrogate/direct sign disagreement, a cap violation, or non-convergence
   leaves the segment unresolved: the parent is retried at half step and the
   ray fails closed at `h_min` (terminal diagnostic `noise = 18`).
4. Crossings outside `(r_emit_min, r_out)` pass through.  A disk root after a
   committed horizon/escape fraction is ignored.

Like the candidate certificate, this certifies the represented step and the
DP5 error/invariant gates, not the continuum geodesic.

## Emission

The event state is mapped to Boyer--Lindquist, which is regular on the
equator, by inverting the launch map `T' = -t + T_s(r)`,
`phi' = phi - Phi_s(r)`:

- `t = T_s(r) - T'`, `phi = phi' + Phi_s(r)`, `p_theta` unchanged,
  `p_r = p_r' + T_s'(r) p_T' - Phi_s'(r) p_phi'`;
- conserved constants `q_t = -p_T'`, `q_phi = x p_y - y p_x`.

The hit is committed through `trace_commit_kerr_refined_surface_hit`, the
unchanged tail of the BL Kerr commit factored into one function.  Fluid
kinematics, `g`, Page--Thorne temperature, limb angle `mu_emit` and source
sampling are therefore shared code between the two charts.

## Scope and selection

`--kerr-chart auto|bl|ks` (`Params.kerrChartMode`, the former pad at offset
328).  `auto` selects KS when the metric is Kerr, the disk physics mode is the
razor-thin surface (0), no volume transport is enabled, and the run is not the
source-free candidate, a paper-grade admission (`--science-certification`),
or an observer-worldline render; otherwise BL.  `ks` is refused in those
excluded lanes.  Kerr `a = 0` keeps the Schwarzschild planar route.
Validators that test the BL integrator itself pin `--kerr-chart bl`.
Render metadata records `kerrChart`.

## Validation (2026-12-03, Apple GPU, safe-precise Release)

- Refactor: BL output after factoring the commit is byte-identical to the
  previous BL render; the source-free candidate's collision dump is
  byte-identical.  `--validate-packed-abi` passes.
- 300x300 camera-rendered NT reference, a=0.92, BL vs KS collision records:
  terminal class agrees on 89999/90000 rays; on 26375 common disk hits
  relative `|dg|` median 1.0e-6, p99 1.9e-5; relative `|dT|` median 2.3e-6;
  `|d mu|` median 7e-7.  The largest `g` differences (~1%) are BL rays that
  pass within ~1e-4 rad of the pole (BL flyby approximation).
- a=-0.9: class agreement 89998/90000; relative `|dg|` median 8.5e-7.
- Near pole-on (theta_obs ~ 2.3 deg): class agreement 90000/90000; relative
  `|dg|` median 2.1e-7.
- 600x600 realistic view, a=0.92: 0 failed rays on KS; 99.76% of pixels
  identical to BL.  The differing pixels are BL speckles on the image of the
  south polar axis (e.g. 135 against neighbours of 7) that KS does not have.
- Trace time 2.3-2.6x lower than BL (600x600: 17.6 s vs 46.0 s).

- High spin (after the two fixes below): a = 0.95, 0.99, 0.998 at 600x600,
  a = -0.99 and a near pole-on a = 0.99 view at 300x300 render with 0 failed
  rays.

## Resolved issues

- a >= ~0.943: source radii were floored at `r_s = 2M` (the Schwarzschild
  horizon), which moved the Page--Thorne inner edge from the ISCO to 2M and
  returned `T = 0` for valid hits; ~1.3k of 90k rays failed closed at
  a = 0.99 in both charts.  The floor is now the event horizon
  (`disk_source_floor_norm`).  Commit-stage diagnostics: 21 = `k.u_emit`,
  22 = source temperature, 23 = emission angle.
- a >= 0.99: a few photon-ring rays per frame hit the fixed `2e-4` drift cap;
  resolved by the path-length-aware caps above.

## Known issues

- The BL chart still fails closed at a = 0.99 (128 invalid rays near
  r = 1.14M, 2 rejects).  KS is the default for these renders.
- Compose-side presentation helpers still floor some radii at `r_s`; they do
  not feed the physical thin-surface radiance but should be audited.
- The innermost photon-ring strands are thinner than a pixel at 1 ray/pixel
  and render as broken dots; use supersampling for them.

## Open items before scientific promotion

- External Blacklight/Gyoto/SIM5 comparison of KS disk-hit decisions and `g`.
- Paper-grade admission evidence and ledger entries recorded on the KS route.
- Observer-worldline (slow-light) validation on KS.
- A bound on the surrogate-to-continuum geodesic error.
