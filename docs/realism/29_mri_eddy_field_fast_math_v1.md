# MRI eddy field fast math v1 (physics: performance, approximation)

Status: **validated by contract v2** (formal run 2026-12-18, section 10:
all gates pass).  Contract v1 fixed 2026-12-18 (gates and scope approved
by the user), before any formal run.  Result v1 (2026-12-18, section 8): **FAIL**
(E3, scene V5 flux); every other gate passes.  Not merged.  Contract v2
(section 9) fixed 2026-12-18 before its run.  The characterization in section 5 used
other scenes and is not scored.

Parent: `e8970f4` (wip).  Agreed order (memory "Kerr perf order 2026-12"):
after the blackbody table (parked: 3 % faster, not worth a contract) the
next volume cost is the eddy field.

## 1. Why

The Kerr volume video spends most of its trace time in the KS volume march.
A profiling build that replaces the eddy field with a constant
(`BH_PROF_NO_FIELD`, not part of this change) runs the W1 sweep (8 frames,
640 x 360, path cache, batch 8) at 0.56 of the parent: the field is ~44 %
of the frame.  Doc 26 already moved the per-mode constants into a table;
what remains per sample is, for each of the 96 modes (2 bands x 2 layers
x 24), one `exp` (Gaussian damping) and one `sin` (mode phase).

## 2. Change

In `Blackhole/Metal/mri_eddy_field_body.metalh`, inside the mode loop:

- `exp(-0.5 kEff^2 / kCut^2)` becomes `fast::exp(...)`.
- `sin(phase)` with `phase = 2 pi hP + kr ln r + m (phi - Omega age)` (radians)
  becomes `bh_sin_turns_v1(t)`: the phase is formed in turns,
  `turns = hP + (kr ln r + m (phi - Omega age)) / (2 pi)`, reduced with
  `t = turns - rint(turns)` to [-0.5, 0.5], folded to [-0.25, 0.25]
  (sin(pi - x) = sin x), and evaluated with the degree-11 odd Taylor
  polynomial of sin(2 pi t) in Horner form with `fma`.
- Everything else in the field is unchanged: the mode constants (and the
  doc 26 table), the variance sums `varDamped` / `varRef`, the envelope,
  the normalisation (dn, vn), and every caller.

The body is shared, so the change applies to every caller of the field,
keeping one definition (the doc 26 design rule): the KS volume march
(`disk_mri_eddy_field_table_v1`), the KS thin disk event, the KS medium
sample, and the compose-time flux factor (`comp_mri_eddy_flux_factor_v1`,
thin mri-eddy profile on non-KS routes).  Routes that do not evaluate the
field compile the same code as before.

Switch: compile-time macro `BH_MRI_EDDY_FAST`, default 1; a build with
`BH_MRI_EDDY_FAST=0` (Metal preprocessor definition) compiles the parent
expressions.  The fast build also compiles a marker kernel
(`mriEddyFastMathMarkerV1`); the render log prints
`mri-eddy field math: fast` or `exact` from the loaded library, so a log
names the build it came from.  The
profiling macros of the prototype (`BH_PROF_NO_FIELD`, `BH_EDDY_FAST` = 1
with `fast::sin`) are not committed.

No change to Params, PackedParams, buffer layouts, textures, steps,
emission, transfer, redshift or any interpreter code.

## 3. What is approximated and by how much (analytic)

- sin: over a dense float32 grid of t in [-0.5, 0.5] (4 M points, numpy
  float32 emulation) the polynomial's max abs error vs double sin(2 pi t)
  is 2.1e-7.  For comparison, rounding the radian phase to float32 before
  an exact sin already gives 2.1e-7 on the same grid: the polynomial is as
  accurate as the parent's own input rounding.
- Phase formation: forming the phase in turns instead of radians changes
  which float32 roundings happen.  For large arguments (late disk times,
  high m) both forms lose the same absolute precision (float32 ulp of the
  argument); neither is the exact field.
- exp: Metal `fast::exp` has a larger ulp bound than `exp`.  It multiplies
  each mode's amplitude; the damping term is < 1 and far-damped modes carry
  negligible weight.

So the change is a different float32 evaluation of the same field, with an
error of the same order as the parent's float32 error, not a different
physical model.  The image-level effect is measured, not derived, because
the density/opacity response of the volume can amplify a field change near
tau ~ 1 surfaces.

## 4. Expected result

Volume renders differ from the parent by float-rounding-level amounts in
radiance: no visible change, flux unchanged to ~1e-6, 8-bit output within
one code value.  Routes without the field are byte-identical.  The W1
sweep runs ~15 % faster.

## 5. Characterization (unscored, 2026-12-18)

Prototype builds `dd_bbbase` (parent tree) and `dd_eddyfast2` (fast path,
macro set at build), one run each unless noted, `--look linear`, metrics on
the HDR raws over pixels with luminance > 1e-6 of the frame max:
rel = max-channel |product - parent| / parent luminance.

| scene | max rel | p99.9 rel | flux rel | 8-bit max diff |
|---|---|---|---|---|
| U1 (volume, v1) | 6.5e-4 | 5.4e-5 | 6e-9 | - |
| U2 (volume, v1) | 1.4e-3 | 6.6e-5 | 1.0e-7 | 1 |
| U3 (volume, v1, retrograde) | 3.0e-3 | 2.4e-4 | 4.5e-7 | 1 |
| U4 (volume, v2, t 250) | **1.65e-2** | **1.17e-3** | 2.9e-7 | 1 |
| U5 (volume, v2, t 1000) | 3.2e-3 | 1.9e-4 | 9.9e-8 | 1 |
| U6 (volume, SSAA 2) | 4.2e-3 | 7.2e-5 | 1.1e-7 | 1 |
| W1 sweep, 8 frames (worst frame) | 3.9e-3 | 9.5e-5 | 1.5e-7 | 1 |
| N1 KS thin mri-eddy | 5.0e-5 | 3.4e-5 | 1.5e-7 | 1 |
| N4 Schwarzschild thin mri-eddy (compose flux factor) | 2.9e-5 | 1.4e-5 | 6e-9 | - |
| N2 KS thin, physical profile (no field) | identical | | | 0 |
| N3 Schwarzschild, default source (no field) | identical | | | 0 |

Parent determinism: U1 parent run twice, HDR raws byte-identical.

Speed (wall, warm shader cache; the first run of a new build pays ~30 s of
shader compilation and is excluded): W1 sweep 0.834 / 0.841 (two
interleaved pairs, 216 s -> 181 s); U1 0.85; single runs U2 0.89, U3 0.94,
U4 0.89, U5 0.85, U6 0.89.  The trace GPU-time counter used by doc 26
printed 0 on these routes, so the gates use wall time.

The largest single-pixel difference (U4, 1.65 %) is a v2-physics scene at
disk time 250; its p99.9 is 1.2e-3, its flux 3e-7.  It is the reason the
max-rel gate below has headroom and the p99.9 / flux gates carry the
weight.

## 6. Gates (fixed 2026-12-18, before any formal run)

Products: parent `e8970f4` built from its tree; product = the commit that
adds the code, built from the identical tree, Release, isolated derived
data.  Both built fresh; the first render of each build is a discarded
warm-up.  Formal scenes were never rendered before this contract.

### Scenes

KS volume `mri-eddy-volume-v1` (doc 26 `PB` flags), 640 x 360,
`--tile-size 32`, `--look linear`, HDR raw out; camX, camZ in r_s:

| id | spin | camX | camZ | fov | roll | rcp | disk time | physics |
|---|---|---|---|---|---|---|---|---|
| V1 | 0.8 | 24 | 3 | 46 | 3 | 150 | 60 | v1 |
| V2 | 0.5 | 35 | 5 | 36 | -10 | 150 | 400 | v2 |
| V3 | -0.7 | 28 | 2 | 40 | 6 | 150 | 20 | v1 |
| V4 | 0.95 | 20 | 8 | 55 | 0 | 150 | 2000 | v2 |
| V5 | 0.2 | 45 | 1.2 | 30 | -3 | 150 | 7.5 | v1 |
| V6 | 0.9 | 26 | 2.5 | 44 | -6 | 150 | 90 | v1, 320 x 180, `--ssaa 2` |

- S1: the W1 sweep camera (spin 0.7, camX 26, camZ 2, fov 44, roll -6),
  `--disk-time-sweep 100:135:5` (8 frames), batch 8, per-frame HDR raws.
- R1: KS thin mri-eddy (N1 flags), spin 0.6, camX 40, camZ -4, fov 34,
  roll 4, disk time 33.
- R2: Schwarzschild thin mri-eddy (N4 flags), camX 32, camZ 2, fov 38,
  disk time 70.
- R3: KS thin physical profile (N2 flags), new camera (spin 0.7, camX 40,
  camZ 3, fov 32).
- R4: Schwarzschild default source (N3 flags), camX 34, camZ 4, fov 36.
- R5: W13 hero still (`scenes/w13_hero_1080p.json`), 960 x 540, the
  atlas thin route the hero video uses.

### Gates

- **E0 Math.** `bh_sin_turns_v1` in float32 emulation vs double
  sin(2 pi t) on 4 M uniform points of [-0.5, 0.5]: max abs error
  <= 5e-7.
- **E1 Untouched routes.** R3, R4, R5: product output byte-identical to
  the parent (HDR raw where written, else PNG; `cmp`).
- **E2 Thin field routes.** R1, R2: max rel <= 1e-3, flux rel <= 1e-6,
  8-bit max diff <= 1.
- **E3 Volume stills.** V1 - V6, each scene: p99.9 rel <= 3e-3, max rel
  <= 5e-2, flux rel <= 2e-6, 8-bit max diff <= 2.
- **E4 Sweep.** S1, every frame vs the parent's S1 frame: same thresholds
  as E3.
- **E5 Determinism.** V1 product rendered twice: HDR raws byte-identical.
- **E6 Switch.** A product build with `BH_MRI_EDDY_FAST=0`: V1 and R1
  byte-identical to the parent.
- **E7 Speed.** Three interleaved pairs (parent, product), wall time,
  median: S1 product / parent <= 0.90; V1 - V5 each <= 0.97 and their
  geometric mean <= 0.92.  A run with a cancelled tile, a GPU watchdog
  exit or a `trace in-flight N -> 1` backoff is rerun, its log kept.
  V6 is reported, not gated.

Threshold reasoning (from section 5): E3 p99.9 3e-3 is 2.6x the worst seen
(1.17e-3), max rel 5e-2 is 3x the worst seen (1.65e-2), flux 2e-6 is 4x
(4.5e-7).  E2 1e-3 is 20x the thin routes' worst (5e-5).  E7 0.90 vs
0.84 seen, 0.97 vs 0.94 seen (U3), geomean 0.92 vs 0.88 seen.

A failure is reported as a failure.  Thresholds are not changed after a
result; a follow-up needs a new contract version written before its run.

## 7. Risks

- Not identity-preserving: every frame that evaluates the field changes in
  the last digits.  Goldens that hash volume or thin mri-eddy outputs need
  rebasing (listed with the result); `hero-golden` (atlas route, no field)
  must not change (E1, R5).
- Error amplification: the volume's density response can amplify a field
  difference near tau ~ 1 surfaces (U4's 1.65 % pixel).  E3 bounds the
  tail on six new scenes; a scene outside this envelope (much later disk
  times, other physics versions) is not covered.
- fast::exp's accuracy is implementation-defined; another GPU family or
  compiler could round differently.  E3/E4 measure only this machine.
- Speed gain (~15 %) is smaller than doc 26's (~35 %); the remaining field
  cost (~28 % of W1) is in the 96-mode sum itself, which this change does
  not reduce.

## 8. Result v1 (2026-12-18)

Product `5479f2d` (code) on parent `e8970f4`; fresh isolated builds
dd_e29_par (parent tree, detached worktree), dd_e29_prod, dd_e29_off
(product tree, `BH_MRI_EDDY_FAST=0`).  Runner `gates.py`, scorer
`score.py`, logs and raws: ~/bh_toolchain/e29.  Every first render of a
build was a discarded 160 x 90 warm-up.  No run was flagged (cancelled
tile, watchdog, in-flight backoff); every run exited 0.

- **E0 PASS.** Max abs error 2.15e-7 (<= 5e-7).
- **E1 PASS.** R3 (PNG), R4 (HDR and PNG), R5 W13 hero (linear32 and
  PNG): byte-identical to the parent.
- **E2 PASS.** R1 max rel 5.9e-5, flux 2.1e-8, 8-bit 1; R2 max rel
  3.8e-5, flux 3.4e-8, 8-bit 1.
- **E3 FAIL.** V5 flux rel 1.19e-5 > 2e-6.  Every other number passes:

| scene | max rel | p99.9 rel | flux rel | 8-bit | |
|---|---|---|---|---|---|
| V1 | 3.3e-3 | 5.2e-5 | 1.3e-7 | 1 | pass |
| V2 | 5.5e-3 | 4.7e-4 | 2.3e-7 | 1 | pass |
| V3 | 1.7e-3 | 8.9e-5 | 8.1e-8 | 1 | pass |
| V4 | 2.0e-3 | 1.8e-4 | 4.5e-8 | 1 | pass |
| V5 | 1.1e-2 | 7.3e-5 | **1.19e-5** | 1 | **fail** |
| V6 | 2.0e-3 | 7.0e-5 | 1.8e-8 | 1 | pass |

- **E4 PASS.** S1, 8 frames: worst p99.9 7.6e-5, worst max rel 4.8e-3,
  worst flux 1.3e-7, 8-bit <= 1.
- **E5 PASS.** V1 product reps 0, 1, 2: HDR raws byte-identical.
- **E6 PASS.** dd_e29_off V1 and R1 byte-identical to the parent; its
  metallib has the same SHA-256 as the parent's.  Logs: product
  "mri-eddy field math: fast", off build "exact".
- **E7 PASS.** Median wall ratio (three interleaved pairs): S1 0.838
  (207 s -> 173 s), V1 0.882, V2 0.858, V3 0.872, V4 0.917, V5 0.884;
  geometric mean V1 - V5 0.883.  Reported: V6 0.876 (one pair).

### V5 diagnosis (after the result; changes no gate)

V5 (spin 0.2, camX 45, camZ 1.2: an almost edge-on view through the
volume) is not an outlier failure: 85 % of its pixels are darker in the
product, the per-row net change is -1.5e-5 to -2e-5 across the frame, and
the top 1000 changed pixels carry 4 % of the net difference.  The other
volume scenes have no bias (net |flux| <= 2.3e-7, about half the pixels
darker).  Exposure is identical (auto, same resolved value).  So the fast
math has a small systematic bias in the field that accumulates on long
grazing paths through the medium; section 5 had no such geometry.  Which
of the two substitutions (`fast::exp` or the polynomial sin) carries the
bias is not yet known.

Per section 6 the result stands; thresholds are not changed.  A follow-up
needs a new contract version written before its run (e.g. isolate and
remove the bias, then re-run on new scenes including grazing views).


## 9. Contract v2 (fixed 2026-12-18, approved by the user, before any formal run)

Nothing in 9.3 has been run.  v1 (sections 1 - 8) stays as
written; its result stands.

### 9.1 Cause of the v1 failure (diagnosis, unscored)

Split builds on the v1 tree (patch kept outside the repository), V5 and a
new grazing view G1 (spin 0.6, camX 38, camZ 0.8, fov 32, roll 2, disk
time 300, v1), against the parent:

| build | exp | sin argument | V5 net flux | G1 net flux | G1 wall ratio |
|---|---|---|---|---|---|
| v1 product | fast | turns, `rint` | -1.2e-5 | +1.9e-5 | 0.866 |
| A | fast | parent `sin(phase)` | +4e-8 | +7e-8 | 0.928 |
| B | exact | turns, `rint`, polynomial | -1.2e-5 | +1.9e-5 | - |
| C | exact | turns, `rint`, exact `sin(2 pi t)` | -1.2e-5 | +1.9e-5 | - |
| E | exact | radians, `phase / 2 pi - rint`, polynomial | -6.5e-6 | +1.4e-5 | - |
| H | fast | radians, Cody-Waite, polynomial | **-4e-8** | **+1.4e-7** | **0.869** |

`fast::exp` is not the cause.  Every variant that reduces the argument by
multiplying with 1/(2 pi) is biased, whichever sin follows.  Section 3's
statement that both forms "lose the same absolute precision" was wrong:
the parent's `sin` reduces the float phase exactly, while
`phase * (1 / 2 pi) - rint(...)` loses ~|phase| x 2^-24 turns.  In float32
emulation (4 M uniform phases) the v1 reduction's max abs error is 8.8e-5
for |phase| <= 1e3 and 7.9e-4 for <= 1e4, and its error correlates with
sin (mean err x sin = +7e-8); long grazing paths through the medium sum
that correlation into a frame-wide shift.

Cody-Waite reduction (k = rint(phase / 2 pi), r = phase - k 2pi_hi -
k 2pi_lo with two `fma`, fold to [-pi/2, pi/2] with a two-part pi) keeps
the max abs error at 2.0e-7 up to |phase| <= 1e5 (the polynomial's own
limit), mean error <= 2.1e-11, mean err x sin = -8.6e-9.  H also has the
lowest image-level spread: p99.9 rel 1.1e-5 (V5) and 2.4e-5 (G1), 10x
below the v1 product.

### 9.2 Change v2

Product v2 replaces the v1 mode-loop body with H: `fast::exp` for the
damping (unchanged from v1); the parent's radian phase expression; then
Cody-Waite reduction, two-part-pi fold and the same degree-11 polynomial
in radians.  `bh_sin_turns_v1` is removed.  Everything else in section 2
holds (shared body, every caller, `BH_MRI_EDDY_FAST` switch, marker
kernel, log line).

### 9.3 Gates v2

Thresholds are those of v1 (section 6), unchanged.  Products: parent
`e8970f4` (dd_e29_par, already built and unchanged) and the v2 commit,
built fresh into new isolated derived data, plus its
`BH_MRI_EDDY_FAST=0` build.  Every scene below is new: none of V1 - V6,
S1, R1 - R4, G1 or the section 5 scenes is reused.

Volume (`mri-eddy-volume-v1`, 640 x 360, `--tile-size 32`, `--look
linear`); X1 - X3 are grazing views (camZ <= 1.5 r_s):

| id | spin | camX | camZ | fov | roll | rcp | disk time | physics |
|---|---|---|---|---|---|---|---|---|
| X1 | 0.7 | 30 | 1.0 | 34 | 0 | 150 | 150 | v1 |
| X2 | -0.4 | 42 | 0.6 | 28 | 5 | 150 | 900 | v2 |
| X3 | 0.9 | 22 | 1.5 | 48 | -4 | 150 | 3000 | v1 |
| X4 | 0.4 | 32 | 6 | 40 | 8 | 150 | 45 | v2 |
| X5 | 0.75 | 18 | 4 | 62 | -12 | 150 | 12 | v1 |
| X6 | 0.6 | 27 | 2.2 | 42 | 3 | 150 | 600 | v1, 320 x 180, `--downsample 2` |

- S2: W1 sweep camera, `--disk-time-sweep 500:535:5` (8 frames), batch 8.
- Q1: KS thin mri-eddy (N1 flags), spin 0.3, camX 36, camZ -2, fov 36,
  roll -5, disk time 120.
- Q2: Schwarzschild thin mri-eddy (N4 flags), camX 40, camZ 1, fov 30,
  disk time 400 (grazing).
- Q3: KS thin physical profile (N2 flags), spin 0.5, camX 30, camZ 5,
  fov 38.
- Q4: Schwarzschild default source (N3 flags), camX 28, camZ 2, fov 42.
- Q5: W13 hero still, 960 x 540 (as R5).

- **E0 v2 Math.** Float32 emulation (products exact in float64, one
  rounding per `fma`), 4 M float32 phases uniform in [-1e5, 1e5]
  (seed 2912), against double sin of the same float32 phase: max abs
  error <= 5e-7, |mean error| <= 1e-9, |mean(error x sin)| <= 5e-8.
  (v1's reduction gives 7.0e-8 on the last measure and would fail.)
- **E1** Q3, Q4, Q5 byte-identical to the parent.
- **E2** Q1, Q2: max rel <= 1e-3, flux rel <= 1e-6, 8-bit <= 1.
- **E3** X1 - X6: p99.9 rel <= 3e-3, max rel <= 5e-2, flux rel <= 2e-6,
  8-bit <= 2.
- **E4** S2, every frame: E3 thresholds.
- **E5** X1 product rendered three times: byte-identical.
- **E6** `BH_MRI_EDDY_FAST=0` build: X1 and Q1 byte-identical to the
  parent; log "exact"; product log "fast".
- **E7** Three interleaved pairs, median wall ratio: S2 <= 0.90; X1 - X5
  each <= 0.97 and geometric mean <= 0.92; flagged runs are rerun with
  logs kept; X6 reported.

A failure is reported as a failure; thresholds are not changed after a
result.

### 9.4 Risks v2

- The fold and reduction add four float ops per mode; measured speed on
  G1 equals v1's (0.869 vs 0.866), but the formal ratio may differ.
- The polynomial is a truncated Taylor series, not minimax; its residual
  correlation with sin (-8.6e-9) is small but not zero.
- Phases beyond |phase| ~ 1e5 rad (k beyond ~1.6e4) lose Cody-Waite
  accuracy (k x ulp(2pi_lo)); the largest phase that occurs in practice is
  not logged.

## 10. Result v2 (2026-12-18)

Product `023bca7` (code; contract v2 `fbb392d`) on parent `e8970f4`.
Builds: dd_e29_par (unchanged from v1), dd_e29_prod2, dd_e29_off2
(`BH_MRI_EDDY_FAST=0`; its metallib SHA-256 equals the parent's).  Runner
`gates_v2.py`, scorer `score_v2.py`, raws and logs:
~/bh_toolchain/e29/out_v2.  All 60 runs exited 0; none was flagged; the
first render of each build was a discarded 160 x 90 warm-up.

**All gates pass.**

- **E0 PASS.** Max abs error 2.0e-7 (<= 5e-7), mean -2.2e-11
  (<= 1e-9), mean(err x sin) -8.6e-9 (<= 5e-8).
- **E1 PASS.** Q3 (PNG), Q4 (HDR, PNG), Q5 W13 hero (linear32, PNG):
  byte-identical to the parent.  So `hero-golden` is unaffected.
- **E2 PASS.** Q1 max rel 3.1e-6, flux 2.5e-10; Q2 max rel 2.0e-6,
  flux 2.3e-8; 8-bit <= 1.
- **E3 PASS.**

| scene | max rel | p99.9 rel | flux rel | 8-bit |
|---|---|---|---|---|
| X1 (grazing) | 1.7e-4 | 2.1e-6 | 6e-8 | 0 |
| X2 (grazing, retrograde, v2) | 1.1e-3 | 2.4e-5 | 7e-9 | 1 |
| X3 (grazing, disk time 3000) | 3.8e-4 | 3.0e-6 | 7e-9 | 1 |
| X4 (v2) | 1.1e-4 | 1.4e-5 | 2e-9 | 1 |
| X5 | 6.2e-5 | 5.0e-6 | 1.7e-8 | 1 |
| X6 (SSAA 2) | 3.6e-4 | 3.8e-6 | 2e-8 | 0 |

- **E4 PASS.** S2, 8 frames: worst p99.9 4.7e-6, worst max rel 3.3e-4,
  worst flux 4.4e-8, 8-bit <= 1.
- **E5 PASS.** X1 product reps 0, 1, 2 byte-identical.
- **E6 PASS.** Off build X1 and Q1 byte-identical to the parent; logs
  "exact" (off) and "fast" (product).
- **E7 PASS.** Median wall ratio, three interleaved pairs: S2 0.845
  (224 s -> 189 s), X1 0.886, X2 0.828, X3 0.859, X4 0.864, X5 0.903;
  geometric mean X1 - X5 0.868.  Reported: X6 0.865 (one pair).

Compared with v1 the differences to the parent are 10 - 100x smaller
(E3 p99.9 <= 2.4e-5 vs <= 4.7e-4; flux <= 6e-8 vs up to 1.2e-5), at the
same speed.


## 11. Merge note (2026-12-18)

The validated commits were rebased onto `gui/scene-output` (`3f339e8`)
so that wip advances by fast-forward.  The rebase changed no file of this
branch (`git diff` of the Metal sources, `RenderSetup.swift` and this
document between the validated tip and the rebased tip is empty).  Ids in
sections 1 - 10 are the commits that were built and measured; the merged
commits are: `a265249` -> `c00380e`, `5479f2d` -> `028d512`, `03f1169` ->
`35c7403`, `fbb392d` -> `c6f07cf`, `023bca7` -> `5d53d3c`, `b7b9532` ->
`4276a03`.  The merged tree (rebased tip) was rebuilt fresh: X1's HDR
raw is byte-identical to the validated product's (log "fast"), and
`run_gates.py` static + build tiers, `hero-golden-quick` and
`exposure-invariance` pass on it.
