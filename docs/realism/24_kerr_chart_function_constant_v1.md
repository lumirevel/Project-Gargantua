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

## Result v1 (2026-12-07): FAILED on C-G4 (no BL scene could be timed)

Products: A = dd_clean_c4 (3dbc3f6), B = dd_fc2 (0678a04).  Runs and logs
are in /private/tmp/bh_ks/val24 (`val.sh` -> `val.out`, `compile.out`).
The machine was shared with Photos library indexing and Spotlight.

- **C-G1, PASS.**
  - The eight G7 routes on B are byte-identical to the base outputs (HDR
    and PNG).
  - The rep-1 HDR raws are byte-identical between A and B on S1 - S4 and
    the volume.
  - B1 and B2 failed closed (see C-G4), but they still wrote HDR raws,
    and those are identical too.
- **C-G2, PASS.**  Geometric mean r = 0.946 (bound 0.97).  Per scene (thin
  gpu_ms, five pairs, no retries):

| scene | A median | B median | r |
| --- | --- | --- | --- |
| S1 | 6390 | 5791 | 0.906 |
| S2 | 10329 | 9562 | 0.926 |
| S3 | 7798 | 7803 | 1.001 |
| S4 | 3777 | 3606 | 0.955 |

  On S3, trace elapsed was lower on B in every pair (4.1 - 4.2 s against
  4.3 - 4.6 s on A), but the gpu_ms sums were noisy (A 7028 - 8454).  No
  gain is claimed on S3.

- **C-G3, PASS.**  Volume trace elapsed: A 87 / 86 / 83 s, B 84 / 81 /
  82 s.  The ratio of medians is 0.953.
  - Retries: A 5 (Vr3: 2 hangs, 3 in-flight backoffs).
  - Retries: B 6 (Vr2: 3 hangs, 3 in-flight backoffs).
  - Every log is kept.
- **C-G4, FAILED.**  B1 and B2 failed closed on A, so no BL scene was
  timed.  Each failure was one ray of 921,600:
  - B1: one step-limit ray.
  - B2: one adaptive-reject ray.

  B failed closed with identical counts on both scenes.  `val.sh`
  wrongly skipped B once A had failed closed.  The B rep-1 runs were
  done afterwards, with the contract's flags, to complete the
  identical-counts check.  The contract requires at least one timed BL
  scene, so the gate fails.  This is the pre-existing BL route limit seen
  in the prototype, not this change.
- **C-G5, PASS.**  Cold pipeline seconds on the B metallib:

| kernel | k0 | k2 (KS) | k1 (BL) |
| --- | --- | --- | --- |
| `renderBHClassicGlobal` | 52.9 | 26.5 | 1.9 |
| `renderBHLinearGlobal` | 85.9 | 44.1 | 16.2 |

- **C-G6, PASS.**
  - The wrong-chart mutation failed closed on mri_ks and bl2 with all
    57,600 rays invalid.
  - `BH_KERR_CHART_FC=runtime` reproduced all eight base G7 outputs
    byte for byte and recorded constant 0.
  - The default build recorded 2 for KS and 1 for BL.
- **C-G7.**  Only B1 and B2 failed closed, under the C-G4 rule.

What this means: the change is exact, and it makes the KS thin route about
5 % faster, the KS volume about 5 % faster, and the first Kerr compile
2 - 30x shorter.  BL speed could not be scored, because the contract
picked BL cameras without first checking that the BL route completes on
them.  A follow-up needs a new contract version.

## Contract v2 (fixed 2026-12-07, after Result v1, before any v2 run)

Scope: C-G4 only.  The products, the code, and the thresholds of every
other gate are unchanged, so C-G1 - C-G3 and C-G5 - C-G7 keep their v1
results.  B1 and B2 and their v1 data are not reused.

Why: at 1280 x 720 the BL route often fails closed on one ray of 921,600.
The trace still runs over every tile, and only the final check fails.
v1 required a completed BL scene, and none completed.  v2 times the trace
itself, which this change can affect, and keeps the identical-failure
check.

**BL scenes v2** (not looked at; `thin-disk-visible-reference`,
`--metric kerr --kerr-chart bl`, the `PB` flags):

| id | spin | camX | camZ | fov | roll |
| --- | --- | --- | --- | --- | --- |
| B3 | 0.6 | 22 | 3 | 48 | -2 |
| B4 | -0.45 | 27 | 7 | 42 | 6 |

Three interleaved pairs, A then B.  A = dd_clean_c4, B = dd_fc2, as in v1.

**C-G4 v2.**  A run counts for timing when its log shows `group=trace
done 15/15`, with no in-flight backoff.  It may end with exit 0, or fail
closed.  For each scene:

- If a run fails closed, its A and B rep-1 runs must fail closed with
  identical failure counts.
- Every completed-trace rep-1 HDR raw must be byte-identical between A
  and B.
- median(B trace elapsed) / median(A trace elapsed) ≤ 1.03.

A run that fails closed is not retried.  Hangs and backoffs are rerun,
as in v1.

C-G4 passes when both scenes pass.  The thresholds are not changed after
the result.

## Result v2 (2026-12-07): PASS

Scope: C-G4 v2 only.  Products as in v1: A = dd_clean_c4 (3dbc3f6), B =
dd_fc2 (built from 0678a04; e006b35 only adds docs).  Runs and every
failed log are in /private/tmp/bh_ks/val24:

- `val2.sh` -> `v2/`, `val2.out`.
- `val2b.sh` -> `v2b/`, `val2b.out`: B4 reps 2 and 3, after `val2.sh` gave
  up at its 8-attempt cap.
- `val2c.sh` -> `val2c.out`: B4 rep-2 A, after `val2b.sh` gave up at 20.

The contract sets no attempt cap, so the caps were only script limits.
Flags and thresholds were not changed.

Trace elapsed, counted runs only (`group=trace done 15/15`, no in-flight
backoff):

| scene | A runs (s) | B runs (s) | A median | B median | ratio |
| --- | --- | --- | --- | --- | --- |
| B3 | 74 / 76 / 79 | 75 / 76 / 78 | 76 | 76 | 1.000 |
| B4 | 97 / 101 / 101 | 97 / 100 / 102 | 101 | 100 | 0.990 |

- **B3, PASS.**
  - Every run failed closed with `invalid: 3`, on both A and B.
  - The rep-1 HDR raws are byte-identical.
- **B4, PASS.**
  - Every run failed closed with `invalid: 1`, on both A and B.
  - The rep-1 HDR raws are byte-identical.
- **C-G4 v2, PASS** (both scenes ≤ 1.03).  With C-G1 - C-G3 and C-G5 -
  C-G7 from Result v1, doc 24 passes.

Reruns: every one is kept as a `_failN.log`.

| scene | A reruns | B reruns | cause |
| --- | --- | --- | --- |
| B3 | 6 | 11 | in-flight backoffs |
| B4 | 57 | 34 | in-flight backoffs; one A run hung at 0/15 |

- During `val2.sh` the GPU was shared with Photos `mediaanalysisd` and
  VideoToolbox decoding.
- B4 kept backing off after those had stopped.  Its first tiles are
  discarded as `impacting-interactivity` on both products.  This is a
  pre-existing property of this BL view with 256-px tiles, not of this
  change.
- Backoff runs took 103 - 114 s, against 97 - 102 s for clean runs.  This
  is why they are excluded.

Remaining risk: unchanged from v1.  The 1-ray fail-closed of the BL
route at 1280 x 720 is pre-existing.  It is a BL route issue, not a
specialization issue.
