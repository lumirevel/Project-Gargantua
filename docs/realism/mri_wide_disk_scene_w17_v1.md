# MRI Data Route (Profile 7) Wide-Disk Scene W17 — Contract Addendum V1

Status: written before the formal run. Gates and thresholds are copied
unchanged from the contracts they come from; only the scene changes.

## Scope

The user chose a wider disk and a flatter view for the profile-7 hero frame:

| Setting | Validated scene (V2, f_col V1) | W17 |
|---|---|---|
| `--rcp` (disk outer radius, r_s) | 9 (preset default) | 17 |
| camera (`--camX/--camY/--camZ`, r_s) | 22, 0, 0.9 | 26, 0, 0.908 |
| elevation above the disk plane | 2.34° | 2.00° |
| `--fov` (deg) | 58 | 50.2 (shadow keeps its apparent size: tan(fov/2) × 26/22) |

Everything else is the V2 / f_col V1 setup: V2 mosaic-time library
(`formal_time_v2/lib.bin`), Kerr a = 0.9, `--disk-time 37`, profile 7,
T_eff model unchanged (T0 18000 K, r0 4.8 r_s, p 0.72).

This addendum claims nothing new about the library. It asks whether the
scene-dependent gates still hold when the image contains disk out to
17 r_s at a flatter angle.

## What is already covered

- **Library statistics (V2 S1–S5)** were evaluated in five radial bins, the
  last being 8–20 r_s (`char_mode4_ms.py`), and the library is built to
  r_max = 30 r_s. Radii 9–17 r_s are inside that coverage. Not rerun.
- **Code gates** (V2 C1–C4, D1–D2; f_col F1, F2, F4, F5) do not depend on
  the camera or on `--rcp`. Not rerun.
- **Temperature range.** At 17 r_s the T_eff profile gives ≈ 7,200 K;
  the f_col V1 premise (T_eff < 3 × 10⁴ K on ≥ 99 % of hits) only gets
  stronger.

## Gates rerun on the W17 scene (unchanged thresholds)

| Gate | Source | Requirement |
|---|---|---|
| I1 edges | V2 (from V1) | edge fraction ≤ 3 % of the interior |
| I2 production SSAA | V2 (from V1) | rms ln(U₂/U₄) ≤ 0.045 and \|mean\| ≤ 0.01 |
| I3 Doppler | V2 (M9′ of V1.1) | \|slope with Doppler\| ≤ 0.05 × predicted; rms ≤ 0.03; slope without Doppler ≥ 0.8 × predicted |
| F3 (a) | f_col V1 | p99 \|Δ\| ≤ 0.01 per channel, f = 1.1 and 1.0 |
| F3 (b) | f_col V1 | max \|Δ\| ≤ 0.02 over pixels ≥ 10⁻³ of the channel median |
| F3 (c) | f_col V1 | green median ln(I_1.0 / I_1.25) ≥ 0.3 |

All six must pass.

## Harness

`~/bh_toolchain/mri_tools/w17_char.sh`: the V2 image set (U1, U2, U4 float
buffers and M9 debug collisions through `render_mosaic_v1.sh`, scientific
presentation, `--fcol 1.25`) and the f_col F3 set (`render_nofcol.sh`,
f = 1.25, 1.1, 1.0, plus a debug render), each with the W17 scene arguments
appended. Evaluators: `eval_mode4_img.py` (I1–I3) and `fcol/eval_f3.py`
(F3), unchanged. The formal run uses the `def352f` renderer (`dd_fcol`),
records `inputs.sha256`, and writes to `~/bh_toolchain/mri_work/w17_formal`.

## Characterization (unscored, before this addendum)

The same harness ran once on the W17 scene, with the interpreter-branch
build (`475791d`, physics identical to `def352f`), to check that no
threshold is met only by luck or failed by design before fixing this
document. Every gate passed. Closest margin: F3 (c), green 0.322 against
0.3 (it was 0.416 on the validated scene). The cooler outer disk sits
deeper in the Wien regime, where a lower f_col dims less.

## Risks

- F3 (c) is a discrimination check (it would read 0 with the old floor);
  its margin shrinks as the visible disk gets cooler. A still wider or
  cooler scene may need a different discrimination statistic, which would
  be a gate change for the user to approve.
- I1 rose with the grazing near-side disk (2.2 % in characterization);
  flatter views than 2° may approach the 3 % bound.
- The scene is not made the pipeline default by this addendum. Changing
  `run_pipeline.sh` defaults would move the M6 baseline used by earlier
  regression gates.
