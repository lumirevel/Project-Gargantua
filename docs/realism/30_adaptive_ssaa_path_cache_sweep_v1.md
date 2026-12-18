# Adaptive SSAA in the volume path-cache sweep v1 (observation pipeline: sampling, performance)

Status: contract v1 fixed 2026-12-19 (Lumi), before any validation run.

Parent: `8408d53` (`wip/2026-07-snapshot`, doc 29 merged).  Branch
`perf/adaptive-ssaa-sweep`.  Lumi asked to speed up the KS volume video
(2026-12-18) and chose `--adaptive-ssaa 0.03` for video after the tau
characterization below.

## Why

The KS volume video is rendered with `--disk-time-sweep` and the doc 27 path
cache, at `--ssaa 2`.  Doc 28 adaptive SSAA (one base ray per output pixel,
the 2 x 2 rays only where the base samples show an unresolved pixel) was
validated on stills only and refuses `--disk-time-sweep`.  This doc combines
the two and adds the check doc 28 listed as a risk: in a video the unrefined
pixels may shimmer more than `--ssaa 2`.

## Definition

For every frame of a sweep batch, the output is by definition the doc 28
adaptive frame at that disk time: the same base rays, its own flags from its
own base pass, its own refined blocks.  Only the scheduling changes:

1. Base rays of all frames are indexed by slot = position in the 64 x 64-block
   tile order.  Slots are processed in bands; in each band the first frame of
   the batch traces fresh and records its outer path segments (doc 27), the
   other frames replay their own rays.
2. Each frame is assembled from its base records, and its flags are computed
   from its own base linear HDR (doc 28 rule, unchanged).
3. Refine rays are indexed over the union of the batch's flagged blocks
   (slot = 4 x union index + sub-pixel).  The first frame records every union
   slot of a band (it keeps only its own blocks); each other frame traces only
   its own flagged blocks (mode 4, a subset of the union) and replays.
4. Each frame is assembled (mode 3) and composed as before.

Ray launch, geodesics, transfer and source physics are untouched; the path
cache is exact (doc 27), so every frame must equal the standalone
`--ssaa 2 --adaptive-ssaa TAU` render at its disk time byte for byte.

## Change

- Kernel `renderBHClassicAdaptive`: path-cache buffers 12 - 15 and a subset
  list at 20; mode 4 (dense refine of a subset); ray slot drives the cache
  band.  With the cache off the ray is traced exactly as in doc 28.
- `RenderAdaptiveSSAA.runSweepBatch`: the batch driver above; `dense()` takes
  a slot range, a cache binding and a subset list; `tileOrder` shared with
  `run`.  `run` (stills) passes the off binding.
- `RenderVolumeSweep`: with `--adaptive-ssaa` the cache is sized in ray slots
  (width 1, band a multiple of the 4096-ray chunk, 24 KiB planned pool per
  slot) and the batch goes through `runSweepBatch` instead of the tile bands.
- `RenderSetup`: the adaptive kernel is chosen before the path-cache kernel.
- `ParamsBuilder`: `--adaptive-ssaa` with `--disk-time-sweep` is accepted on
  the KS volume path-cache route, still refused elsewhere.
- Memory per batch of n frames at 1080p (output 1920 x 1080): base records
  n x 133 MB, refine records n x about 220 MB at 42 % refined, plus the cache
  pool (2 GiB default).

## Prototype and characterization (no contract; ~/bh_toolchain/asc)

Dev build of this tree (dd_asc, before the product commit), output 640 x 360 (raw 1280 x 720),
`--tile-size 64`, 4 frames per sweep, wall clock.  GUI warm-serve was running
on the same GPU during these runs.

Identity (S1, disk times 0..3): every sweep frame's HDR raw and PNG
byte-identical to the standalone adaptive render, cache on and off.

Tau at 60 fps real disk speed (S1, dt 0.0238; SSAA 2 + cache sweep 123 s).
Flicker = frame-to-frame luminance change of the adaptive frames minus that
of the SSAA 2 frames, per output pixel; "8-bit" = sRGB code of L / p99:

| tau | wall | vs SSAA 2 | pixels with 8-bit flicker > 2 | max 8-bit |
| --- | --- | --- | --- | --- |
| 0.1 | 53 s | 0.43 | ~111 per frame | 15 |
| 0.05 | 75 s | 0.61 | 18 | 10 |
| 0.03 | 99 s | 0.80 | 3 | 4 |
| 0.02 | 109 s | 0.88 | 0 | 2 |

Most flicker sits in never-refined pixels (point samples on moving eddy
texture), not in blocks toggling between refined and unrefined, so refining
the union of the batch's flags would not remove it.

Tau 0.03 on five dev cameras, 30 fps real disk speed (dt 0.0476):

| cam | spin | camX | camZ | fov | refined | A / S2 wall | flicker / motion (mean) | frac 8-bit > 2 | max 8-bit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | 0.8 | 35 | 3 | 40 | 31 % | 0.75 | 0.017 | 2.2e-5 | 4 |
| W1 | 0.7 | 26 | 2 | 44 | 30 % | 0.83 | 0.017 | 3.9e-5 | 4 |
| W2 | 0.9 | 45 | 5 | 32 | 29 % | 0.72 | 0.028 | 5.2e-5 | 4 |
| N1 | 0.85 | 48 | -5 | 30 | 30 % | 0.79 | 0.031 | 1.4e-4 | 6 |
| F1 | 0.8 | 10 | 35 | 40 | 39 % | 0.85 | 0.014 | 3.6e-4 | 7 |

Geometric mean A / S2 0.79.  Still error |A - S2| mean 4e-5 .. 1.1e-4 of p99.

## Contract v1 (fixed 2026-12-19, before any validation run)

Products: parent = `8408d53` built from a clean worktree; product = the
commit that adds this code (named in "Result v1"), built from the identical
tree.  Runner and logs: ~/bh_toolchain/val30.  `--adaptive-ssaa 0.03`,
`--tile-size 64`, KS volume `mri-eddy-volume-v1`, KS chart, pipeline
defaults otherwise.  Sweeps: 4 frames, `start:start + 3 dt:dt`, dt 0.0476
(30 fps at real disk speed), batch 4.

### Scenes (none rendered before this contract)

| id | spin | camX | camZ | fov | roll | disk time start | output |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V1 | 0.8 | 35 | 3 | 40 | 7 | 200 | 640 x 360 (video camera S1, new times) |
| V2 | 0.6 | 30 | 8 | 36 | -3 | 60 | 640 x 360 |
| V3 | -0.5 | 40 | 1.5 | 30 | 0 | 15 | 640 x 360 |
| V4 | 0.9 | 14 | 28 | 45 | 5 | 300 | 640 x 360 |
| V5 | 0.8 | 35 | 3 | 40 | 7 | 400 | 1920 x 1080 (video shape) |

Per scene: adaptive sweep with cache (A), SSAA 2 sweep with cache (S2),
standalone adaptive at each of the 4 disk times (P); V1 - V4 also an
adaptive sweep with `BH_PATH_CACHE=0` (A0).  All HDR raws kept.

### Gates

- **X0 Unchanged without the combination.** Parent vs product, byte-identical
  HDR raw: V1 S2 sweep (all 4 frames); V1 standalone `--ssaa 2` at disk time
  200; V1 standalone adaptive (`--adaptive-ssaa 0.1`, doc 28 path) at disk
  time 200.
- **X1 Identity.** Every A frame (and A0 frame) HDR raw byte-identical to the
  P render at its disk time, on every scene.
- **X2 Flicker.** Per consecutive frame pair, per scene, on output-pixel
  luminance (2 x 2 mean of the raw), p99 of the S2 frames' lit luminance as
  the scale, extra flicker = (A_t - A_t-1) - (S2_t - S2_t-1):
  - mean |extra flicker| <= 0.05 x mean |S2_t - S2_t-1|;
  - fraction of output pixels whose 8-bit sRGB extra flicker exceeds 2 codes
    <= 1e-3;
  - max 8-bit extra flicker <= 12 codes.
- **X3 Speed.** Process wall time, A vs S2 sweep; V1 - V4 two interleaved
  pairs (mean), V5 one pair.  A / S2 <= 0.92 on every scene and geometric
  mean <= 0.85.  A run with a cancelled tile, an in-flight backoff or a
  retried adaptive chunk is rerun, its log kept.

A failure is reported as a failure.  Thresholds are not changed after a
result; a follow-up needs a new contract version written before its run.
Estimated run time on an idle machine: about 2 hours (V5 about 1 hour).

## Risks

- Flicker is measured against SSAA 2, not against a converged pixel
  integral; SSAA 2 itself shimmers on sub-pixel eddies.
- Four frames per scene; slow drifts over many seconds are not seen.
- Refined fraction is per frame; a frame with much more structure costs more,
  and a wide face-on frame (F1, 39 - 42 %) gains least.
- Pool overflow (rays beyond the pool trace fresh) keeps identity but costs
  time; at 1080p more bands are needed.
- Dense 4096-ray chunks are near the GPU watchdog on this shared machine; a
  recovery is retried and logged, not hidden.
