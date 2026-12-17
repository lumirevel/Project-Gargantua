# Adaptive SSAA 2 v2 (observation pipeline: sampling, performance)

Status: contract v1 fixed 2026-12-08, before any validation run.  Result v1
(2026-12-08): Y0 - Y3 PASS.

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

## Result v1 (2026-12-08)

Product `953d219` (wt_asv / dd_asv, every tracked file under `Blackhole/`
and `scripts/` checked against the commit); parent `b8b0945` (dd_pcv).
Runner, logs, outputs: /private/tmp/bh_ks/val28 (`val.sh`, `val.out`,
`score.py`).

Reruns allowed by the contract: Z1_S2_R and Z4_A_1 each exited with code 3
(GPU hang on the shared machine) once and were rerun; their logs are kept
as `*_fail1.log`.  No kept run had a cancelled tile, backoff or retried
adaptive chunk.

Runner fix (after the run, no scene or threshold change): the runner adds
`--hdr-intermediate --hdr-out` to every direct run, and on that path the
binary writes no `--collisions-out` file (the doc 26 runner note), so the
N2 comparison ran on two missing files and printed DIFF.  N2 was rerun for
both products through the pipeline without the HDR flags, as doc 27 did:
collision files (10,240,000 B) and PNGs byte-identical.  The first-pass N2
HDR raws are byte-identical too.

**Y0 PASS.**  N1, N2 (rerun), N3 and Z1 `--ssaa 2` byte-identical between
parent and product.

**Y1 to Y3**, `--adaptive-ssaa 0.1`:

| scene | refined | Y1 | flux error A / S2 | p99 A / S2 | wall A / S2 (s) | ratio |
| --- | --- | --- | --- | --- | --- | --- |
| Z1 | 33.0 % | PASS | 0.889 % / 0.885 % (1.005) | 1.000 | 53.0 / 70.1 | 0.755 |
| Z2 | 41.4 % | PASS | 1.782 % / 1.781 % (1.000) | 1.004 | 79.7 / 95.0 | 0.839 |
| Z3 | 18.2 % | PASS | 0.979 % / 0.957 % (1.023) | 1.000 | 28.8 / 52.1 | 0.553 |
| Z4 | 38.1 % | PASS | 0.453 % / 0.420 % (1.079) | 1.011 | 79.9 / 98.7 | 0.810 |

Y3 geometric mean 0.730 (gate 0.85).  Y1: no block is neither an S2 block
nor four copies of the C pixel; the non-copy blocks are fewer than the
refined count on every scene.  Walls per run: Z1 A 53.04, 52.87 / S2 70.01,
70.23; Z2 79.92, 79.52 / 95.24, 94.70; Z3 28.76, 28.79 / 51.49, 52.66; Z4
80.15, 79.72 / 99.29, 98.16.

Speed against the refined fraction: the wall ratio is about 0.35 + rays
ratio x 0.75 here; dense chunks trace about 25 % slower per ray than full
64-pixel tiles, so a frame that refines more than about 60 % of its pixels
would not gain.

## Risks

- An unrefined pixel is a point sample.  Sub-pixel structure that leaves no
  trace in the base neighbourhood (doc 17's flag-2 limit) is missed; Y2
  measures how much error that leaves.  In a video the unrefined pixels may
  shimmer more than `--ssaa 2`; the flag set is recomputed per frame.
- The gain shrinks as the refined fraction grows (busy, wide-field frames).
- Dense chunks of 4096 rays are near the GPU watchdog on this shared
  machine; a recovery is retried, not hidden.
- Not yet combined with the doc 27 path cache (`--disk-time-sweep`).

## Port check v1 (fixed 2026-12-17, before any port run)

Docs 26 - 28 were validated on a branch cut from `fe13602` and never merged.
Branch `perf/volume-chain-on-wip` replays their nine commits onto wip
`4c810c0`.  Conflict resolutions: the retired lite collision kernels and the
`collisionLite32Enabled` field (deleted on wip by `93dfccf`) are dropped from
the incoming code; the trace input uses the doc 27 helper.  Two follow-ups on
the port: the adaptive SSAA guard no longer tests the deleted field, and the
volume sweep honours `--disk-time-sweep-start` and drains an autorelease
pool per batch (the wip sweep fixes `571d97b`, `f7db726`).

Products: parent P = wip `4c810c0` (dd_difffar); product R = the port
(dd_volchain); original O = `exp/adaptive-ssaa-v2` `776b829` (fresh
isolated build).  Scenes and flags exactly as docs 26 - 28 (U1 - U6,
W1 - W4, Z1 - Z4, N1 - N3).  Runner and logs:
`~/bh_toolchain/mri_work/volchain/val`.

Identity gates (as the contracts, re-run in full):

- **P0** (doc 26 M0 / M1, doc 27 X0, doc 28 Y0): N1 - N3 and U1 - U6 HDR
  raws (N2: collision dump) of R, table on and `BH_MRI_EDDY_MODE_TABLE=0`,
  byte-identical to P.
- **P1** (doc 27 X1): W1 - W4 sweep frames of R (cache on; W1 also
  `BH_PATH_CACHE=0`), HDR raw and PNG, byte-identical to R's standalone
  render at that disk time; the W3 log reports pool overflow.  New: W1
  swept with `--disk-time-sweep-start 2` writes only f002, f003, each
  byte-identical to the full sweep's.
- **P2** (doc 28 Y1 - Y2 by transfer): Z1 - Z4 adaptive HDR raws of R
  byte-identical to O's.  If any differs, Y1 and Y2 are run in full on R
  (C and R4 references) and the transfer is reported as failed.

Speed gates (thresholds of the contracts; two interleaved pairs on a
representative subset, since the code is unchanged):

- **P3** (doc 26 M3): U1 and U5, summed trace GPU time, table off vs on on
  R: on / off <= 0.85 per scene.
- **P4** (doc 27 X2): W1 at 640 x 360, sweep 0:35:5, batch 8, cache off vs
  on on R, sweep wall time: on / off <= 0.85.
- **P5** (doc 28 Y3): Z1 and Z4, process wall time, S2 vs A on R:
  A / S2 <= 0.95 per scene.

A run with a cancelled tile, an in-flight backoff, a retried adaptive chunk
or a GPU-hang exit 3 is rerun, its log kept.  A failure is reported as a
failure; thresholds are not changed after a result.

## Port check v1 result (2026-12-17)

Run on the shared machine (another user GPU job active throughout).
Runner and logs: `~/bh_toolchain/mri_work/volchain/val`.

Deviation from the fixed text: P was built from a fresh worktree of wip
`4c810c0` (dd_wip4c8), not dd_difffar, because `run_pipeline.sh --no-build`
accepts only a binary built from the same tree.  Same commit, same code.

- **P0 PASS.**  N1, N3 HDR and U1 - U6 HDR (table on and
  `BH_MRI_EDDY_MODE_TABLE=0`) byte-identical to P.  N2: the first runner
  passed `--collisions-out` to the binary instead of the pipeline, so no
  dump was written and the compare printed DIFF; rerun through the
  pipeline, both dumps 10,240,000 bytes, identical.  U4 table off: six
  attempts each lost tile 142 to a GPU recovery logged as innocent-victim
  (an external process reset the GPU; the same tile takes 0.5 - 1.1 s in
  every other run); per the rerun rule these were discarded, and a clean
  rerun (no cancelled tile) is identical to P.
- **P1 PASS.**  22 compares: W1 - W4 sweep frames, W1 with
  `BH_PATH_CACHE=0`, and W1 swept from start 2 (wrote only f002, f003),
  each HDR raw and PNG byte-identical to the standalone render; the W3 log
  reports pool overflow (rays beyond the pool traced fresh).
- **P2 PASS.**  Z1 - Z4 adaptive HDR raws of R byte-identical to O
  (identical refined-pixel counts 33.00 / 41.44 / 18.16 / 38.14 %).
- **P3 PASS.**  Trace GPU time on / off: U1 0.601, 0.599; U5 0.588, 0.591.
- **P4 PASS.**  W1 sweep wall on / off: 0.683, 0.688.
- **P5 PASS.**  Process wall A / S2: Z1 0.746, 0.765; Z4 0.820, 0.811
  (one Z4 S2 run hit a GPU-hang exit 3 and was rerun, log kept).

All six gates pass.  The speed ratios are in line with the original
contracts (doc 26 0.68, doc 27 0.59 - 0.69, doc 28 0.73) and both pairs of
each agree; absolute times carry shared-GPU noise.
