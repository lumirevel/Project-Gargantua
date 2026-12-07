# Volume path cache v1 (physics: performance, identity-preserving)

Status: contract v1 fixed 2026-12-08, before any validation run.  Result v1
(2026-12-08): X0, X1, X2 PASS.

Parent: `515a945` (doc 26, branch `exp/mri-eddy-mode-table`).  Decision
2026-12-07: the `mri-eddy-volume-v1` 4K SSAA 2, 30 s video uses a static
camera, so the speed work targets exact reuse across frames.

## Why

The KS volume frame on the dev camera S1 (doc 26: spin 0.8, camX 35, camZ 3,
fov 40, roll 7, rcp 150) at 640 x 360 with 32-pixel tiles takes 83 s of
trace GPU time with the mode table.  Scratch profiles (builds that skip or
double one part):

| Part | GPU s |
| --- | --- |
| Outer DP5 stepping and certificates | ~36 |
| Volume march: DP5 sub-states | 11.8 |
| Volume march: eddy field + sample | 18.2 |
| Volume march: slab events, blackbody bands, accumulation | ~17 |

Per ray: 783 accepted outer steps, 187 of them before absorption touch the
slab; 94 % of rays are absorbed.  No outer step was retried because of the
medium (the march's dTau retry never fired on S1).

With a fixed camera in stationary Kerr the outer geodesic (states, steps,
error control, certificates) does not depend on the disk time.  Only the
medium does.  The march sub-step adapts to the sampled dTau, so sample
positions do depend on the medium; they are not cached.

## Change

- `trace_kerr_ks_thin_surface_ray_v1` becomes a wrapper around
  `trace_kerr_ks_ray_core_v1`, which takes a path-cache mode (Off, Record,
  Replay) and the cache buffers.  The wrapper passes Off, so every existing
  caller compiles to the same work.
- Record: after each accepted outer step whose volume march saw a slab
  crossing, the core appends the march inputs (parent X and P, trial X, the
  step, both Hermite derivatives, the march fraction cap and the
  Hamiltonian cap of the gate: 5 float4) to a per-ray chain of 32-segment
  chunks taken from a pool by an atomic bump allocator.  When the ray ends
  it writes a 144-byte header: the end kind and the state the loop would
  continue from.
  - Continue: the ray was absorbed; the header holds the loop state after
    the absorbing step, so a replay whose medium is less opaque goes on
    integrating exactly where the fresh trace would.
  - Terminal: the outer loop ended (horizon, escape, step limit); the header
    holds the post-loop state, status, noise code and outer maxima.
  - None: not cacheable (pool full, a medium-driven outer retry, or a
    diagnostic noise code); that ray is traced fresh in every frame.
- Replay: the core walks the chunks and calls the same
  `trace_kerr_ks_volume_march_v1` with the stored inputs and the current
  frame's medium.  If the ray is absorbed it returns as the fresh trace
  would.  Otherwise it restores the stored state and runs the rest of the
  loop (Continue) or the post-loop code (Terminal).  A march that fails
  (`!ok` or invalid) resets the accumulator and traces the ray fresh.  The
  stored outer maxima are merged with the replay's march maxima, so the
  diagnostics match too.
- A new kernel `renderBHClassicPathCache` (buffers 12 - 15) is used only on
  the volume sweep.  Rays off the KS volume route, or with a ray diagnostic
  flag, go through `trace_single_ray` unchanged.
- Host: `--disk-time-sweep` on the KS volume route (`mri-eddy-volume-v1`,
  metric Kerr, KS chart, physics v1/v2) now runs
  `executeVolumePathCacheSweep`.  Frames go in batches of
  `--disk-time-sweep-batch` (default 8).  Per band of tile rows, the first
  frame records and the other frames replay.  The mode table (doc 26) is
  refilled per frame.  Each frame then composes from its own HDR
  intermediate, compose-only, like a single render.
- Memory: `--path-cache-mib` (default 2048) bounds the cache.  The band
  height comes from a plan of 16 KB pool per ray (the dev camera asked for
  about 4.5 chunks, 11.6 KB, per ray).  The cache buffers are created
  untracked: every tile of a pass binds them, and hazard tracking would
  serialize the in-flight tiles (see "Dev timing").  `BH_PATH_CACHE=0` runs the same loop with every frame traced
  fresh.
- The sweep needs the tiled collision64 + HDR intermediate route and refuses
  the others.  It is not available on the paper-grade transaction path.
- No PackedParams change.  New Metal header `ks_path_cache.metalh`, new
  Swift files `VolumePathCacheV1.swift`, `RenderVolumeSweep.swift`.
  `RenderTracePhaseInput` gains band and cache fields; the traversal walks
  only the band's rows.

## Prototype and dev results (S1 camera only)

- In-kernel prototype (record then replay in one dispatch, scratch build):
  230,400 rays, 0 mismatches, 13,460 rays fell back (not absorbed, before
  the Continue and Terminal kinds existed); HDR identical to the product.
- Product build, 320 x 180, disk times 0, 5, 10, one batch: every sweep
  frame HDR and PNG byte-identical to the standalone render at that time.
  With `--path-cache-mib 64` (5 bands, pool overflow, two batches) also
  identical.
- 640 x 360, 8 frames (0:35:5), batch 8: all frames cache on == cache off.
  Speed: see "Dev timing" below.  A first timing run by mistake kept the
  64 MiB stress setting (about 40 % of rays overflowed) and is discarded.

### Dev timing

S1, 640 x 360, 32-pixel tiles, sweep 0:35:5 (8 frames), batch 8, wall time
of the whole sweep (`volume-sweep done ... total`).  A standalone render of
the same frame: 44.7 s wall (trace 42.4 s, summed tile GPU time 82.6 s: two
tiles in flight overlap, so the GPU sum is about twice the wall time).

- First build: cache off 564 s, cache on 431 - 462 s.  Cache off was 70 s
  per frame against 44.7 s standalone: every tile bound the same cache
  buffers and hazard tracking serialized the two in-flight tiles (summed GPU
  time equal to wall time).  Fixed by creating the cache buffers untracked.
- Untracked build (pool plan then 10 KB per ray: one 320-row band, about
  10 % of the band's rays overflowed and traced fresh), interleaved:
  off 376 s (one cancelled tile, excluded), on 277 s, off 356 s, on 276 s.
  Cache off is back to 44.5 s per frame; cache on 34.5 s per frame;
  on / off = 0.775.  All frames byte-identical to the first cache-off run.
- Per frame (summed GPU, band 0): record 63.5 s, replays 56 - 65 s; cache
  off 84 - 90 s per frame.  Replay is about 0.7 of a fresh trace: it skips
  the outer stepping but redoes the whole march, as designed.  The in-kernel
  prototype gave the same 0.7.

## Contract v1 (fixed before any validation run)

Products: parent `515a945` (wt_mtd / dd_mtd); product = the commit that adds
the code (named in "Result v1"), built from the identical tree (wt_pcv /
dd_pcv).  Runner and logs: /private/tmp/bh_ks/val27.

### Scenes (none rendered before this contract)

KS volume `mri-eddy-volume-v1`, KS chart, doc 23 `PB` flags with
`--tile-size 32` (physics v2 scenes drop `--disk-radiative-efficiency`, as
in doc 26); camX, camZ in r_s:

| id | spin | camX | camZ | fov | roll | rcp | physics | size | sweep | batch | note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W1 | 0.7 | 26 | 2 | 44 | -6 | 150 | v1 | 640 x 360 | 10:25:5 | 4 | 2 bands (192 + 168 rows) |
| W2 | 0.9 | 45 | 5 | 32 | 3 | 150 | v2 | 640 x 360 | 100:120:5 | 3 | batches 3 + 2 |
| W3 | -0.3 | 20 | 1 | 55 | 10 | - | v1 | 640 x 360 | 0:12:4 | 4 | `--path-cache-mib 64` |
| W4 | 0.5 | 33 | 4 | 38 | 0 | 150 | v1 | 320 x 180, SSAA 2 | 3:9:3 | 3 | |

Other routes: N1 - N3 as in doc 26 (KS thin Q1 HDR, KS GEO collisions,
Schwarzschild HDR).

### Gates

- **X0 Other routes and single renders unchanged.** N1 - N3 byte-identical
  to the parent.  Product standalone renders of W1 at t = 10 and W2 at
  t = 100 byte-identical to the parent's (the KS core was refactored).
- **X1 Sweep identity.** For W1 - W4, every product sweep frame (cache on)
  is byte-identical, HDR raw and PNG, to the parent's standalone render at
  that disk time (`--disk-time t`).  W1 also with `BH_PATH_CACHE=0`.  The
  W3 log shows pool overflow (rays traced fresh).
- **X2 Speed.** W1 and W2 at 640 x 360, sweep 0:35:5 (8 frames), batch 8,
  two interleaved pairs (cache off, cache on), product build; wall time of
  the sweep (`volume-sweep done ... total`).  Per scene, mean over the
  pairs: on / off <= 0.85 on each scene.  A run with a cancelled tile or a
  `trace in-flight N -> 1` backoff is rerun, its log kept.  Summed GPU time
  and the cache-off per-frame time against a standalone render are
  reported.

A failure is reported as a failure.  Thresholds are not changed after a
result; a follow-up needs a new contract version written before its run.

## Result v1 (2026-12-08)

Product `b8b0945` (wt_pcv / dd_pcv, every tracked file under `Blackhole/`
and `scripts/` checked against the commit); parent `515a945` (dd_mtd).
Runner, logs and outputs: /private/tmp/bh_ks/val27 (`val.sh`, `val.out`).
No run had a cancelled tile or an in-flight backoff; no run was repeated.

**X0 PASS.**  N1 (KS thin HDR), N2 (KS GEO collisions), N3 (Schwarzschild
HDR): byte-identical.  Product standalone W1 t = 10 and W2 t = 100 HDR:
byte-identical to the parent.

**X1 PASS.**  Every sweep frame, HDR raw and PNG, byte-identical to the
parent's standalone render at that disk time:

| scene | frames | cache | bands | note |
| --- | --- | --- | --- | --- |
| W1 | 4 | on | 192 + 168 rows | band 0 asked 854,429 chunks, pool 826,781: overflow rays traced fresh |
| W1 | 4 | off | - | |
| W2 | 5 | on | 192 + 168 rows | batches 3 + 2, physics v2 |
| W3 | 4 | on | 12 x 32 rows | `--path-cache-mib 64`, two bands overflowed |
| W4 | 3 | on | one band | 320 x 180, SSAA 2 |

**X2 PASS.**  Sweep wall time, 8 frames, batch 8:

| scene | off (s) | on (s) | on / off | gate |
| --- | --- | --- | --- | --- |
| W1 | 310.9, 311.2 | 215.4, 216.1 | 0.694 | <= 0.85 |
| W2 | 517.4, 518.0 | 304.0, 304.7 | 0.588 | <= 0.85 |

Summed tile GPU time: W1 603.1 / 409.9, 603.6 / 411.0 s; W2 1010.8 /
579.4, 1012.4 / 581.1 s (off / on).  Cache off per frame against a
standalone render (trace phase): W1 38.9 s vs 39.7 s, W2 64.7 s vs 64 s, so
the sweep loop itself costs nothing extra.

Runner note: `wextra` in common.zsh errors on the `-` placeholder ("parse
error: condition expected") and prints nothing; the recorded sweep argv
files show no stray argument and W3 got `--path-cache-mib 64` as intended.

## Risks

- The cache is exact only for a fixed camera and stationary metric; the
  sweep keeps the camera fixed by construction (one config per sweep).
- A medium that drives an outer retry (dTau retry reason >= 2) makes the ray
  uncacheable; correct but slower.  Scenes where this is common gain less.
- The sweep holds `batch` frame contexts and HDR intermediates at once.  At
  4K SSAA 2 (7680 x 4320 internal) the intermediate is about 530 MB per
  frame, so the batch size is bounded by RAM and disk.
- The exact gain is small: a replay costs about 0.7 of a fresh trace, so a
  batch of 8 gives about 1.3x and no batch size gives more than about 1.4x.
- Replay cost is dominated by the march (field + sample + slab events);
  further gains need approximation contracts (sample reuse, field or
  blackbody tables), not this one.
