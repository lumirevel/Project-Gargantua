# Kerr-Schild primary route: FSAL reuse of DP5 stages v1 (physics: geodesics, performance only)

Status: contract, fixed 2026-12-06 before any validation run.  Parent:
`22_kerr_ks_thin_step_cap_v1.md` (Result v5, PASS; merged as 845e7cd).

## What changes

2b2f578 (rebased from 279fe93 onto 845e7cd; same source):
`trace_kerr_ks_thin_surface_ray_v1` (KS thin surface and KS volume march)
stops re-evaluating right-hand sides it already has.

- The DP5(4) trial returns its first and last stages, k1 (at the parent
  state) and k7 (at `state5`).
- The event search uses `trial.k1` as the parent RHS and `trial.k7` as the
  endpoint RHS.  It no longer makes two fresh calls.
- The next trial starts from the cached k7 (first-same-as-last).  k1 is
  reused across rejections.

Per accepted step this is 6 RHS evaluations instead of 9.  The arithmetic
is identical: same inputs, same functions, same order.  So the output must
be bit-identical, and the change is accepted only for speed.

`kerr_ks_cartesian_dp5_trial` keeps its signature (a wrapper) for the
other callers.  Not changed: step control, tolerances, event certificate,
transfer, the BL chart, the Schwarzschild routes.

## Why

Order of Kerr performance work agreed 2026-12-06: doc 22 and FSAL first,
then the volume route.  FSAL removes a third of the RHS calls at no
accuracy cost.

## Prototype findings (exploration; not scored)

Products: A = dd_v22b (a80ad82 Metal, the same Metal as 845e7cd),
B = dd_fsal (this change).  Runs in /private/tmp/bh_ks/val23p
(`proto.sh`, `vol.sh`, `vol2.sh`).  The machine was shared with Photos
media analysis (`mediaanalysisd`, about 97 % CPU).

**Identity.**  B is byte-identical to the doc 22 v5 new-product outputs on
all 16 scenes:

- Q1 - Q8 geometry collision dumps
- W1 - W3 HDR raws and W1k - W3k collision dumps
- R0
- the KS volume raw (128-pixel tiles)

The first prototype start rendered nothing on B.  The rebase changed the
commit, so the cached product triplet was refused (`fail1/`).  B was
rebuilt and the prototype was rerun from the start.

**Speed.**  Five interleaved A/B pairs per scene, 1280 x 720, no HDR
intermediate.  Thin metric: sum of completed-tile `gpu_ms`.

| scene | A median gpu_ms | B median gpu_ms | B/A | A cv | B cv |
| --- | --- | --- | --- | --- | --- |
| W1 | 2125 | 2028 | 0.954 | 1.7 % | 1.1 % |
| W2 | 3833 | 3736 | 0.975 | 2.8 % | 2.2 % |
| R0 | 3633 | 3601 | 0.991 | 1.0 % | 0.7 % |

KS volume (Q1 camera, 128-pixel tiles): trace elapsed 87 / 86 s on A and
82 / 83 s on B (two complete pairs; B/A about 0.95).  Four volume attempts
hung (`kIOGPUCommandBufferCallbackErrorHang`, both products).

The volume `gpu_ms` sums are not usable: equal elapsed times gave sums
from 91 to 166 s.  The volume metric is therefore trace elapsed.

The gain is much smaller than the RHS count suggests (a third fewer calls,
1 - 5 % less time).  So the RHS is not where the KS march spends its time.
Candidates are the event certificate search, register pressure and
divergence.  Finding out is separate work; this contract only asks that
FSAL is exact and not slower.

## Validation scenes (none looked at before this contract)

| id | spin | camX | camZ | fov | roll | rcp |
| --- | --- | --- | --- | --- | --- | --- |
| Z1 | 0.7 | 40 | 6 | 35 | 5 | 150 |
| Z2 | -0.5 | 70 | -4 | 22 | -12 | default |
| Z3 | 0.99 | 25 | 2 | 45 | 0 | 150 |
| Z4 | 0.3 | 55 | 1.5 | 14 | 10 | 150 |

**Geometry**, Z1 - Z4: `thin-disk-visible-reference`, KS chart, 400 x 400,
`--collisions-out`.  Flags as the doc 22 v5 `GEO` set.

**Radiance and timing**, Z1 - Z4: `mri-eddy-thin-disk-v1`, KS chart,
1280 x 720, `--maxSteps 20000`.  Flags as the doc 22 v5 `PB` set.

- Five interleaved pairs, A then B.
- Rep 1 writes `--hdr-out` for identity.  Reps 2 - 5 write the same size of
  HDR raw to a scratch path, so every rep does the same work.

**Volume**, camera Z1: `mri-eddy-volume-v1`, KS chart, 1280 x 720,
128-pixel tiles.

- Three interleaved pairs.
- Rep 1 writes `--hdr-out` for identity.

A hung run (exit 3 with a GPU hang or impacting-interactivity cancel) is
rerun with unchanged flags until it completes.  Every failed log is kept,
and the hang count per product is reported.

## Acceptance (fixed now)

**F-G1 (exact).**  Every Z collision dump, rep-1 HDR raw and the volume
rep-1 HDR raw is byte-identical between A and B (`cmp`).

**F-G2 (thin speed).**  r = median(B gpu_ms) / median(A gpu_ms) over the
five pairs.

- r ≤ 1.02 on every scene Z1 - Z4 (no regression beyond the noise seen
  above).
- The geometric mean of the four r ≤ 0.985 (a real gain).

**F-G3 (volume speed).**  median(B elapsed) / median(A elapsed) ≤ 1.02 over
the three pairs.

**F-G4.**  No run fails closed (`failed closed` in a log).  Every hang was
rerun and counted.

A failure is reported as a failure.  Thresholds are not changed after a
result.

## Risks

- The speed gain is small, and the machine is shared.  Interleaving
  cancels slow drift but not bursts.  F-G2 measures a ~2 % effect against
  ~1 - 3 % run-to-run spread.
- Bit identity holds for this compiler and `MTL_FAST_MATH = NO` (Release).
  A fast-math build may reorder differently on the two products.  That is
  not a physics change, but PreviewRelease identity is not tested here.
- The larger trial struct (k1, k7) raises register use.  On another GPU
  generation that could cost more than the saved RHS calls.

## Result v1 (2026-12-06): PASS

Products: A = dd_v22b (845e7cd Metal), B = dd_fsal (2b2f578).  The B
product was checked to load at 2868ee2 (doc-only commit) before the run.
Runs and scores are in /private/tmp/bh_ks/val23 (`val.sh` -> `val.out`,
`score.py` -> `score.json`).  The machine was shared with Photos media
analysis, as in the prototype.  No run hung (0 retries on either product).

- **F-G1, PASS.**  Byte-identical on all 9 files: Z1 - Z4 collision dumps,
  Z1 - Z4 rep-1 HDR raws, and the volume rep-1 HDR raw.
- **F-G2, PASS.**  Geometric mean r = 0.974 (bound 0.985).  Per scene
  (thin gpu_ms):

| scene | A median | B median | r | note |
| --- | --- | --- | --- | --- |
| Z1 | 3708 | 3494 | 0.942 | |
| Z2 | 11112 | 10720 | 0.965 | |
| Z3 | 6119 | 6229 | 1.018 | B spread 5277 - 6603 ms, A 5743 - 6558 ms |
| Z4 | 6502 | 6315 | 0.971 | |

  Z3 passes the no-regression bound (1.02) by 0.2 %.  Its runs were much
  noisier than the other scenes (B pairs alternated near 5.3 s and
  6.2 - 6.6 s).  No gain is claimed on Z3.

- **F-G3, PASS.**  Volume trace elapsed: A 86 / 85 / 86 s, B 82 / 77 /
  79 s.  The ratio of medians is 0.919.
- **F-G4, PASS.**  No run failed closed.  Hang attempts: A 0, B 0.

What this means: FSAL is exact (bit-identical) and makes the KS thin route
about 3 % faster and the KS volume march about 8 % faster on this machine.
The gain is far below the one-third cut in RHS calls.  Where the KS march
spends its time is the next question (profile before the volume-route
work).
