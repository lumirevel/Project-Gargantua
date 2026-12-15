# MRI Wide-Disk Scene W13 (2.5°) — Formal Run Result (Addendum V1)

Contract: `mri_wide_disk_scene_w13_v1.md`, committed in `70de6f0` before
this run. Verdict: **all six gates pass**.

## Run

- Renderer: `dd_fcol` (the `def352f` physics), project root at `70de6f0`,
  clean working tree.
- Harness: `~/bh_toolchain/mri_tools/scene_char.sh` with
  `SCENE="--rcp 13 --camX 26 --camY 0 --camZ 1.135 --fov 50.2"`, output
  `~/bh_toolchain/mri_work/w13_formal`, inputs hashed in `inputs.sha256`.

## Results

| Gate | Requirement | Result |
|---|---|---|
| I1 edges | ≤ 3 % | 1.85 % |
| I2 production SSAA | rms ≤ 0.045, \|mean\| ≤ 0.01 | rms 0.0203, mean −0.0012 |
| I3 Doppler (M9′) | \|s_D\| ≤ 0.05 s_pred; rms ≤ 0.03; s_0 ≥ 0.8 s_pred | s_pred 2.244, s_D −0.00013, rms 0.0105, s_0 2.244 (561,406 hits) |
| F3 (a) p99 R, G, B | ≤ 0.01 | f = 1.1: 0.0014, 0.0020, 0.0010 <br>f = 1.0: 0.0025, 0.0037, 0.0021 |
| F3 (b) max R, G, B (bright) | ≤ 0.02 | f = 1.1: 0.0018, 0.0022, 0.0006 <br>f = 1.0: 0.0029, 0.0038, 0.0010 |
| F3 (c) green median ln(I_1.0 / I_1.25) | ≥ 0.3 | 0.372 (red 0.424, blue 0.281) |

## Reproducibility and branch independence

All eight scored buffers (U1, U2, U4, M9 collisions, F3 at f = 1.25, 1.1,
1.0, F3 debug collisions) are byte-identical to the unscored
characterization, which used the interpreter-branch build at `2414450`.

## Observations

- Margins are wider than W17's on every gate. The outer edge is warmer
  (≈ 8,800 K at 13 r_s) and the view less grazing.
- Unscored blue: the worst unrestricted blue deviation is a T_obs ≈ 1,900 K
  pixel at ≈ 10⁻⁸ of the blue median, the case F3 (b) excludes by design.

## Hero scene

W13 at 2.5° is the validated hero framing for profile 7, presented with the
interpreter look `hdr-rich-bloom` (`interpreter_cinema_bloom_v1.md`). It is
not the pipeline default; pass the five scene arguments above.
