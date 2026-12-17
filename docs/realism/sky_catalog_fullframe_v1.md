# Sky Catalog Full-Frame V1

Status: validated (formal run 2026-12-18, section 6: all gates pass).
Gates (section 5) fixed on 2026-12-18 after the characterization in
section 4 and before the formal run.

Scope: interpreter only (compose routing of the catalog sky). No change to
transport, disk radiance, emissivity, redshift, the exposure solve, the
catalog sky model of `sky_absolute_radiance_v1.md`, or any render without
`--sky-catalog`.

## 1. Problem

`--sky-catalog` (both `--background stars` with a display gain and
`--background sky-absolute`) was accepted only by the hdr32
file-intermediate compose (`--linear32-intermediate`). The full-frame GPU
compose, which the disk-time sweep (`--video-out`) and the warm `--serve`
preview always use, refused it. Catalog stars were therefore stills-only.

## 2. Change

1. `RenderComposeFullGPUPhase` attaches the catalog to the runtime queue
   and points `ComposeParams` at it, as the hdr32 phase does. The catalog
   stays resident for the process (`RenderSkyCatalogV1.residentShared`), so
   sweep frames and serve frames reuse it.
2. `RenderResourcePolicy` does not use the HDR-direct trace when a catalog
   is set. That trace writes the sky into the linear buffer at trace time,
   with trace-time compose parameters that carry no catalog; it fell back to
   the procedural starfield. Without it the full-frame route is
   collision -> `composeLinearRGB` (deferred sky, escape direction stored)
   -> `composeBHLinear` (sky evaluated after the exposure solve, lensed
   footprint from neighbouring escape directions), the same shader path as
   the hdr32 route.
3. `RenderComposePhase` accepts the catalog on the GPU full-frame and hdr32
   composes; the legacy tile compose still refuses it.

No shader, packed-parameter or buffer-layout change.

## 3. Expected result

For the same frame the full-frame route equals the hdr32 route exactly; the
sweep's frames equal the still at the same disk time; the serve preview
equals a one-shot render; renders without a catalog are unchanged.

## 4. Characterization (before the gates)

Prototype build, W13 hero (`scenes/w13_hero_1080p.json`), 1920x1080,
downsample 1, auto exposure:

| comparison | max abs diff (8-bit) |
|---|---|
| display-gain catalog, default route vs hdr32 | 0 (3151 star pixels each) |
| absolute catalog, default route vs hdr32 | 0 |
| no catalog, before vs after the change | 0 (route stays HDR-direct) |
| sweep (`--trace-hdr-direct off`) frame 0 vs hdr32 still | 0 |

Before change 2 the default route drew the procedural starfield (frame
washed out, 1.9 M pixels changed).

Gate script dry run at the gate size (960x540, 2026-12-18): F0-F5 all max
diff 0; F4 covered 30 100 disk-free sky pixels with 446 star pixels in
frame 0, so the stability check sees stars, not an empty sky.

## 5. Gates (`validation/sky/run_sky_fullframe_gates.py`, gate `sky-catalog-fullframe-v1`)

W13 hero, 960x540, downsample 1, catalog `BH_SKY_CATALOG`.

- F0 no-catalog-unchanged: `--background off` render equals the same
  render from `BH_REF_BIN` (a renderer before this change): max diff 0.
  Skipped without `BH_REF_BIN`.
- F1 display-gain-route: `--background stars --sky-catalog` default route
  vs the same with `--linear32-intermediate`: max diff 0.
- F2 absolute-route: as F1 with `--background sky-absolute`: max diff 0.
- F3 sweep-frame0-route: 3-frame disk-time sweep at the hero video
  exposure (fixed 5.383024248573065e-09, `--trace-hdr-direct off`), frame 0
  vs the hdr32 still at the same disk time and exposure: max diff 0.
- F4 sweep-sky-stable: over the sweep, pixels that are 0 in every frame of
  the same sweep with `--background off` (disk-free sky) are identical to
  frame 0: max diff 0.
- F5 serve-preview: a warm `--serve` frame with the display-gain catalog at
  the hero camera equals the F1 default-route render: max diff 0.

Also required: `hero-golden`, `sky-absolute-v1`, `hdr-pq-v1`,
`exposure-invariance` and the static `compose-param-ownership` gate pass.

## 6. Formal run result

2026-12-18, renderer built from commit bc46d14 (isolated DerivedData),
reference renderer for F0 built before the change. `run_gates.py --gate
sky-catalog-fullframe-v1 compose-param-ownership`: both PASS.

| gate | result | max diff |
|---|---|---|
| F0 no-catalog-unchanged | PASS | 0 |
| F1 display-gain-route | PASS | 0 |
| F2 absolute-route | PASS | 0 |
| F3 sweep-frame0-route | PASS | 0 |
| F4 sweep-sky-stable | PASS | 0 |
| F5 serve-preview | PASS | 0 |

Same build: `hero-golden`, `hero-golden-quick`, `sky-absolute-v1`,
`hdr-pq-v1`, `exposure-invariance`, `compose-param-ownership`,
`scene-files-expand` and `pipeline-argv` all PASS.

## 7. Risks

- Catalog renders no longer use the HDR-direct trace; they keep a
  collision buffer (64 B per traced pixel) and run one more pass. At 1080p
  the measured time was within the run-to-run noise of a shared GPU.
- The catalog stays resident (about 4 MB) for the life of a serve session.
- The display-gain sky is a presentation choice (`--sky-catalog-gain`);
  the absolute sky keeps its physical contract.

## 8. Amendment A (2026-12-18): every sky, not only the catalog

Problem: `--background stars` without a catalog (the procedural starfield)
on the default route washed out the whole frame (W13 hero 960x540: mean
code value 231 vs 63 on the hdr32 route). Same cause as change 2: the
HDR-direct trace evaluates the sky at trace time, before the exposure is
final; the procedural starfield is authored post-exposure and divided by
that provisional exposure.

Change: `RenderResourcePolicy` uses the HDR-direct trace only with
`--background off`; any sky goes through the deferred-sky full-frame route.
Renders with `--background off` are unchanged (F0).

Characterization (prototype, W13 hero 960x540, procedural stars): default
route vs hdr32 max diff 0 after the change (before: frame washed out).

Gate added before its formal run:

- F6 procedural-stars-route: `--background stars` without a catalog,
  default route vs `--linear32-intermediate`: max diff 0.

Amendment A formal run (2026-12-18, renderer from commit cff172c):
`run_gates.py --gate sky-catalog-fullframe-v1 compose-param-ownership
hero-golden-quick sky-absolute-v1 exposure-invariance`: all PASS; F0-F6
max diff 0.
