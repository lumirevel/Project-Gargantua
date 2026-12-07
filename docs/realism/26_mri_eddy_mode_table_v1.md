# MRI eddy mode table v1 (physics: performance, identity-preserving)

Status: contract v1 fixed 2026-12-07, before any validation run.

Parent: `fe13602` (wip).  Agreed order 2026-12-07 (doc 25): the volume eddy
field cost is item 2; the analytic thin route (doc 25) is parked.

## Why

The goal is a Kerr volume video (`mri-eddy-volume-v1`, 4K, SSAA 2, 30 s).
On the dev camera S1 (doc 24) at 640 x 360 the KS volume frame takes 74 s of
which the mri-eddy field (`disk_mri_eddy_field_v1`) is 54 % (a build with the
field replaced by a constant: 34 s).  The field sums 96 modes (2 radial bands
x 2 layers x 24) per sample; each mode spends three hashes, `exp`, `pow`,
`cos` and `sin` on constants that depend only on (band, layer, generation,
mode).  A build with those constants replaced by cheap stand-ins ran 48 s:
that part is ~35 % of the frame.

## Change

- `disk_mri_eddy_mode_v1` computes the per-mode constants (k_r, m, weight,
  phase hash).  The field body moves to `mri_eddy_field_body.metalh`, which
  `disk_models.metal` includes twice: `disk_mri_eddy_field_v1` (every
  existing caller, unchanged) and `disk_mri_eddy_field_table_v1` (the KS
  volume march only).  Both call the same helper, so the field keeps one
  definition.
- Per frame, `mriEddyModeTableV1` fills a 48 x 2049 rgba32f texture: texel
  (layer x 24 + n, band x 128 + gi) holds the constants of generation
  genHi - 127 + gi, genHi the generation at retarded time 0 (+ 1), for bands
  0 - 15 (r up to e^9.6 M).  The last row is a header: (magic, t0 =
  2.8284271247 diskFlowTime, 128, physics version), (spin, m_outer, 0, 0).
- The KS volume march reads the constants from the table where it covers the
  (band, layer, generation) and computes them directly elsewhere.  The
  expressions are the same; the stored values are the same binary32 numbers.
  No physics, transfer, step or emission code changes.
- The table rides the disk-atlas slot (texture 0), which the KS volume route
  does not use (the radiation-table medium, physics v3, uses it the same
  way and is excluded).  The host builds it only for metric Kerr, KS volume
  (`pcdSourceC.z > 0`), physics != 3 and no atlas.  Every ray that sees a
  texture of the table's size checks the header against its own Params and
  fails closed (`InvalidState`, noise 36) on any mismatch, so a stale table
  cannot change the field (checked by every KS volume ray).
- Refill: `RenderExecution.runFrame` encodes the fill on the render queue
  before each fresh trace whose (diskFlowTime, spin, metric, physics
  version) changed.  No CPU wait; the trace command buffers on the same
  queue follow it.
- `BH_MRI_EDDY_MODE_TABLE=0` turns it off.  Render metadata records
  `mriEddyModeTable`.
- Memory: 1.6 MB private texture.  No PackedParams or buffer-index change.

## Prototype (dev camera S1 only, scratch builds)

- Scratch table build: S1 640 x 360 HDR byte-identical to the parent, table
  on and off; with `--disk-time 37.5` at 320 x 180 also identical.
- Speed, S1 640 x 360, 32-pixel tiles, three interleaved pairs: parent 73 -
  76 s, table 46.5 - 47.6 s (ratio ~0.63); 320 x 180 at disk time 37.5:
  0.61.
- The machine is shared (remote desktop, screen encoder): 128-pixel volume
  tiles at 1280 x 720 were cancelled by the GPU watchdog ("Impacting
  Interactivity") until a tile gave up.  The validation therefore runs at
  640 x 360 with 32-pixel tiles, where no tile was cancelled.

## Contract v1 (fixed before any validation run)

Products: parent `fe13602` (wt_cdup / dd_par); product = the commit that
adds the code (named in "Result v1"), built from the identical tree.
Runner and logs: /private/tmp/bh_ks/val26.

### Scenes (none rendered before this contract)

KS volume `mri-eddy-volume-v1`, KS chart, doc 23 `PB` flags with
640 x 360 and `--tile-size 32` unless noted; camX, camZ in r_s:

| id | spin | camX | camZ | fov | roll | rcp | disk time | physics |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| U1 | 0.6 | 30 | 2.5 | 42 | 5 | 150 | 0 | v1 |
| U2 | 0.95 | 22 | 4 | 50 | -8 | 150 | 37.5 | v1 |
| U3 | -0.5 | 40 | 1.5 | 30 | 0 | - | -12 | v1 |
| U4 | 0.3 | 18 | 6 | 60 | 12 | 150 | 250 | v2 |
| U5 | 0.85 | 50 | 3 | 28 | -4 | 150 | 1000 | v2 |
| U6 | 0.7 | 28 | 3.5 | 40 | 0 | 150 | 5 | v1, 320 x 180, `--ssaa 2` |

Other routes (M0), 640 x 360 unless noted:

- N1: KS thin `mri-eddy-thin-disk-v1`, Q1 camera (doc 23), HDR.
- N2: KS `thin-disk-visible-reference`, Q1 camera, doc 23 `GEO`
  (400 x 400), `--collisions-out`.
- N3: Schwarzschild, default source, camera (30, 0, 3) r_s, fov 40, HDR.

### Gates

- **M0 Other routes unchanged.** N1 - N3 outputs byte-identical to the
  parent (`cmp`).
- **M1 Volume identity.** U1 - U6 HDR raws byte-identical to the parent,
  with the table on (default) and with `BH_MRI_EDDY_MODE_TABLE=0`.  The
  table-on logs say "mode table: on"; no run fails closed.
- **M2 Warm refill.** Warm serve on U1 at 320 x 180, parent and product,
  the same commands: start at disk time 0, `reconfig` to 37.5, `reconfig`
  back to 0.  Each product frame is byte-identical to the parent's frame at
  the same step, and the product's third frame equals its first.
- **M3 Speed.** U1 - U5, three interleaved pairs (parent, product), summed
  trace GPU time per frame, median: product / parent <= 0.85 on every
  scene and geometric mean <= 0.75.  A run with a cancelled tile or a
  `trace in-flight N -> 1` backoff is rerun, its log kept.  U6 and the
  whole-frame wall time are reported.

A failure is reported as a failure.  Thresholds are not changed after a
result; a follow-up needs a new contract version written before its run.

## Risks

- Identity rests on the compiler emitting the same arithmetic for the same
  expressions in the helper and in the table kernel (no fast math; the
  Release build has `MTL_FAST_MATH = NO`).  M1 checks it on six scenes; a
  different compiler could round differently, which M1 would catch.
- Coverage: generations older than 127 lifetimes before t0 (inner band:
  ~10 M per lifetime, ~1,300 M of retarded time) or bands above 15 are
  computed directly (exact, slower).  The fallback count is not logged.
- The atlas slot is shared with the radiation-table medium and the atlas
  source; the host excludes both, and the header check fails closed if a
  texture of the table's size arrives without a matching header.
- Warm `time` commands require an atlas stack and fail on this route in the
  parent too; disk time changes on the volume route go through `reconfig`.
