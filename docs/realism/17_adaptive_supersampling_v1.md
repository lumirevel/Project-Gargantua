# Adaptive supersampling v1 (observation pipeline)

Status: contract written 2026-12-05, before any adaptive result.

## What a pixel is

A camera pixel records the radiance integrated over its footprint.  The
renderer estimates that integral with point samples (rays).  `--ssaa N`
places N x N samples in every output pixel.  Adaptive supersampling places
more samples only where the base samples are known or predicted to
under-resolve the integral.

This is a sampling change in the observation pipeline.  Geodesics, hit
logic, emissivity, redshift and transfer are untouched: refinement rays go
through the same trace function as the base rays, only at other sub-pixel
positions.

## Definition

- Base raw: the existing raw HDR (W x H float4 records, one ray per raw
  pixel centre).  It is never modified.
- Refinement: for every flagged raw pixel, K x K sub-rays (K = 2 in v1) at
  the centres of a K x K grid inside the raw pixel, offsets
  ((i + 0.5) / K - 0.5, (j + 0.5) / K - 0.5) raw pixels.  Each sub-ray is
  stored as an ordinary raw record (same terminal / sentinel convention).
- The refined raw pixel value is the mean over its K^2 sub-samples of the
  compose-resolved linear radiance (disk shading, horizon capture black,
  deferred sky with its lensed footprint).  The K^2 stratified sub-samples
  replace the centre sample; they are not mixed with it.
- Everything downstream (exposure histogram, camera PSF taps, lens
  pyramid, display) reads the refined value through the same per-raw-pixel
  accessor, so a refined pixel behaves exactly like an unrefined one with a
  better integral.  Neighbour sky directions for the lensed starfield are
  still taken from the base records.
- Storage: sidecar `<raw>.refine` (header, sorted flagged pixel indices,
  K^2 records per flagged pixel), written by the trace run that wrote the
  raw (same process, same parameters), hashed in the run metadata.

## Flag policy (fixed before validation)

A raw pixel is refined if any of:

1. Terminal boundary: its class (disk hit / horizon capture / sky escape)
   differs from any of its 8 neighbours.
2. Disk pattern: it is a disk hit and the relative standard deviation of the
   luminance of the disk hits in its 3 x 3 neighbourhood exceeds 0.05
   (the disk texture or the lensing compression of it varies on the pixel
   scale; measured on the HERO-1 raw this marks 6.6 % of output pixels).
3. Photon-ring window (static Schwarzschild observer aimed at the hole
   only): its impact parameter b, from the exact static-observer launch
   angle, lies in [b_c - 3 db_px, b_c + 0.9 M] with b_c = 3 sqrt(3) M and
   db_px the impact-parameter step of one raw pixel at b_c.  This catches
   the n >= 1 ring images (Gyoto: up to b - b_c = 0.88 M) even where all base
   samples miss them.  For other metrics or observers this term is off and
   the run says so.

The flag set is then dilated by one raw pixel.

## Acceptance (fixed before validation)

Validation frame: the HERO-1 scene at 960 x 540 with `--ssaa 2` (base raw
1920 x 1080).  The approved HERO-1 raw (3840 x 2160, same camera) samples
exactly the K = 2 sub-ray positions of every base raw pixel, so it is the
brute-force reference.

- A1 (same rays): refinement records against the reference records at the
  same positions: terminal class identical for >= 99.99 % of sub-rays;
  disk-hit RGB within 1e-4 relative for >= 99.9 %.  Residual differences
  must sit at near-critical rays (binary32 launch sensitivity, H-P3).
- A2 (compose path): a refinement file whose K^2 records are copies of the
  base record composes byte-identically to no refinement.
- A3 (flag coverage), on disk-only pixels, linear luminance, pixel integral
  E = mean of the 2 x 2 reference records, error e = |base - E|:
  - flagged pixels hold >= 90 % of the total error sum;
  - unflagged pixels: p99.9 of e / E <= 2 %.
- A4 (cost): refinement rays <= 50 % of the base ray count on the HERO-1
  frame.

A failure is reported as a failure; thresholds are not changed after a
result.

## Known limits

- Display-space SSAA averaging of the existing `--ssaa` downsample is
  unchanged (risk in doc 16); refinement averages in linear radiance inside
  one raw pixel.
- Flag 2 is post hoc: a pattern finer than the base sampling that happens to
  give near-equal base samples is not seen.  A3 measures how much error that
  leaves.
- The TAA accumulation path averages raw float4 records including the
  sentinel `w`, which is wrong for mixed pixels; adaptive refinement does
  not use it and refuses to combine with `--taa-samples`.
