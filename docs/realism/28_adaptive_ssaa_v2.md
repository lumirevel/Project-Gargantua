# Adaptive SSAA 2 v2 (observation pipeline: sampling, performance)

Status: contract v1 fixed 2026-12-08, before any validation run.

Parent: `6b220a9` (doc 27, branch `exp/volume-path-cache`).  Lumi chose
adaptive SSAA (2026-12-08) and then lowered the Kerr volume video target to
1080p SSAA 2, 30 s, static camera.

## Why

`--ssaa 2` traces four rays per output pixel.  Doc 17 (v1) tried to refine
beyond the base grid on a 960 x 540 thin-disk frame and failed its cost gate:
the eddy texture was finer than the raw pixel over most of the disk.  Here the
question is the other direction: start from one ray per output pixel and
trace the full 2 x 2 only where the base samples show that the pixel is not
resolved.

Characterization (camera S1, KS volume, no contract; /private/tmp/bh_ks/assaa2):
one ray per pixel (C), the SSAA 2 grid (S2) and a 4 x 4 grid as the pixel
integral reference (T), flux-weighted luminance error against T:

| frame | S2 error | C error | refined at tau 0.1 + dilation | adaptive error |
| --- | --- | --- | --- | --- |
| 640 x 360 | 0.93 % | 4.5 % | 34 % of pixels | 0.935 % |
| 4K centre (fov / 6) | 0.42 % | 1.6 % | 15 % (25 % of disk pixels) | 0.49 % |

The refined fraction was the same at disk times 0 and 5.

## Definition

For `--ssaa 2 --adaptive-ssaa TAU` (raw grid 2W x 2H, block = output pixel):

1. Base: one ray through the centre of every output pixel, the same launch
   as an `--ssaa 1` render of W x H at the same camera.  Its record fills all
   four raw pixels of the block.
2. Flags, per block, from the base linear HDR: the terminal class (disk /
   horizon / sky, from the record's `w`) differs from any in-frame
   8-neighbour, or the base luminance is above the dark floor (1e-3 x the
   99th percentile of lit base luminance) and the relative standard
   deviation of luminance over the in-frame 3 x 3 neighbourhood exceeds TAU.
   The flag set is dilated by one block.
3. Refine: the four raw rays of each flagged block, traced exactly as
   `--ssaa 2` traces them (same launch expression and kernel path).
4. The raw grid (refined blocks: four rays; others: four copies of the base
   record) goes through the unchanged trace ledger, linear HDR writer,
   downsample and compose.

Every ray is an ordinary primary ray; geodesics, transfer and source physics
are untouched.  The estimator of an unrefined pixel is its centre sample
instead of the 2 x 2 mean.

## Change

- Kernel `renderBHClassicAdaptive` (buffers 16 - 19): dense base (mode 1),
  dense refine (mode 2), tiled assemble (mode 3, copies only).
- `RenderAdaptiveSSAA`: base and refine rays are dispatched in dense 1-D
  chunks of 4096 rays (`BH_ADAPTIVE_CHUNK` overrides) in 64 x 64-block tile
  order, two command buffers in flight; a failed chunk is retried up to three
  times (records are disjoint, so a retry is idempotent) and logged.  Each
  pass is then assembled through the normal tiled trace phase.
- Why dense chunks: a dispatch's GPU time follows its slowest rays and only
  about two command buffers overlap.  A tile that traces a quarter of its
  pixels cost as much as a full tile (first prototype: slower than
  `--ssaa 2`), and chunks spanning whole image rows always contained the
  expensive photon-ring region.  The same effect makes `--tile-size 64` 2.2x
  faster than 32 on the volume route with byte-identical output (128 trips
  the GPU watchdog on this machine).
- `--adaptive-ssaa TAU` requires `--ssaa 2`, the GPU HDR-intermediate
  compose path and the tiled collision64 trace; it refuses TAA, ray bundles,
  the KS primary candidate kernel, observer worldlines and
  `--disk-time-sweep` (combining with the path cache is a later step).
- Memory: base records W x H x 64 B, refine records 4 x refined x 64 B, two
  index arrays; 1080p: about 130 MB + up to 530 MB.

## Dev results (S1, 640 x 360, `--tile-size 64`)

- Refined 34.3 % of pixels; rays 0.593 of `--ssaa 2`.
- Identity: every refined block byte-identical to the `--ssaa 2` raw; every
  other block holds four copies byte-identical to the `--ssaa 1` 640 x 360
  render's pixel.
- Error against 4 x 4: adaptive 0.935 %, `--ssaa 2` 0.932 %.
- Time: `--ssaa 2` 65 s, adaptive 52 s (base 21.8 s, refine 30.1 s); one
  earlier run had a GPU recovery (one chunk retried) and is excluded.

## Contract v1 (fixed before any validation run)

Products: parent = doc 27 product `b8b0945` (wt_pcv / dd_pcv); product = the
commit that adds this code (named in "Result v1"), built from the identical
tree.  Runner and logs: /private/tmp/bh_ks/val28.  `--adaptive-ssaa 0.1`.

### Scenes (none rendered before this contract)

KS volume `mri-eddy-volume-v1`, KS chart, doc 23 `PB` flags with
`--tile-size 64` (physics v2 drops `--disk-radiative-efficiency`); camX,
camZ in r_s:

| id | spin | camX | camZ | fov | roll | rcp | physics | disk time | output |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Z1 | 0.75 | 32 | 2.2 | 42 | 4 | 150 | v1 | 7 | 640 x 360 |
| Z2 | 0.92 | 40 | 6 | 34 | -5 | 150 | v2 | 130 | 640 x 360 |
| Z3 | -0.4 | 24 | 1.2 | 50 | 9 | - | v1 | 3 | 640 x 360 |
| Z4 | 0.85 | 28 | 3.5 | 38 | -2 | 150 | v1 | 20 | 960 x 540 |

Per scene: `--ssaa 2` (S2), adaptive (A), `--ssaa 1` at W x H (C) and
`--ssaa 1` at 4W x 4H (R4, the 4 x 4 reference); all HDR raws.

### Gates

- **Y0 Unchanged without the flag.** N1 - N3 (doc 26) and Z1 S2 HDR raw
  byte-identical between parent and product.
- **Y1 Identity.** In every A raw, each 2 x 2 block is either byte-identical
  to the S2 block or four records byte-identical to the C pixel.  The number
  of blocks that are not four copies is at most the refined count the run
  prints.
- **Y2 Accuracy.** Against R4 (block-of-16 mean), luminance, pixels above
  1e-3 x the 99th percentile of R4: flux-weighted error of A <= 1.25 x that
  of S2, and the 99th percentile of per-pixel relative error of A <= 1.25 x
  that of S2, on every scene.
- **Y3 Speed.** Process wall time, two interleaved pairs (S2, A) per scene,
  mean: A / S2 <= 0.95 on every scene and geometric mean <= 0.85.  A run with
  a cancelled tile, an in-flight backoff or a retried adaptive chunk is
  rerun, its log kept.

A failure is reported as a failure.  Thresholds are not changed after a
result; a follow-up needs a new contract version written before its run.

## Risks

- An unrefined pixel is a point sample.  Sub-pixel structure that leaves no
  trace in the base neighbourhood (doc 17's flag-2 limit) is missed; Y2
  measures how much error that leaves.  In a video the unrefined pixels may
  shimmer more than `--ssaa 2`; the flag set is recomputed per frame.
- The gain shrinks as the refined fraction grows (busy, wide-field frames).
- Dense chunks of 4096 rays are near the GPU watchdog on this shared
  machine; a recovery is retried, not hidden.
- Not yet combined with the doc 27 path cache (`--disk-time-sweep`).
