# Binet trace route as the Schwarzschild thin-disk default v1 (physics: geodesics)

Status: contract, fixed 2026-12-06 before any validation run.  Parent:
doc 20 (Binet route, validated on HERO-1 in Result v3).

## What changes

1. Route fix (be68535): the Binet crossing window hands the production
   segment `phiStop = target + delta` instead of `target`.
2. Default: the Binet route (`FC_TRACE_ROUTE = 1`) becomes the default
   trace route.  `BH_TRACE_ROUTE=integrated` selects the integrated route
   (the pre-change default); `BH_TRACE_ROUTE=binet` stays accepted.
3. Scope gate in the kernel: the Binet route is engaged only for the
   Schwarzschild surface trace with `FC_PHYSICS_MODE == 0` (thin source),
   no disk volume, and an exact plane launch (static camera launch).  Thick,
   precision, GRMHD and volume modes, worldline observers and all Kerr
   metrics keep the integrated route unchanged.

## Why

doc 20 measured ~35x less trace time on HERO-1 at the production
integrator's accuracy.  Keeping the route behind an environment variable
means no render benefits.  Before making it the default, its scope has to
be shown on scenes other than HERO-1.

## Prototype findings (2026-12-06, exploration; not scored)

Five extra static-camera scenes (B: camX 60 camZ 30 fov 30; C: camX 20
camZ 20 fov 45; D: camX 10 camZ 60 fov 30; E: camX 200 camZ 2 fov 12; F:
camX 8 camZ 3 fov 70; all roll 0, rs units) rendered at 1920 x 1080
`--ssaa 2` with both routes:

- Trace time 10x - 90x lower (integrated 37 s - 5:17, Binet 3.2 - 4.5 s).
- Route-vs-route radiance (doc 20 S2 metrics) passed on all five.
- Class mismatches, arbitrated with the doc 20 double reference:
  - C: the Binet route lost 2 regular n = 0 hits (r 18.1 M) - the window
    bug fixed by be68535; after the fix C has 0 mismatches.
  - D: the integrated route is wrong on 2 pixels whose disk crossing is at
    the periapsis (dr/dphi ~ 0, r 18.75 M); it marks them invalid and the
    trace fails closed (exit 3).  The Binet route gets them right.  This is
    a pre-existing integrated-route defect, recorded here, not fixed here.
  - E: 2 pixels at r = 300.000145 M, 1.45e-4 M outside r_out (edge).

## Validation scenes

A = HERO-1 (camX 60 camZ 5 fov 30 roll -8), B - F as above, and two scenes
not looked at before this contract: G: camX 30 camZ -15 fov 40 roll 20
(observer below the disk plane); H: camX 120 camZ 40 fov 20 roll 0.  All
other flags are the HERO-1 base (val20 `BASE`).  Product: a fresh build of
the implementation commit with an isolated derived-data path.

## Reference

doc 20 `ref20.py` (double RK4 in the plane angle, landing on every
crossing), with the camera (position, roll, fov) and the escape radius
(`max(450, r0 + max(4, r0 / 8))` M, the production rule) taken per scene;
otherwise unchanged.  Samples: seed 22 (not used before), per scene 12,000
uniform, 4,000 ring-window, min(4,000, population) class-boundary pixels,
on 3840 x 2160 `--ssaa 1 --collisions-out` frames.

## Acceptance (fixed now)

- D0 (opt-out): with `BH_TRACE_ROUTE=integrated`, HERO-1 `--ssaa 2` and
  `--ssaa 4` raws are byte-identical to the approved raws (e73d2e3b and
  7267047a).
- D1 (scope gate): HERO-1 camera with `--disk-mode thick`, 1920 x 1080
  `--ssaa 1`: the default product is byte-identical to the
  `BH_TRACE_ROUTE=integrated` product.
- D2 (geodesic accuracy, per scene A - H, default route = Binet):
  - D2a: class and order agree with the reference on >= 99.99 % of sampled
    pixels outside |b - b_c| < 1e-4 M, and every route mismatch lies in that
    band or at a disk edge (crossing radius within 1e-4 rs of r_in or
    r_out).  Integrated-route mismatches are reported, not gated.
  - D2b: on agreeing n = 0 disk hits with |b - b_c| >= 0.05 M, p99.9 of
    |dr| / r, |d phi_world|, |dt| / t, |dg| / g, |d mu| each <= 1e-5.
  - D2c (pooled over all eight scenes): on agreeing hits with
    |b - b_c| >= 0.02 M and (n >= 1 or |b - b_c| < 0.05 M), per quantity,
    per-ray errors floored at 1e-9: geometric mean of route / integrated
    <= 1.25, and route p99.9 <= 2 x integrated p99.9 or both <= 1e-5.  At
    least 2,000 rays pooled.  Per-scene values are reported.
  - D2d: every sampled pixel with |b - b_c| < 0.02 M has a byte-identical
    collision record in both routes.
- D3 (radiance, per scene, 1920 x 1080 `--ssaa 2` raws, route vs
  integrated): terminal class agreement >= 99.99 %, disk-pixel relative
  luminance p50 <= 1e-4 and p99 <= 2e-3, flux ratio within 1e-3 of 1.
  Every class-mismatch pixel is checked against the reference: the route
  is right, or the pixel is at a disk edge or in the 1e-4 M band.  A scene
  whose integrated run fails closed (as D in the prototype) is compared on
  the raw it wrote, and the failure is reported.
- D4 (HERO-1 end to end): default-route `--ssaa 4` trace <= 37.9 s with 0
  discarded buffers, and the approved film command on that raw differs
  from d3708821 by > 2 LSB on <= 0.5 % of pixels.
- D5 (HERO-1 photon-ring orders): doc 20 S3 on the seed-22 HERO-1 sample.

A failure is reported as a failure; thresholds are not changed after a
result.  A follow-up needs a new contract version fixed before its run.

## Debug outputs

Per scene: collision frames of both routes, the S1 json and samples, the
D3 json and the mismatch arbitration list; HERO-1 film stage sheet.

## Risks

- Scenes outside A - H (moving observers are out of scope by the gate;
  very close cameras inside ~4 rs; disks with r_in < 6 M) are not covered.
- The integrated-route periapsis defect (prototype scene D) remains for
  `BH_TRACE_ROUTE=integrated` and for out-of-scope modes that use the
  integrated Schwarzschild surface route.
- Pipeline-archive cache keys change for the default; the first render
  after the change recompiles.

## Result v1 (2026-12-06): FAILED (periapsis-on-plane crossings); D0, D1, D4, D5 PASS

Product dd_bd from 97d038d.  Runs and scores in /private/tmp/bh_ks/val21
(`val.sh`, `ref21.py`, `score21.py`, `d3only.py`).

| Gate | Result | Notes |
| --- | --- | --- |
| D0 | PASS | `BH_TRACE_ROUTE=integrated`: 2x2 raw == e73d2e3b raw, 4x4 raw == 7267047a raw |
| D1 | PASS | `--disk-mode thick`: default == integrated, byte-identical |
| D2 | FAIL | A, B, C, E, F pass D2a/D2b/D2d (route mismatches 0; n = 0 r p99.9 3.8e-7 - 2.8e-6); D, G, H not scorable: the integrated `--collisions-out` runs of D, G, H and the default run of G failed closed (exit 3, 2 invalid rays each), so no frame was written |
| D2c | PASS (pooled A, B, C, E, F) | 8,944 rays; geometric-mean ratio <= 1.13 (t), p99.9 ratio <= 1.21 (t) |
| D3 | FAIL (G) | A - F, H pass; G: pixel (753, 2675) the route escapes where the reference hits at r 9.30 M (not edge, not band); D and H mismatches are all integrated-route errors |
| D4 | PASS | 4x4 trace 11.2 s (integrated 6:36), 0 discards; film vs d3708821 max 1 LSB, 0 % > 2 LSB |
| D5 | PASS | ring order count and flux shares identical (max diff 0) |

Cause of every failure (diagnosed with the double reference): the ray's
disk crossing lies at its periapsis, dr/dphi ~ 0 (reference s' at the
crossing 1e-10 - 2e-8).  The integrated Schwarzschild surface route marks
such rays invalid or as escapes (prototype D; D, G, H here), and the Binet
route inherits the defect inside its crossing window, which runs the same
integrated segment (G: (675, 3388) invalid in both routes; (753, 2675)
escape in the route).  The locus of periapsis-on-plane rays is a curve in
the image, so a few pixel centres per frame land on it; one invalid ray
fails the whole render closed.

Status: not validated, not merged.  The next step is a fix of the
periapsis crossing in the integrated segment (it serves both routes) under
a new contract version fixed before its run.

## Contract v2 (2026-12-06, written after Result v1, before any v2 run)

Route: v1 (be68535, 97d038d) plus 7582601, which resolves a thin crossing
at the periapsis at the minimum step instead of ending the ray invalid.
7582601 changes only rays that would otherwise end invalid: the new branch
is reached only where the old code set the root unresolved at the minimum
step, which always ended the ray invalid.  Hence every v1 run that ended
with exit 0 and no invalid ray is byte-identical under v2 (checked on
HERO-1: both routes' collision frames unchanged).

Frames: v1 frames are reused for A, B, C, E, F (both routes; v1 exit 0)
and for the D0 4x4 integrated raw.  New frames, fresh build of the v2
commit: D, G, H (both routes, collisions and 2x2 raws), two scenes not
looked at before this contract - I: camX 15 camZ 8 fov 50 roll -30; J:
camX 40 camZ -40 fov 25 roll 45 - (both routes), the HERO-1 2x2 integrated
raw (D0 re-check), the HERO-1 default 4x4 raw (D4), and D1 (thick) again.

Samples: seed 23 (new), strata as v1 plus a periapsis stratum per scene:
the reference is evaluated on every 8th pixel in x and y; every 8 x 8
block whose coarse sample and a neighbour are both n = 0 disk hits with
opposite signs of s' at the crossing (the periapsis-on-plane curve passes
between them) contributes all its full-resolution pixels; up to 4,000 of
these pixels are drawn (seed 23).  The periapsis stratum counts for D2a
and D2b like the others and its route mismatch count is reported apart.

Acceptance v2: D0 - D5 exactly as v1, on scenes A - J, plus
- D6 (no fail-closed): every v2 run, both routes, ends with exit 0 and no
  invalid ray.

A failure is reported as a failure; thresholds are not changed after a
result.

## Result v2 (2026-12-06): PASS (D0 - D6, scenes A - J)

Product dd_bd from 461f736 (route code = 7582601).  Runs in
/private/tmp/bh_ks/val21b (`val.sh`); scores by `val21/score21b.py`
(seed 23, `ref21b.py` with the periapsis stratum) into
`val21b/score21b.json`; D5 by `val20/score20.py` into `val21b/d5_A.json`.
Samples per scene: 24,000 (12,000 uniform, 4,000 ring, 4,000 edge, 4,000
periapsis).

| Gate | Result | Notes |
| --- | --- | --- |
| D0 | PASS | `BH_TRACE_ROUTE=integrated` 2x2 raw == e73d2e3b raw (re-run on the v2 product); 4x4 == 7267047a raw (v1 frame, unchanged code path) |
| D1 | PASS | `--disk-mode thick`: default == integrated, byte-identical |
| D2a | PASS (A - J) | route mismatches vs reference 0 on every scene except E: 1, at the outer disk edge (explained); integrated mismatches 0 on every scene; periapsis stratum agreement 1.0 for both routes on every scene |
| D2b | PASS (A - J) | 13,965 - 18,064 rays per scene; n = 0 r p99.9 2.9e-7 - 2.6e-6 |
| D2c | PASS (pooled A - J) | 19,457 rays; geometric-mean ratio 1.03 - 1.10, p99.9 ratio 1.01 - 1.10 |
| D2d | PASS (A - J) | 357 - 1,395 near-critical pixels per scene, byte-identical records |
| D3 | PASS (A - J) | class mismatches 0 except E: 2, both at r_out (route hit, reference escape; edge); disk rel p50 <= 4.2e-6, p99 <= 3.7e-4; flux ratio within 4e-7 of 1 |
| D4 | PASS | 4x4 trace 15.3 s, 0 discards; the raw is byte-identical to the v1 raw, whose approved film differs from d3708821 by max 1 LSB (0 % > 2 LSB) |
| D5 | PASS | ring order counts and flux shares identical to the reference (max diff 0; 11 n >= 2 samples outside the band) |
| D6 | PASS | every v2 run, both routes, exit 0, no invalid ray, no fail-closed run (D, G, H integrated and G default failed closed in v1) |

The periapsis fix (7582601) removes the v1 failures: scenes D, G, H now
write frames on both routes, and G pixel (753, 2675) is a hit on the route.

Status: validated on A - J.  The Binet route is the Schwarzschild
thin-disk default within the doc 21 scope gate.

Remaining risks: scenes outside A - J (very close cameras inside ~4 rs,
r_in < 6 M) are not covered; the binary32 launch floor on n >= 1 images
(~2e-4 relative r at p99.9, both routes) is unchanged; the periapsis
branch is accepted only at the minimum step and outside r = 3.5 M (closer
periapsis crossings still end invalid and fail closed).
