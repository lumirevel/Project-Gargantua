# MRI Data Route (Profile 7) Wide-Disk Scene W13 — Contract Addendum V1

Status: written before the formal run. Gates, thresholds, harness and
evaluators are those of `mri_wide_disk_scene_w17_v1.md`; only the scene
changes. The user chose W13 at 2.5° as the hero framing after comparing
W13 and W17 at several elevations.

## Scope

| Setting | Validated 9 r_s scene | W17 (validated) | W13 (this addendum) |
|---|---|---|---|
| `--rcp` (disk outer radius, r_s) | 9 | 17 | 13 |
| camera (`--camX/--camY/--camZ`, r_s) | 22, 0, 0.9 | 26, 0, 0.908 | 26, 0, 1.135 |
| elevation above the disk plane | 2.34° | 2.00° | 2.50° |
| `--fov` (deg) | 58 | 50.2 | 50.2 |

All other settings are those of W17: V2 library, Kerr a = 0.9,
`--disk-time 37`, profile 7, T_eff model unchanged.

## What is already covered

As for W17: library statistics (V2 S1–S5, last radial bin 8–20 r_s) and the
camera-independent code gates are not rerun. At 13 r_s the T_eff profile
gives ≈ 8,800 K, well under the f_col V1 premise of 3 × 10⁴ K.

## Gates rerun on the W13 scene (unchanged thresholds)

| Gate | Requirement |
|---|---|
| I1 edges | edge fraction ≤ 3 % of the interior |
| I2 production SSAA | rms ln(U₂/U₄) ≤ 0.045 and \|mean\| ≤ 0.01 |
| I3 Doppler (M9′) | \|slope with Doppler\| ≤ 0.05 × predicted; rms ≤ 0.03; slope without Doppler ≥ 0.8 × predicted |
| F3 (a) | p99 \|Δ\| ≤ 0.01 per channel, f = 1.1 and 1.0 |
| F3 (b) | max \|Δ\| ≤ 0.02 over pixels ≥ 10⁻³ of the channel median |
| F3 (c) | green median ln(I_1.0 / I_1.25) ≥ 0.3 |

All six must pass.

## Harness

`~/bh_toolchain/mri_tools/scene_char.sh`: `w17_char.sh` with the scene
arguments read from `SCENE` instead of fixed (only that line and the header comment differ). For
this addendum
`SCENE="--rcp 13 --camX 26 --camY 0 --camZ 1.135 --fov 50.2"`. The formal run
uses the `def352f` physics renderer (`dd_fcol`), records `inputs.sha256`,
and writes to `~/bh_toolchain/mri_work/w13_formal`.

## Characterization (unscored, before this addendum)

One run with the interpreter-branch build at `2414450` (physics identical to
`def352f`). Every gate passed:

| Gate | Characterization |
|---|---|
| I1 | 1.85 % |
| I2 | rms 0.0203, mean −0.0012 |
| I3 | s_D −0.0001 of s_pred 2.244; rms 0.0105 |
| F3 (a) | max 0.0037 |
| F3 (b) | max 0.0038 |
| F3 (c) | green 0.372 |

## Risks

- As for W17, the scene is not made the pipeline default.
- F3 (c) keeps the most modest margin of the six; it sits between the
  9 r_s (0.416) and W17 (0.322) values, as expected for a disk whose
  outer edge lies between theirs.
