# MRI Wide-Disk Scene W17 — Formal Run Result (Addendum V1)

Contract: `mri_wide_disk_scene_w17_v1.md`, committed in `6ee1238` before
this run. Verdict: **all six gates pass**.

## Run

- Renderer: `dd_fcol` (the `def352f` physics), project root at `6ee1238`,
  clean working tree.
- Harness: `~/bh_toolchain/mri_tools/w17_char.sh`, output
  `~/bh_toolchain/mri_work/w17_formal`, inputs hashed in `inputs.sha256`.
- Scene: `--rcp 17 --camX 26 --camY 0 --camZ 0.908 --fov 50.2`, V2 library,
  Kerr a = 0.9, `--disk-time 37`.

## Results

| Gate | Requirement | Result |
|---|---|---|
| I1 edges | ≤ 3 % | 2.22 % (607,127 interior pixels) |
| I2 production SSAA | rms ≤ 0.045, \|mean\| ≤ 0.01 | rms 0.0198, mean −0.0011 |
| I3 Doppler (M9′) | \|s_D\| ≤ 0.05 s_pred; rms ≤ 0.03; s_0 ≥ 0.8 s_pred | s_pred 2.224, s_D 0.00024, rms 0.0141, s_0 2.224 (714,483 hits) |
| F3 (a) p99 R, G, B | ≤ 0.01 | f = 1.1: 0.0015, 0.0025, 0.0017 <br>f = 1.0: 0.0027, 0.0043, 0.0030 |
| F3 (b) max R, G, B (bright) | ≤ 0.02 | f = 1.1: 0.0018, 0.0027, 0.0007 <br>f = 1.0: 0.0031, 0.0041, 0.0012 |
| F3 (c) green median ln(I_1.0 / I_1.25) | ≥ 0.3 | 0.322 (red 0.384, blue 0.216) |

## Reproducibility and branch independence

Every scored buffer (U1, U2, U4 float buffers, M9 collisions, F3 float
buffers at f = 1.25, 1.1, 1.0, F3 debug collisions) is byte-identical to the
unscored characterization, which used the interpreter-branch build
(`feat/cinema-bloom`, `475791d`). That branch's bloom and look changes
therefore leave this scene's physics outputs unchanged.

## Observations

- The F3 (c) margin is the smallest (0.322 vs 0.3; 0.416 on the 9 r_s
  scene). The outer disk (≈ 7,200 K at 17 r_s) is deeper in the Wien
  regime, where the f_col change dims less. This is physics, not a defect.
- Unscored blue: the worst unrestricted blue deviation is again a
  T_obs ≈ 1,900 K pixel at 10⁻⁸ of the blue median, the case gate F3 (b)
  excludes by design.

## Not done here

The W17 scene is not the pipeline default: `mri-shearing-box-disk-v1` in
`run_pipeline.sh` keeps its current scene defaults. Changing them would move
the M6 baseline used by earlier regression gates. W17 is reached by passing
the five scene arguments above.
