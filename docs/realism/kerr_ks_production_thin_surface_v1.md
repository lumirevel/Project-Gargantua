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

## Independent reference checks (2026-12-03)

`scripts/validate_kerr_thin_surface_mino_reference.py` rebuilds each sampled
pixel's launch covector in binary64 from the render metadata and integrates
the Carter-separated BL equations in Mino time (second-order form, no
turning-point bookkeeping, DP5 at `1e-11`), then compares terminal class,
disk radius, `g` and `mu` with the CollisionInfo64 dump.  It is an
independent formulation written for this repository, not an external code.
Gates: class agreement >= 99.9%, p99 relative `|dr|`, `|dg|` and p99
`|d mu|` <= 1e-4, max relative `|dg|` <= 1e-3.

300x300 camera-rendered NT reference, stride 4 (5625 rays each):

| case | chart | class agreement | rel dr p99 | rel dg p99 | rel dg max | dmu p99 | gates |
| --- | --- | --- | --- | --- | --- | --- | --- |
| a=0.92 | KS | 1.00000 | 5.3e-6 | 4.6e-6 | 1.7e-5 | 1.4e-6 | pass |
| a=0.99 | KS | 1.00000 | 6.3e-6 | 9.9e-6 | 7.2e-5 | 1.7e-6 | pass |
| a=0.998 | KS | 1.00000 | 6.7e-6 | 1.2e-5 | 5.1e-5 | 2.1e-6 | pass |
| a=-0.9 | KS | 1.00000 | 1.5e-5 | 4.2e-6 | 1.3e-5 | 2.0e-6 | pass |
| a=0.92 near pole-on | KS | 1.00000 | 1.5e-6 | 1.1e-6 | 2.7e-6 | 8.2e-7 | pass |
| a=0.99 near pole-on | KS | 1.00000 | 1.6e-6 | 1.6e-6 | 5.6e-6 | 8.0e-7 | pass |
| a=0.92 | BL | 1.00000 | 2.4e-5 | 1.6e-5 | 1.7e-4 | 7.4e-6 | pass |
| a=-0.9 | BL | 1.00000 | 5.6e-5 | 1.4e-5 | 6.3e-4 | 7.0e-6 | pass |
| a=0.92 near pole-on | BL | 1.00000 | 3.8e-6 | 2.2e-6 | 4.9e-2 | 3.4e-6 | **fail** |

The BL failure is the near-axis error the KS chart removes.  External code:
`benchmark_nt_flux_sim5.py` (pinned SIM5, spins -0.998...0.998) passes for
the Page--Thorne source with max float relative error 5.0e-6 above its flux
gate.

`benchmark_kerr_thin_surface_sim5.py` traces the same sampled pixels with
pinned SIM5's direct geodesic integrator (`sim5raytrace.c`, precision factor
1e-3; the backward ray is run as its time reverse, Kerr a -> -a).  Stride 6
(2500 rays per case), KS render vs SIM5:

| case | rays with SIM5 Carter err < 1e-4 | class agreement there | rel dr median | rel dg median | rel dg p99 |
| --- | --- | --- | --- | --- | --- |
| a=0.92 | 2313 | 1.00000 | 2.7e-6 | 7.0e-7 | 4.5e-4 |
| a=0.99 | 2355 | 1.00000 | 2.6e-6 | 7.4e-7 | 1.7e-3 |
| a=0.998 | 2367 | 1.00000 | 2.9e-6 | 8.0e-7 | 2.3e-3 |
| a=-0.9 | 2242 | 1.00000 | 1.5e-6 | 3.5e-7 | 2.2e-5 |
| a=0.92 near pole-on | 2373 | 1.00000 | 8.6e-7 | 2.5e-7 | 2.0e-4 |
| a=0.99 near pole-on | 2418 | 1.00000 | 9.1e-7 | 3.2e-7 | 4.4e-4 |

All class disagreements over all rays are KS = horizon against SIM5 =
escape/step limit, on rays where SIM5's own Carter constant has failed
(its BL integrator cannot reach r_+).  The high-spin p99 tails are SIM5
integration error: on the same rays the binary64 Mino reference agrees with
KS to <= 7.2e-5 in g.  Blacklight (pinned Docker image) and Gyoto have not
been run.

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

## Far field and wide disks (2026-12-04)

Three changes let the KS path render distant cameras and wide disks (`--rcp 150`).

1. **Far-field step cap.** Beyond r = 64 M the affine step cap is
   `max(8h, 0.02 r)` instead of a fixed `8h`. With the fixed cap, a camera at
   about 444 M traced 160×90 in 93 s, and 705 escaping rays failed closed on
   the step limit. With the new cap it takes 2.0 s with no failures. The
   near-camera Mino-time reference is unchanged.
2. **Escape-radius cap.** The escape radius is now
   `max(min(mult·re, re + max(2 rs, re/2)), r_obs + max(2 rs, r_obs/8))`.
   For the default disk (re ≈ 16 M) the observer term wins, so nothing
   changes. For rcp 150 the escape radius drops from 900 M to 450 M. The
   validators `validate_kerr_ks_primary_candidate_render.py` and
   `benchmark_kerr_ks_primary_candidate_blacklight.py` mirror this formula.
3. **Escape band.** Near the escape sphere, the binary32 interval event
   certificate can stay ambiguous at every step size. Near-equatorial rays
   then creep to within about 1e-4 M below R and fail closed (Q=11).
   - When the certificate is unresolved, a ray now escapes from its parent
     state if all of these hold:
     - it is future-directed (p_t < 0);
     - it is outgoing (x·ẋ > 0);
     - it is beyond every source (r > r_out);
     - it is within `max(1e-5 R, 64 × 2e-5)` M below R.
   - The bending left over that band is far below one pixel.
   - Horizon, disk and direct-event failures still fail closed.
