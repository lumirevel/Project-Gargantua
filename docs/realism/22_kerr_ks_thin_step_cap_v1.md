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

## Result v1 (2026-12-06): FAILED (K-G1 on K2, K4, K6, K7; K-G4 on R3; K-G0b not scorable)

Products: old dd_bd (37a20db code), new dd_v22 (26fdc6c; first build used
for K1 - K8, a fresh rebuild for the rest, which reproduces K1
byte-identically).  Runs and scores in /private/tmp/bh_ks/val22 (`val.sh`,
`rerun_*.sh`, `bl*.sh`, `score22.py` -> `score22.json`).

| Gate | Result | Notes |
| --- | --- | --- |
| K-G0a | PASS | KS volume raw byte-identical |
| K-G0b | not scorable | `--kerr-chart bl` fails closed in both products on the K1 camera (rcp 150: 90,450 step-limit rays; default disk: 159,893) with identical failure telemetry; no frame to compare.  The first BL run of `val.sh` was invalid: its later `--kerr-chart bl` lost to the earlier `--kerr-chart ks` |
| K-G0c | PASS | Schwarzschild raw byte-identical |
| K-G1 | FAIL (K2, K4, K6, K7) | K1, K3, K5, K8 pass (K8 fails on the old route).  The old route fails the same gates on the same four scenes with equal or larger values |
| K-G2 | PASS (K1 - K8) | class agreement equal on every scene; every p99 new <= max(2 x old, 1e-5); e.g. K2 dr 2.9e-6 vs 1.8e-5, K8 dg 1.1e-5 vs 2.4e-4 |
| K-G3 | PASS | every new run exit 0, no fail-closed run |
| K-G4 | FAIL (R3) | R0: 0 mismatches, p50 3.0e-5, p99 8.1e-4; R5: 0, 2.4e-5, 4.0e-4; R3 (a = -0.9): 4 class mismatches (not arbitrated), p99 9.6e-3 > 2e-3 |
| K-G5 | PASS | profile scene trace 3.7 s vs 26.9 s (0.14 x) |

Diagnosis (after the result, not part of the gates):

- K2, K4: the validator's escape radius is `3 r_obs` (247 M, 51 M), inside
  the rcp 150 disk (300 M); the reference escapes rays that the render
  hits on the outer disk (K4: 5,671 render hits beyond 51 M).  A validator
  limitation, identical for both routes.
- K6 (camX 200), K7 (ring zoom): single rays with rel dg 5.5e-2 (r 11.2 M)
  and 7.1e-2 (r 3.3 M), the same on the old route (5.5e-2, 6.6e-2); K6 rel
  dr p99 1.2e-4 on both routes.  Which side is wrong is not established.
- R3: the 2,300 pixels with rel > 1e-2 have median luminance 5e-3 against
  2.2e6 for all disk pixels (about nine orders fainter); the four class
  mismatches are not arbitrated.

Status: not validated, not merged.  Next: a contract v2 fixed before its
run (validator escape radius from the render rule; diagnosis of the K6 /
K7 rays; R3 class mismatches arbitrated) on scenes not used in v1.

## Contract v2 (fixed 2026-12-06, after Result v1, before any v2 run)

Route under test: unchanged, a80ad82 (cap `max(8 h, far-field rule,
0.1 r)` on the KS thin route).  Validator: e1c0437.  Old product: wip
37a20db.  New product: a80ad82 code (worktree at e1c0437, no source
difference), fresh isolated derived data.  Every scene below is new; none was rendered or
scored before this contract.

### What changed from v1, and why (stated because it follows the v1 result)

1. Validator escape radius (commit before the run): the reference escape
   sphere is the larger of `3 r_obs` and the renderer's own escape radius
   (`trace_outer_escape_radius_for_observer_m`).  v1 K2 and K4 failed because
   the reference escaped rays that the render hit on the outer disk.
2. Tighter scored reference plus a convergence filter (`--rtol 1e-13
   --converge-rtol 1e-11 --converge-rel 1e-4`).  The scored reference is
   traced at DP5 tolerance 1e-13 instead of 1e-11, and each ray is traced
   again at 1e-11.  A ray whose class differs, or whose disk radius differs
   by more than 1e-4 relative (the K-G1 gate), between the two traces is
   *reference-unconverged*: left out of K-G1 / K-G2 statistics, listed, and
   bounded by K-G1u.  Reason (diagnosis on v1 data, after the v1 result): on
   K6 px (190, 214) the 1e-11 reference gave r = 11.15 M, 1e-12 gave 6.80 M,
   1e-13 gave 6.38 M, and the render 6.33 M; the v1 failure there was the
   reference's, not the route's.  On ordinary rays 1e-11 and 1e-13 differ by
   1e-6 to 6e-6 relative, well inside the 1e-4 filter.
3. Class-mismatch arbitration is now mechanised (`--pixels`): for each K-G4
   class-mismatch pixel, both products dump collisions at the same
   resolution and camera, and the reference traces that pixel and its eight
   neighbours (`--pixels`, same `--rtol 1e-13 --converge-rtol 1e-11`) on
   the new product's 1280 x 720 collision dump.
4. K-G0b uses a BL scene that renders (`--maxSteps 20000`); the v1 BL camera
   fails closed in both products.

The K-G4 radiance metrics and every threshold are unchanged from v1.

### Geometry scenes (K-G1, K-G2, K-G3)

Source `thin-disk-visible-reference`, KS chart, `--presentation-mode
camera-rendered --background off`, 400 x 400 `--ssaa 1 --collisions-out`,
validator `--stride 4 --rtol 1e-13 --converge-rtol 1e-11`:

| id | spin | camX | camZ | fov | roll | rcp |
| --- | --- | --- | --- | --- | --- | --- |
| L1 | 0.7 | 45 | 8 | 35 | 5 | 150 |
| L2 | 0.95 | 25 | -6 | 45 | -12 | default |
| L3 | -0.6 | 80 | 15 | 20 | 0 | 150 |
| L4 | 0.3 | 12 | 4 | 60 | 30 | 150 |
| L5 | 0.998 | 100 | 3 | 15 | 0 | 150 |
| L6 | 0.85 | 50 | 1 | 8 | 0 | 150 |
| L7 | -0.95 | 35 | 25 | 12 | -20 | default |
| L8 | 0.9 | 6 | 2 | 80 | 0 | 150 |

L6 and L7 frame the photon ring; L3 and L7 are retrograde (the v1 K-G4
failure was retrograde).

### Acceptance v2 (fixed now)

- K-G0 (scope), new product byte-identical to old:
  (a) KS volume `mri-eddy-volume-v1`, 1280 x 720, L1 camera and spin, HDR raw;
  (b) `--kerr-chart bl` thin, 200 x 200, a = 0.5, camX 20, camZ 5, fov 50,
  `--maxSteps 20000`, collision dump (both products must exit 0);
  (c) Schwarzschild `mri-eddy-thin-disk-v1`, 1280 x 720, L1 camera, HDR raw.
- K-G1 (accuracy, per scene, new product, converged rays): the validator's
  gates pass (class agreement >= 99.9 %; p99 rel dr, p99 rel dg, p99 |d mu|
  <= 1e-4; max rel dg <= 1e-3).
- K-G1u (filter bound, per scene): reference-unconverged rays <= 1 % of
  the sampled rays (<= 100 of 10,000).  The filter depends only on the
  pixel and camera, so it is the same set for old and new and cannot favour
  either route.  Basis (v1 data, before this contract): the ring zooms K6
  and K7 have 48 and 46 such rays (0.5 %), all on the photon ring, where the
  render agrees with the 1e-13 trace more closely than the 1e-11 trace does.
- K-G2 (non-inferiority, per scene, converged rays): new class agreement >=
  old - 1e-4; for each of rel dr, rel dg, |d mu|: new p99 <= max(2 x old
  p99, 1e-5).
- K-G3 (no fail-closed): every new run exits 0 with no invalid ray.
- K-G4 (radiance, `mri-eddy-thin-disk-v1`, 1280 x 720 HDR raws, new vs old)
  on three cameras with their spins: S1 = L2, S2 = L3, S3 = L7.  Class
  agreement >= 99.99 %, disk relative luminance p50 <= 1e-4 and p99 <= 2e-3
  (pixels that are disk in both), flux ratio within 1e-3 of 1.  Every
  class-mismatch pixel is arbitrated: the pixel passes if the new route's
  class equals the reference class at that pixel, or the reference class
  changes within the 3 x 3 neighbourhood (a reference class boundary).
  A pixel whose reference is unconverged counts as not arbitrated.
- K-G5 (performance): new KS thin trace time on the profile scene (a = 0.92,
  camX 60, camZ 5, fov 30, roll -8, rcp 150; reused from v1 because it is
  the profiled scene) <= 0.5 x old, same machine, `--tile-size 256`.

A failure is reported as a failure; thresholds are not changed after a
result.

### Risks (v2)

- The convergence filter removes the rays nearest the photon orbit from the
  accuracy gates; K-G1u bounds how many, and they are listed, but their
  render values are not validated by this contract.
- K-G4 remains route-vs-route.

## Result v2 (2026-12-06): FAILED (K-G4 on S1 and S3); every other gate passes

Products: old dd_bd (37a20db code), new dd_v22b (worktree at e1c0437, code
of a80ad82, fresh derived data).  Runs and scores in
/private/tmp/bh_ks/val22v2 (`val.sh`, `coll.sh`, `coll_old.sh`, `score.py`
-> `score.json`, `g4.py` -> `g4.json`, `arb.py` -> `arb.json`).  The first
new KS volume render (K-G0a) stopped on a GPU watchdog hang at tile 7/15
(`vol_new_hang1.log`); the rerun is the scored one.  The `--collisions-out`
renders of `val.sh` with `--hdr-intermediate` wrote HDR, not collision
records; the arbitration dumps were rendered again without that flag
(`coll*.sh`), and their classes equal the scored HDR classes on every pixel.

| Gate | Result | Notes |
| --- | --- | --- |
| K-G0a | PASS | KS volume raw byte-identical (rerun after the hang) |
| K-G0b | PASS | BL collision dump byte-identical, both exit 0 |
| K-G0c | PASS | Schwarzschild raw byte-identical |
| K-G1 | PASS (L1 - L8) | max over scenes: dr p99 1.4e-5 (L7), dg p99 2.8e-6, dg max 6.1e-5; class agreement 100 % |
| K-G1u | PASS | unconverged rays 0 - 36 per 10,000 (L6 36, L5 9, L3 8, L7 5) |
| K-G2 | PASS (L1 - L8) | new p99 <= old p99 on every scene except dmu on L4 / L8 (1.4e-6 vs 7.7e-7; 1.3e-6 vs 7.4e-7, under the 1e-5 floor) |
| K-G3 | PASS | every new run exit 0, no fail-closed run |
| K-G4 | FAIL (S1, S3) | S2: 0 mismatches, p50 1.7e-5, p99 3.5e-4, flux 1.000003 (PASS); S1: 1 mismatch (arbitrated), p50 7.1e-5, p99 5.1e-3 > 2e-3; S3: 101 mismatches (class agreement 99.989 % < 99.99 %; 71 arbitrated, 30 with an unconverged reference), p50 2.6e-4 > 1e-4, p99 0.25, flux 1.00042 |
| K-G5 | PASS | profile scene trace 3.8 s vs 28.2 s (0.13 x) |

Diagnosis (after the result, not part of the gates):

- On L7 (the S3 camera, a = -0.95, fov 12) the old route itself fails
  K-G1: dr p99 3.7e-4, dg max 1.4e-3; the new route: 1.4e-5, 3.5e-5.
- S3, 300 random disk pixels with rel luminance difference > 2e-3 (of
  25,795), each traced by the reference (1e-13) on both products' 1280 x 720
  dumps: rel dr median / p99 / max new 2.4e-6 / 3.6e-4 / 4.3e-4, old 6.9e-5 /
  5.0e-3 / 1.4e-2; rel dg p99 new 3.8e-5, old 6.8e-4.  The S3 radiance
  difference is the old route's geometric error.
- S3 class mismatches: the new route equals the reference class on 99 of
  101 pixels, the old route on 2.
- S1, same sampling of 300 of 7,838 pixels: rel dr p99 new 5.4e-6, old
  1.1e-4; those pixels have median luminance 8e-6 against 3.5e4 for the
  disk.

K-G4 compares the new route with the old one, so it can only pass a change
that moves no pixel by more than 2e-3; on S1 and S3 it fails because the old
route is the less accurate one.  The gate is not changed after the result.

Status: not validated, not merged.  The route is unchanged; a follow-up
needs a contract v3 fixed before its run, with a radiance gate scored
against the reference rather than against the old route.
