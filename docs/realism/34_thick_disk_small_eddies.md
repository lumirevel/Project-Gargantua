# 34. Small eddies in the thick disk (`--disk-cloud-detail`)

Status: all ten gates passed on 2026-12-25 (contract v1, with D6, D7 and D8 from
v2). That covers the shape and motion of the small eddies, not the relief
strength (still an assumption) and not the look (Lumi decides).
Prototype on `physics/thick-disk-small-eddies`, opt-in, not a default. Physics
only; no look, exposure or tone change. No packed ABI change.

## Why

The thick disk of doc 32 looks combed: long smooth streaks, no fine structure.
Two causes were measured.

- **The density had no structure below 2 H.** Density relief used the heating
  field, which is smoothed below 2 H (H = disk scale height) because radiation
  diffuses through the photosphere. Diffusion smooths temperature, not density.
  In our stratified MRI boxes about 95 % of the density variance at
  |z| = 1.5 to 2 H is at wavelengths below 2 H, and 55 to 60 % below 1 H.
- **The basis stopped at k = 80 per radian.** That is a limit of the 24 modes,
  not physics. At r = 60 M nothing smaller than about 5 H could appear.

## What the option does

`--disk-cloud-detail L` (0 = off, else 0.1 to 2, in scale heights; 0.25 is the
value under test). It needs the Kerr-Schild volume with `--disk-cloud-relief`.
In a scene file it is `"disk-cloud-detail"` in the `physics` block.

- 16 more waves per layer continue the spectrum from k = 128 to 2048 with the
  same k^(-1/3) amplitude law.
- Heating: cut only by the 2 H photospheric filter. The k <= 80 limit is gone.
- Density relief: its own sum of the same waves, cut at L instead of 2 H, with
  unit variance. The relief strength itself is unchanged.
- The new waves live 0.5 orbit instead of 2, with k_phi scale 0.5. With the old
  clock, shear drew them out to 8 : 1 at 4 degrees.
- The ray sub-step shrinks with L.

## What supports it, and what does not

| Item | Status |
|---|---|
| Heating kept down to 2 H | existing physics rule; only the numerical limit is removed |
| Density structure below 2 H exists | measured in our MRI boxes |
| Spectrum and shape of that structure | measured, but lifetime 0.5 and k_phi 0.5 were **tuned** to one run, so a new run must test them |
| Cut at 0.25 H | where a 32 cells/H box still resolves waves (8 cells). Real disks may go finer |
| Structure above 1 H | not tested: the box is 2 H wide |
| **Relief strength 1.0** | **assumption, not validated here.** Our gas-pressure boxes give 0.10 to 0.15 in ln rho. 1.0 follows the roughly tenfold density fluctuations outside 2 H reported for a radiation-pressure box (Blaes, Hirose & Krolik 2007). Older than this option and unchanged by it |
| Density and heating share waves and phases | assumption, as before |

## Characterization (not scored)

Model at spin 0.9, 0.1 Eddington, L = 0.25, in patches of the box's own size
(2 H x 4 H, 32 cells per H), against boxes `rel32_q1.9_s1` and `hc_q1.9_s1` at
|z| = 1.5, 2, 2.5 H. Same taper and code. Wavelengths below 1 H only.

| | 1 to 1/2 H | 1/2 to 1/4 H | below 1/4 H | axis ratio | tilt |
|---|---|---|---|---|---|
| box `rel32` (6 times) | 0.66 | 0.27 | 0.06 | 5.0 +- 0.6 | 12.4 deg |
| box `hc` (9 times) | 0.61 | 0.31 | 0.07 | 4.8 +- 0.7 | 12.2 deg |
| model r = 8 M | 0.60 | 0.34 | 0.06 | 3.1 | 10.4 deg |
| model r = 10 M | 0.61 | 0.34 | 0.06 | 3.4 | 10.6 deg |
| model r = 20 M | 0.69 | 0.27 | 0.04 | 3.6 | 12.7 deg |
| model r = 30 M | 0.73 | 0.23 | 0.04 | 3.9 | 11.5 deg |
| model r = 40 M | 0.72 | 0.25 | 0.03 | 4.0 | 12.3 deg |
| model r = 60 M | 0.75 | 0.24 | 0.02 | 4.7 | 11.0 deg |

The model's eddies are somewhat rounder than the simulated ones near the hole.
Including waves above 1 H, its share above 1 H grows from 0.35 at 8 M to 0.61
at 60 M, against 0.39 to 0.43 in the boxes.

GPU field against the separate float64 Python port, 20 000 random points:

| Source times | density rms | p99 | max |
|---|---|---|---|
| 0 to 2000 M | 8.1e-4 | 3.1e-3 | 1.7e-2 |
| 0 to 5000 M | 2.0e-3 | 7.9e-3 | 2.7e-2 |

Port, r = 4 to 120 M: density field variance 0.98 to 1.04; mean density factor
0.997 to 1.010 (1.023 +- 0.007 at 120 M, where the time span holds few eddy
lifetimes); mean heating 1.000 to 1.003 (1.016 at 120 M); no seam at 2 pi.

Renders of `scenes/thick_disk_1080p.json` at small size, linear light, per
output pixel, option 0.25 against off unless stated:

| Check | Result |
|---|---|
| Option off | image byte-identical to the build before the change |
| Ray sub-step halved (option on) | mean +0.01 %, rms 1.2 %, p99 4.9 % |
| Mean light, hero view | +7.4 % |
| Mean light, face-on | +2.9 % (rings between +1.3 and +6.6 %), one moment only |
| Relief 0.3 instead of 1.0 (option on) | mean -12 %, rms 0.47 in ln |
| Cost, 640x360 output at 4 samples | 53 s off, 125 to 135 s on: 2.4x |
| Three frames 0.0476 apart, on: median change per frame | 0.0067 in ln |
| same, second difference | median 0.0007; above 0.1 in 0.12 % of the pixels, around the edge of the shadow (off: 0.02 %) |
| Failed ray terminals | 0 |

The relief row shows how much the picture depends on the unvalidated strength.
Mean light is not a conservation test: visible light is not proportional to
heating, so gate D3 tests the heating itself.

The two small face-on frames hung the GPU at tile size 64, with the option off
too, and rendered at tile size 16.

Resolution of the boxes. Heating maps of q = 1.5 boxes from orbit 8.5 on, share
of variance above 1 H, 1 to 1/2, 1/2 to 1/4 and below 1/4 H: 0.46, 0.36, 0.14,
0.04 at 32 cells per H (one run) and 0.44, 0.36, 0.15, 0.055 at 64 (mean of two
runs). The stress was 16 to 43 % higher at 64. Density cubes exist at 32 only.

## Contract v1 (fixed 2026-12-25, Lumi, before its run)

Parent: `24d778d`. Scored settings: relief 1.0, L = 0.25 unless stated. No
radius, view or simulation run below was used above.

Before the run: the science ledger and render metadata name L, the lifetime and
k_phi values, and state that the relief strength is an assumption; the scene
key is documented; the checks are scripts, hashed before the run.

- **D1 off is unchanged.** Parent and new binary agree byte for byte in image
  and linear light, without the option and with `--disk-cloud-detail 0`: the
  thick scene, the thick scene with relief 0, a volume with
  `--mri-eddy-physics v1` and porosity, and the thin `mri-eddy-thin-disk-v1`
  disk.
- **D2 the GPU computes this model.** Against the float64 port, 20 000 random
  points for source times 0 to 5000 M, in three settings: spin 0.3, 0.7, 0.95;
  0.05, 0.1, 0.2 Eddington; L = 0.5, 0.25, 0.2. Density field rms <= 4e-3 and
  p99 <= 1.6e-2.
- **D3 means and continuity.** Port at r = 5, 12, 25, 50 M over at least 100
  eddy lifetimes: density field variance 0.9 to 1.1, mean density factor within
  3 % of 1, mean heating within 2 % of 1. Seam at 2 pi <= 1e-6; co-moving
  change <= 0.02 per 1/4000 orbit.
- **D4 shape against an unseen simulation.** New box `rel32_q1.9_s2` (new seed,
  32 cells per H, 14 orbits, at least five cubes from orbit 10 on). Model
  patches at r = 12, 16, 25, 50 M, at least 96 each, wavelengths below 1 H,
  |z| = 1.5, 2, 2.5 H. At every radius, model over box:
  - power at 1/2 to 1/4 H relative to 1 to 1/2 H: 0.5 to 2;
  - axis ratio: 0.55 to 1.5;
  - tilt: within 5 degrees.

  Control: the present field (option off) must fail the first of these. If it
  passes, the test cannot tell the two apart and the gate fails.
- **D5 step size.** Two new views (camera 65, 18 with fov 34 and spin 0.8;
  camera 40, 10 with fov 44 and spin 0.3): sub-step halved, mean within 0.2 %,
  rms <= 2.5 %, p99 <= 8 %.
- **D6 health.** 0 failed terminals and no non-finite pixel in every scored
  render.
- **D7 motion.** 1080p at 4 samples, three frames 0.0476 apart starting at
  t = 900: median second difference <= 0.3 of the median change per frame;
  second difference above 0.1 in at most 0.3 % of the disk pixels.
- **D8 cost.** 1080p at 4 samples, nothing else running: at most 3 times the
  same frame without the option.
- **D9 refusal and record.** Non-zero exit and no image for L = 0.05, 3 and -1,
  without relief, and without the volume. Metadata carries the entries above.
- **D10 front ends.** Scene file, `run_pipeline.sh` and typed options give the
  same image.

A render with a cancelled GPU tile is rerun, at most three tries. Thresholds do
not change after a result; a miss needs a new contract version.

Not covered even if it passes: **the relief strength**, structure above 1 H or
below 1/4 H, other shear rates than q = 1.9, radiation-pressure turbulence,
adaptive SSAA, the preview server, long videos, and whether the picture looks
right (Lumi decides that).

A separate test runs a radiation-pressure box for the strength. It is not part
of this contract, and its result does not change these gates.

### Scripts, hashed before the run (SHA-256)

All three were rehearsed on settings that are not scored.

- `field.py` (D2, D3): `217399e68c25717d3dfca47e538798452988a0ab42ad21c664521712c3b38f04`
- `shape.py` (D4): `dab804ac97a344eca0d1274290e2b695347c55bfe8d976ccc789240f7c16fe40`
- `render.py` (D1, D5 to D10): `370443ad518d20cae618161f3ef6647af95c0a8287502bc9c0a51d21af4df435`

## Result v1 (2026-12-25)

| Gate | Result |
|---|---|
| D1 | PASS, all eight comparisons byte-identical |
| D2 | PASS, density rms 1.8e-3, 2.5e-3, 1.7e-3; p99 7.7e-3, 1.10e-2, 6.7e-3 |
| D3 | PASS, variance 0.990 to 1.018, density 0.996 to 1.003, heating 0.999 to 1.003, seam <= 6e-13, step <= 0.0035 |
| D4 | PASS, scored when its simulation ended, see "Result D4" |
| D5 | PASS, mean -0.01 % in both views; rms 0.56 % and 0.25 %; p99 2.2 % and 1.0 % |
| D6 | **not passed**: the last try of the third D7 frame ended with exit code 3. The other 23 renders have 0 failed terminals and no non-finite pixel |
| D7 | **not passed, nothing measured**: the third frame is incomplete (46 % of the disk pixels empty) |
| D8 | not settled: 2.43 (1030 s against 423 s), but the frame with the option had cancelled tiles in all three tries. That can only raise the ratio |
| D9 | PASS |
| D10 | PASS, all three byte-identical to the render with typed options |

The rerun rule failed here, not a measured property of the eddies. macOS threw
away tiles in eight of the nine tries of the three D7 frames, at times while its
own photo analysis restarted the GPU. The renderer traces such a tile again from
the same inputs, and those eight tries ended with exit code 0. v1 counted them
as failed. The third frame was complete twice, was rerun because of the rule,
and the ninth try hung and replaced it.

Check afterwards, not scored: the 1280x720 D10 frame rendered three times. In
two of them macOS threw away two tiles each; both are byte-identical to the
clean frame in linear light.

## Contract v2 (fixed 2026-12-25, Lumi, before its run)

Every threshold of v1 is unchanged. Same binaries. The v1 results of D1, D2, D3,
D5, D9 and D10 stand, and D4 stays as written. D6, D7 and D8 are run again:

- **Rerun rule.** A tile that macOS threw away and the renderer traced again is
  valid. A render counts when it ends with exit code 0 and an image. Any other
  try is thrown away and repeated, at most six tries per frame. The number of
  tiles traced again is reported.
- **D7** uses three new frames starting at t = 1500, a moment not rendered so
  far. The v1 frames are not reused.
- **D8** compares the first of them with the same frame without the option. The
  frame without the option must have no tile traced again, because that would
  make the ratio look better. My other jobs are paused; macOS's own may run.
- **D6** covers these four renders.

Script, rehearsed at 256x144 and t = 300 (one frame had two tiles traced again):

- `render2.py`: `de92fc9daa0b3c905f2738ab2ef5ba56b33747f23e18de47260c704b2f17c821`

### Amendment, 2026-12-25, before any v2 result

The first v2 frame was lost to a GPU hang after eight minutes; no frame was
finished and nothing was measured. Lumi asked for a renderer that does not lose
such work. Changed: only the renderer build and the rerun rule.

- **Build.** This branch plus `feat/render-survives-gpu-hang` (tiles that hung
  or were discarded are traced again, finished tiles are kept on disk). Its
  `default.metallib` is byte-identical to the v1 build (`d3fd6976...`), so the
  GPU programs are the same. Executable `3545409f62cea989e16c71640b6a8bac5f6b4aeb1a97ec2605954fa31a65a8b8`.
- **Check first.** The new build must repeat two v1 frames byte for byte, image
  and linear light: D10 (option on) and the thick scene of D1 (option off).
- **Rerun rule.** A frame may go on from its finished tiles, also in a new
  process. The time of failed tries counts in D8. The frame without the option
  must still have nothing lost.

Views, times, settings and every threshold stay.

- `render3.py` (replaces `render2.py`): `8cd8a5eeb60532f46e0033d3472472a9775ef8a64b38d601c565056a9b71856f`

## Result v2 (2026-12-25)

Both v1 frames repeated byte for byte. No try failed.

| Gate | Result |
|---|---|
| D6 | PASS, 0 failed terminals, no non-finite pixel in all four renders |
| D7 | PASS, median change per frame 0.0066, second difference 0.00073 (0.11 of it, limit 0.3); above 0.1 in 0.14 % of the disk pixels (limit 0.3 %) |
| D8 | PASS, 2.31 (980 s against 424 s, limit 3) |

Pieces of work lost on the GPU and done again: 2, 2 and 1 in the three frames with the
option, 0 without it.

## Result D4 (2026-12-25)

`rel32_q1.9_s2` ran its 14 orbits without a restart. `shape.py` unchanged (same
hash), five cubes at orbits 10 to 14, 128 model patches per radius. Box: power
ratio 0.395, axis ratio 3.78, tilt 13.5 degrees.

| r | power, model over box (0.5 to 2) | axis, model over box (0.55 to 1.5) | tilt difference (5 degrees) |
|---|---|---|---|
| 12 M | 1.08 | 0.73 | -0.4 |
| 16 M | 1.06 | 0.84 | -2.2 |
| 25 M | 0.94 | 0.86 | -2.0 |
| 50 M | 0.84 | 1.11 | -1.8 |

Control: with the option off the power is 0.004 to 0.015 of the box, so it fails
as required. **D4 PASS.** One box and one shear rate (q = 1.9); five cubes is the
minimum the contract allows.

## Relief strength: radiation-pressure box (2026-12-25, not a gate)

Athena++ with implicit radiation, box 2 x 4 x 8 H, q = 1.5, electron scattering
0.34 cm^2/g plus free-free. Standard deviation of ln rho in horizontal planes,
at the height where the mean scattering depth from the surface is:

| | 3 | 10 | 30 | 100 | 300 |
|---|---|---|---|---|---|
| 16 cells per H, orbits 5 to 8.5 | 0.90 | 0.71 | 0.49 | 0.37 | 0.36 |
| 8 cells per H, orbits 5 to 10 | 0.82 | 0.73 | 0.42 | 0.33 | 0.26 |

Our gas-pressure boxes give 0.10 to 0.15 at 1.5 to 2 H. So strong relief near
the visible surface is supported, somewhat below the assumed 1.0, and it falls
with depth. The renderer's strength falls too, but by height: 0 below 1 H, 1.0
above 2 H. At r = 30 to 90 M that means 1.0 down to scattering depth 30 or 100,
where the box gives 0.49 and 0.37. (An earlier text here said one strength at
every depth; that was wrong.)

Limits: the box is not in equilibrium. It cooled all the time, and at 16 cells it
collapsed after orbit 9 (radiation energy 14.3 to 2.9, thickness halved); it was
stopped at orbit 13 of 15 for that reason. One disk state, one seed, and at depth 3
the density is close to the floor (1e-4).

## Why the near side looks smooth (2026-12-25, not a gate)

Hero view, unscored renders in linear light before the camera.

- **The wave limit is not the cause, but it is real.** k <= 2048 is 0.23 H at
  50 M and 0.38 H at 90 M, so beyond about 55 M the cut at 0.25 H is not
  reached. A test build with k <= 8192 left the near side the same.
- **The heating sets it.** Structure on the near side (about 40 px and smaller,
  640x360) has sd 0.71 in ln light with heating alone and 0.18 with density
  alone. Heating is smooth below 2 H by rule, and 2 H is 70 to 100 px there at
  1280x720. Seen at 7 to 14 degrees, density hardly changes the brightness.
- **The 2 H rule is too smooth.** In the radiation box the flux at scattering
  depth 1 keeps 27 to 30 % of its ln variance at wavelengths below 0.5 box
  units, about 0.9 H for the disk as it was then; the rule leaves under 1 %.
  Contrast there is low: sd of ln flux 0.20 to 0.25 in all waves of the box.
- **Strength against depth instead of height.** A test build with the box values
  changed the hero view by -2 % in light and 6 % rms.

The box limits above apply: not in equilibrium, one state, one seed.

A test build with three changes together (strength against depth, k <= 8192, and
small heating waves with sd 0.15 taken from the box) does make the near side
finer: power at 2 to 4 px 0.013 to 0.020 and at 16 to 32 px 0.17 to 0.20, mean
light +3.4 %, 162 s against 150 s. Magnified, it shows small, regular beads there;
the cause is not known. Motion, 1080p cost and other views were not checked. Not on
this branch, not covered by the gates above.
