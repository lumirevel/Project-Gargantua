# Kerr-Schild thin route: radius-proportional step cap v1 (physics: geodesics)

Status: contract, fixed 2026-12-06 before any validation run.  Parent:
`kerr_ks_production_thin_surface_v1.md` (KS thin route and its binary64
Mino reference).

## What changes

a80ad82: on the KS thin-surface route (`trace_kerr_ks_thin_surface_ray_v1`
with no volume medium) the affine step cap becomes
`max(8 h, far-field rule, 0.1 r)` instead of `8 h` (far-field rule unchanged:
`0.02 r` beyond 64 M).  DP5(4) error control, the conservation caps and the
certified event search are unchanged.  Not changed: the KS volume march
(`mri-eddy-volume-v1`), the BL chart, the Schwarzschild routes, the KS
vacuum candidate.

## Why

Profile (2026-12-06, 1280 x 720, a = 0.92, camX 60 camZ 5 fov 30 roll -8,
rcp 150): KS thin trace 26.6 s against 0.6 s for the Schwarzschild route.
A step-count probe gave ~730 accepted steps per ray (p99 1,620) at ~0.1 %
rejections: the fixed 0.08 M cap, not the error control, set the step.

## Prototype findings (exploration; not scored)

- `--h` sweep 0.01 / 0.04 / 0.16 / 0.64 (cap 8 h): trace 26.6 / 9.5 / 5.3 /
  3.5 s.  Against the binary64 Mino reference (300 x 300, stride 4) the
  error fell with the larger cap (a = 0.92: rel dr p99 3.5e-5 -> 1.1e-5),
  consistent with binary32 round-off accumulated over many steps.
- Radius-proportional cap 0.1 r (this change): trace 3.7 s; Mino reference
  a = 0.92 / 0.99, default and rcp 150 disks: all gates pass, every p99
  equal or lower than the old route.
- The KS volume route is not changed: its radiance moved by 0.3 % (p50) and
  7 % (p99) under an `--h` change because its transfer sub-samples follow
  the step partition; that convergence question is separate work.

## Validation scenes (none looked at before this contract)

Geometry scenes, source `thin-disk-visible-reference`, KS chart,
`--presentation-mode camera-rendered --background off`, 400 x 400
`--ssaa 1 --collisions-out`:

| id | spin | camX | camZ | fov | roll | rcp |
| --- | --- | --- | --- | --- | --- | --- |
| K1 | 0.92 | 60 | 5 | 30 | -8 | 150 |
| K2 | 0.998 | 40 | 10 | 35 | 0 | 150 |
| K3 | -0.9 | 30 | -12 | 40 | 20 | default |
| K4 | 0.5 | 8 | 3 | 70 | 0 | 150 |
| K5 | 0.99 | 2 | 60 | 30 | 0 | 150 |
| K6 | 0.92 | 200 | 2 | 12 | 0 | 150 |
| K7 | 0.92 | 60 | 5 | 6 | 0 | 150 |
| K8 | 0.99 | 30 | 20 | 10 | 15 | default |

K7 and K8 frame the photon ring (near-critical rays).  Both products (old:
wip 37a20db; new: a80ad82, fresh isolated derived data) render every scene.

## Reference

`scripts/validate_kerr_thin_surface_mino_reference.py`, unchanged (binary64
Carter-separated Mino time, DP5 at 1e-11), `--stride 4` (10,000 rays per
scene).

## Acceptance (fixed now)

- K-G0 (scope): with the new product, byte-identical to the old product:
  (a) KS volume `mri-eddy-volume-v1`, 1280 x 720, the profile scene, HDR raw;
  (b) `--kerr-chart bl` thin, 400 x 400, K1 camera, collision dump;
  (c) Schwarzschild `mri-eddy-thin-disk-v1`, 1280 x 720, profile camera,
  HDR raw.
- K-G1 (accuracy, per scene K1 - K8, new product): the validator's gates
  pass (class agreement >= 99.9 %; p99 rel dr, p99 rel dg, p99 |d mu| <=
  1e-4; max rel dg <= 1e-3).
- K-G2 (non-inferiority, per scene): new class agreement >= old class
  agreement - 1e-4, and for each of rel dr, rel dg, |d mu|: new p99 <=
  max(2 x old p99, 1e-5).
- K-G3 (no fail-closed): every new run exits 0 with no invalid ray.
- K-G4 (radiance, `mri-eddy-thin-disk-v1`, 1280 x 720 HDR raws, new vs old,
  on the profile scene and on K3 and K5 cameras with their spins): class
  agreement >= 99.99 %, disk relative luminance p50 <= 1e-4 and p99 <= 2e-3,
  flux ratio within 1e-3 of 1.  Every class-mismatch pixel is arbitrated
  with the reference (new route right, or within one pixel of a class
  boundary of the reference).
- K-G5 (performance): new KS thin trace time on the profile scene <= 0.5 x
  old (same machine, `--tile-size 256`).

A failure is reported as a failure; thresholds are not changed after a
result.  A follow-up needs a new contract version fixed before its run.

## Risks

- Spins, cameras and disk sizes outside K1 - K8; moving observers
  (worldline launch) are not exercised.
- The binary64 Mino reference is an independent formulation written for this
  repository, not an external code.
- K-G4 is route-vs-route, not against an external radiance reference.
