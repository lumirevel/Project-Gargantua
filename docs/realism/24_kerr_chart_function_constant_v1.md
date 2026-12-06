# Kerr chart function constant v1 (physics: trace dispatch, performance only)

Status: contract, fixed 2026-12-07 before any validation run.  Parent:
`23_kerr_ks_fsal_v1.md` (Result v1, PASS) and the Metal cleanup on
`wip/2026-07-snapshot` (3dbc3f6).

## What changes

aa8350f adds function constant 8, `FC_KERR_CHART`, to the trace kernels.

- The host sets it for a Kerr render with spin != 0 outside the opt-in
  KS candidate: 1 = Boyer-Lindquist, 2 = Kerr-Schild.  Otherwise it is
  0, and the chart is chosen per ray from `Params` as before.  0 is also
  the value when the constant is not set, so validators that compile the
  source keep today's behaviour.
- With 1 or 2 the compiler drops the unreachable charts:
  `metric_uses_schwarzschild_chart` folds to false, and
  `trace_kerr_surface_ray` folds to one chart.
- `trace_single_ray` fails closed (invalid state) when `Params` disagree
  with the constant (Schwarzschild metric, spin 0, or the other chart).
- `BH_KERR_CHART_FC=runtime` forces 0.
- The constant is part of the pipeline-archive key, the warm-reconfig
  check and the render metadata (`metalFunctionConstantKerrChart`).

Not changed: step control, tolerances, events, transfer, emission, ABI.
The surviving code is the same source.  Inlining and FMA contraction
could still change when the surrounding code shrinks, so bit identity
is tested, not assumed.

## Why

Cleanup phase 2, agreed 2026-12-06.  Doc 17 (audit) measured that every
Kerr pipeline carried all three tracers: 20.5k IR instructions where a
KS-only route needs about 14k and BL about 7k.  The expected gains are a
shorter first-launch compile and possibly less register pressure.

## Prototype findings (exploration; not scored)

One build (dd_fc1, the source of aa8350f).  A = `BH_KERR_CHART_FC=runtime`,
B = default (specialized).  Runs are in /private/tmp/bh_ks/fc
(`g7.sh`, `proto.sh`, `tools/pso_bench`).  The machine was shared
(Photos, Creative Cloud), but not heavily.

**Identity.**

- The eight G7 routes at 320 x 180 (mri_ks, thinref_auto, vol_default,
  schw_nt, schw_mri, stars_schw, stars_kerr, bl2) are byte-identical in
  HDR and PNG to the 6e3749a / 3dbc3f6 outputs.
- A and B rep-1 HDR raws are identical on all four timing scenes.
- Recorded constants: KS routes 2, BL 1, Schwarzschild 0.

**Speed.**  Interleaved pairs, 1280 x 720.  Runs whose log shows
`trace in-flight N -> 1` are excluded.

| scene | metric | A median | B median | B/A |
| --- | --- | --- | --- | --- |
| KS thin, doc-22 Q1 camera | gpu_ms, 5 pairs | 4165 | 3828 | 0.919 |
| KS thin, doc-22 Q5 camera | gpu_ms, 4 A / 5 B clean | 7078 | 6695 | 0.946 |
| BL thin, spin 0.5 camX 20 camZ 5 fov 50 | elapsed s, clean runs | 67, 67 | 67, 66, 66 | ~0.99 |
| KS volume, Q1 camera, 128 tiles | elapsed s | 83, 85 | 77 (1 clean) | ~0.92 |

The first BL attempt used the Q1 camera with the MRI thin source.  It
failed closed on both A and B with identical counts: 10,269 step-limit
rays and 118 invalid of 921,600.  This is a pre-existing BL route limit,
not this change.

**Cold pipeline compile** (salted `FC_TRACE_DEBUG_OFF`, serial, seconds
for `makeComputePipelineState`):

| kernel | k0 (runtime) | k2 (KS) | k1 (BL) |
| --- | --- | --- | --- |
| `renderBHClassicGlobal` | 49.6 | 25.5 | 1.8 |
| `renderBHLinearGlobal` | 79.3 | 41.6 | 15.5 |

`maxTotalThreadsPerThreadgroup` stays 384 in all six, so the occupancy
limit Metal reports did not change.  The speed gain must come from
elsewhere (instruction cache, scheduling).

## Validation scenes (none looked at before this contract)

Products: A = dd_clean_c4 (3dbc3f6, the current wip product) run from
wt_clean, B = dd_fc2, built at this contract's commit, run from wt_fc.

**KS thin**: `mri-eddy-thin-disk-v1`, `--metric kerr --kerr-chart ks`,
1280 x 720, the doc 22 v5 `PB` flags.

| id | spin | camX | camZ | fov | roll | rcp |
| --- | --- | --- | --- | --- | --- | --- |
| S1 | 0.8 | 35 | 3 | 40 | 7 | 150 |
| S2 | -0.7 | 65 | -6 | 18 | -4 | default |
| S3 | 0.95 | 50 | 0.8 | 26 | 0 | 150 |
| S4 | 0.4 | 28 | 9 | 48 | 12 | 150 |

Five interleaved pairs, A then B.  Rep 1 writes `--hdr-out` for
identity; reps 2 - 5 write an HDR raw of the same size to a scratch
path.

**BL thin**: `thin-disk-visible-reference`, `--metric kerr --kerr-chart
bl`, same `PB` flags.

| id | spin | camX | camZ | fov | roll |
| --- | --- | --- | --- | --- | --- |
| B1 | 0.5 | 25 | 4 | 45 | 3 |
| B2 | -0.3 | 30 | 6 | 40 | -5 |

Three interleaved pairs.

**KS volume**: `mri-eddy-volume-v1`, camera S1, 128-pixel tiles.  Three
interleaved pairs.

**Run rules.**

- A hang (exit 3 with a GPU hang or an impacting-interactivity cancel) is
  rerun with unchanged flags.
- A run whose log shows `trace in-flight N -> 1` is rerun for timing.
  Its log is kept, and it counts as a retry.
- Every failed log is kept, and retries are reported per product.
- A run that fails closed is not retried.

## Acceptance (fixed now)

**C-G1 (exact).**

- The eight G7 routes on B are byte-identical (HDR and PNG) to the base
  outputs in /private/tmp/bh_ks/clean/g7.
- Every rep-1 HDR raw (S1 - S4, B1 - B2, volume) is byte-identical
  between A and B.

**C-G2 (KS thin speed).**  r = median(B gpu_ms) / median(A gpu_ms) over
the five pairs.

- r ≤ 1.02 on every scene S1 - S4.
- The geometric mean of the four r ≤ 0.97.

**C-G3 (KS volume speed).**  median(B elapsed) / median(A elapsed) ≤ 0.98.

**C-G4 (BL, no regression).**  median(B elapsed) / median(A elapsed) ≤
1.03 on each BL scene.

- A BL scene that fails closed on A must fail closed on B with identical
  failure counts.  It is then excluded from timing.
- At least one BL scene must be timed.

**C-G5 (first-launch compile).**  Cold salted `makeComputePipelineState`
seconds on the B metallib, one serial run per (kernel, constant).
`renderBHClassicGlobal` and `renderBHLinearGlobal` must each be faster
with k2 and with k1 than with k0.

**C-G6 (fail closed and override).**

- A scratch mutation of B whose host sends the wrong chart (1 for a KS
  render, 2 for a BL render) fails closed on G7 mri_ks and bl2, with
  every ray invalid.
- B with `BH_KERR_CHART_FC=runtime` reproduces the base G7 mri_ks and bl2
  bytes and records constant 0.

**C-G7.**  No scored run fails closed, except a BL scene under the C-G4
rule.

A failure is reported as a failure.  Thresholds are not changed after a
result.

## Risks

- The speed gain is small, and the machine is shared.  The C-G2 bound
  (0.97) leaves room below the prototype (0.92 - 0.95) for that noise.
- Bit identity holds for this compiler and Release (`MTL_FAST_MATH =
  NO`).  Another compiler could inline differently in the specialized
  and the per-ray pipelines.
- Warm serve: a chart or spin-0 change now needs a runtime restart
  (error 142).  The GUI already relaunches for physics edits; only
  interpreter-only `reconfig` is warm.
- The bundle and linear kernels get the same constant.  They are covered
  by the compile gate and by identity only through the routes G7 runs.
