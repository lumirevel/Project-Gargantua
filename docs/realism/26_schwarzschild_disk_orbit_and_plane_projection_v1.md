# Schwarzschild disk: orbit sense and ray-plane velocity projection v1 (physics: emitter kinematics)

Status: contract, fixed 2026-12-09 before any validation run.  Branch
`exp/schwarzschild-orbit-sense` from fe13602.

## What changes

Two physics changes in the Schwarzschild routes, committed separately:

**A. Orbit sense.**  The Schwarzschild disk orbits +phi about world +z, as
the Kerr routes' disk does for a > 0 (Omega = 1/(r^3/2 + a)) and as the
Schwarzschild plunge region inside the ISCO already did.  Sites:
`betaPhiCoord = +vphiScale * betaRefPhi` in
`Trace/Geodesics/surface_hit_commit.metalh`,
`Trace/Transport/volume_segment.metalh` and `VolumeTransport/legacy.metal`,
and the matching `ephi` of the (unused after capping) `v_disk` in
`surface_hit_commit.metalh`.  `scripts/benchmark_nt_finite_observer_gyoto_sim5.py`
follows at all three sites: the Gyoto emitter `circularVelocity(..., +1.0)`
(was -1.0) and its comment, and `renderer_omega = +r^-3/2` in the orbit-sign
smoke oracle and in the self-test mutation control.

**B. Exact emitter projection in `disk_schwarzschild_direct_gfactor`.**
The Schwarzschild photon state lives in the ray's orbital plane (spherical r,
phi from `newX` toward `newY`, normal n = newX x newY); the emitter moves
about world +z.  The function used the disk's azimuthal speed as the
plane-phi component and the cylindrical radius as r, which is right only
when the ray plane is the disk plane.  It now takes the emission position
and n, builds the world velocity beta_r rho_hat + beta_phi (z_hat x rho_hat),
projects it on the plane's r_hat = x/|x| and e_phi = n x r_hat (the photon
has no component normal to its plane, so this is exact at any height), keeps
gamma at the full speed, and uses r = |x| in the metric factors.  Callers:
the thick surface commit (hit position), `volume_integrate_segment` (new
last argument `float3 rayPlaneNormal`, forward declaration updated) and
`volume_integrate_thick_sample` (sample position); the Kerr BL volume caller
passes float3(0) (read only on the Schwarzschild chart; both dispatchers
branch on `metric_uses_schwarzschild_chart` first).

Files (seven): `Blackhole/Metal/disk_models.metal`,
`Blackhole/Metal/VolumeTransport/legacy.metal`,
`Blackhole/Metal/Trace/Dispatch/forward_declarations.metalh`,
`Blackhole/Metal/Trace/Geodesics/kerr_bl_volume.metalh`,
`Blackhole/Metal/Trace/Geodesics/schwarzschild.metalh`,
`Blackhole/Metal/Trace/Geodesics/surface_hit_commit.metalh`,
`Blackhole/Metal/Trace/Transport/volume_segment.metalh`.  A and B are
committed separately; the validator is
`scripts/validate_schwarzschild_orbit_v1.py`.

Not changed: Swift, `Params` and every buffer layout, the thin-surface
transfer path (`trace_schwarzschild_thin_transfer_factors` already works in
3-D world vectors), every Kerr g-factor, emissivity, opacity, transfer and
interpreter code.

## Why

- **a -> 0 limit.**  With one camera (camX 30, camZ 8, fov 40, rcp 30,
  `thin-disk-visible-reference`) Kerr on the KS chart at a = 0.01, 0.001,
  0.0001 differs from Schwarzschild by relL1 0.46: the Doppler-bright side is
  on the other side.  Mirroring the Kerr image left-right gives relL1
  4.0e-3, 4.5e-4, 3.8e-5, proportional to a.  The only difference is the
  orbit sense.  (a exactly 0 runs the Schwarzschild tracer: byte-identical.)
- **Doppler-free thick and volume g.**  Collision dumps of the thick route
  (`--disk-mode thick`, same camera) show g identical on the left and right
  image halves at every radius (r 10-12 r_s: 1.111 on both halves, every hit
  blueshifted); the thin route at the same pixels gives 1.075 / 0.848.
  Within the plunge region the sign was opposite to the disk outside it:
  the phi pattern of g just inside the ISCO correlates -0.98 with the
  pattern just outside.

## Prototype findings (exploration; not scored)

`/private/tmp/bh_ks/a0/`, `/private/tmp/bh_ks/orbit/`, product
`/private/tmp/bh_ks/dd_orbit` (A+B), parent product
`/private/tmp/bh_ks/dd_regime` (fe13602 renderer sources).

| check | parent | A only | A+B (exact projection) |
| --- | --- | --- | --- |
| thin S vs Kerr KS a = 1e-4 / 1e-3 / 1e-2, relL1, roll 0 | 0.457 | 3.8e-5 / 4.5e-4 / 4.0e-3 | same (thin path unchanged by B) |
| thin S vs Kerr KS a = -1e-4, unmirrored | - | 3.9e-5 | same |
| thin S vs Kerr KS a = 1e-4 / 1e-3, roll 20 | - | - | 3.1e-5 / 4.5e-4 |
| thin S vs mirrored parent S, relL1; coverage diff | - | 1.3e-10; 0 | same |
| Kerr KS a = 0.8 thin HDR vs parent | - | - | byte-identical |
| thick g, r 3.1-3.5 / 5-6 / 10-12 r_s, left / right mean | 1.242/1.242, 1.166/1.166, 1.111/1.111 | 0.546/0.546, 0.695/0.695, 0.824/0.824 | 1.092/0.590, 1.103/0.726, 1.076/0.847 |
| thin g, same bands | (mirrored) | 1.092/0.589, 1.103/0.726, 1.075/0.848 | same |
| thick corr(g inside ISCO, g outside) over phi | -0.981 | +0.997 | +0.997 |

The Kerr disk orbits +phi for either spin sign (Omega = 1/(r^3/2 + a)), so
Kerr at a = -1e-4 matches the new Schwarzschild image without mirroring.

Also observed, not changed here:

- `--disk-mode thick --tile-size 64 --collisions-out` hits a GPU address
  fault on the parent product too; the default tile size works.
- `--disk-mode precision` with Schwarzschild fails closed (2,192 step-limit
  rays, 6 min) on the parent product, so the volume branch of B cannot be
  scored with this camera.
- Kerr `--disk-mode thick` (a = 1e-4, 1e-3) fails closed (37,672 step-limit
  rays), so thick Kerr/Schwarzschild convergence cannot be scored.
- The Gyoto/SIM5 benchmark's SIM5 checkout under `/private/tmp` lost its git
  objects in a temp cleanup; S-G6 needs it restored (a download, needs the
  user's approval).

## Validation (none run before this contract)

Tool: `scripts/validate_schwarzschild_orbit_v1.py` (stdlib only).  Products:
built from this contract's implementation commits and from fe13602.  Scene
"A0": `--bh-mass 1.989e38 --camX 30 --camZ 8 --fov 40 --rcp 30 --width 640
--height 360 --ssaa 1 --disk-time 0 --exposure-mode auto`, default tile
size, `--roll 0` unless stated.  Thin = `--source-model
thin-disk-visible-reference`; thick = `--disk-mode thick`.

Definitions: L = 0.2126 R + 0.7152 G + 0.0722 B per pixel of the HDR raw;
relL1(A, B) = sum |L_A - L_B| / sum |L_A|; coverage diff = number of pixels
where exactly one of L_A, L_B exceeds 1e-3 x p99(L_A); mirror = column x ->
639 - x.  g = `v_disk.x` of hit records in the collision dump (64-byte
`CollisionInfo`), banded by `emit_r_norm`; left/right = pixel column < 320 /
>= 320.

## Acceptance (fixed now)

**S-G1 (a -> 0, thin).**  New Schwarzschild thin against new-product Kerr
KS thin (`--metric kerr --kerr-chart ks`): roll 0 at a = 1e-4, 1e-3, 1e-2
relL1 <= 1e-4, 1e-3, 1e-2; a = -1e-4 (unmirrored) <= 1e-4; roll 20 at
a = 1e-4, 1e-3 <= 1e-4, 1e-3; relL1 increasing with a on both cameras.

**S-G2 (pure mirror, thin).**  New Schwarzschild thin against the mirror of
the parent's (roll 0): relL1 <= 1e-6, coverage diff 0.

**S-G3 (thick Doppler, tests B).**  Bands r/r_s [3.1, 3.5), [5, 6),
[10, 12), each half: mean thick g within relative 0.01 of mean thin g (new
product, same camera); in each band the halves' mean thick g differ by
>= 10 % of the larger.  (Parent: no asymmetry; A only: no asymmetry.)

**S-G4 (ISCO continuity, thick; tests A with the plunge region).**  corr over
24 phi bins of mean g in [0.85, 0.98) r_isco against [1.02, 1.15) r_isco
>= 0.9, with >= 12 bins of >= 5 hits on both sides.

**S-G5 (Kerr untouched).**  New versus parent product: Kerr KS thin a = 0.8
(A0) and the T3 command below give byte-identical HDR raws; Kerr BL thick
a = 0.5 (A0, `--disk-mode thick --kerr-chart bl`, the only Kerr caller whose
arguments changed) gives identical exit codes and terminal-failure counts,
and byte-identical HDR raws if both exit 0.  T3: `--maxSteps 20000 --preset
realistic --bh-mass 1.989e38 --fcol 1.0 --background off --look linear
--spin 0.8 --metric kerr --kerr-chart ks --source-model mri-eddy-volume-v1
--disk-mode thin --realism-profile mri-eddy-thin-disk-v1
--disk-volume-ks-v1 1 --thin-limb-law grey-eddington-mono-v1 --disk-model
flow --disk-turbulence 0.8 --disk-precision-texture 0.0
--disk-cloud-coverage 0.0 --disk-cloud-optical-depth 10.0
--disk-cloud-aspect 1.5 --teff-model nt --presentation-mode camera-rendered
--disk-cloud-porosity 0 --mri-eddy-physics v2 --disk-cloud-relief 1.0
--disk-mdot-edd 0.001 --camX 30 --camZ 0.4 --fov 57.3 --roll 7 --rcp 20
--width 640 --height 360 --ssaa 1 --disk-time 0 --exposure-mode auto`.

**S-G6 (external).**  The Gyoto/SIM5 `--full-compare`, with the three
benchmark sites above, reaches status `PASS-SCOPED-FAIL-PROMOTION` on the new
product.  If the SIM5 checkout cannot be restored, S-G6 is reported
INCOMPLETE and the contract result is INCOMPLETE, not PASS.

**S-G7 (scope).**  `git diff fe13602..HEAD` touches only the seven Metal
files above, the benchmark script, the validator and `docs/`.

A failure is reported as a failure.  Thresholds are not changed after a
result.

## Audit before commit

A Verification Agent audited the first draft (read-only).  Fixed before this
commit: the negative-spin clause of S-G1 compared against a mirror (wrong:
the Kerr disk orbits +phi for both spin signs); B was exact only on the
equator (now an exact projection with spherical r); the benchmark's two
orbit-sign oracles were missing; the Metal file count; S-G5 referred to a
doc on another branch and did not cover the changed Kerr BL caller; relL1
and coverage were not defined as the tool computes them; one camera only
(roll 20 added).  Confirmed: newX, newY orthonormal so n = newX x newY is a
unit vector with the right sign; gamma at full speed and dropping the
out-of-plane velocity are exact; every caller updated; the plunge helper,
the MRI texture advection and the Swift returning-radiation code were
already +phi; Swift, `Params` and buffer layouts untouched.

## Risks

- Every existing Schwarzschild image changes: the bright side moves to the
  other side (thin: an exact mirror); thick and volume images gain the
  Doppler asymmetry they lacked.  Stored baselines of Schwarzschild renders
  stop matching by design.
- B's volume branch (precision/GRMHD Schwarzschild) is not scored here (the
  probe camera fails closed on the parent too, 2,192 step-limit rays, and
  on the prototype the same).  Thick hits lie within |z|/r <= 1 %, so S-G3
  barely exercises the off-equator part of B.
- Thick-mode textures are fixed in the world frame; the orbit-sense change
  does not mirror them, so thick images are not exact mirrors.
